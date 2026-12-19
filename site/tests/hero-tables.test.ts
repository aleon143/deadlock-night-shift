import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import type { FactsHeroMatch, PageHero, PageHeroes } from '../src/lib/contracts.gen';
import {
  HERO_COLUMNS,
  heroDirectory,
  heroFilterDefs,
  heroRowsFromFacts,
  heroTableRows,
  type HeroListRow,
  recentMatchRows,
  TREND_COLUMNS,
  topPlayerRows,
  trendLabel,
  trendPoints,
  trendRows,
} from '../src/lib/hero-tables';
import { rate } from '../src/lib/metrics';
import { assetHref, href } from '../src/lib/nav';
import { filterFacts, resolveScope } from '../src/lib/scope';
import type { RichCell } from '../src/lib/table-types';

const read = <T>(path: string): T => JSON.parse(readFileSync(resolve(__dirname, 'fixtures/data', path), 'utf-8')) as T;
const facts = read<FactsHeroMatch>('facts/hero_match.json');
const heroes = read<PageHeroes>('pages/heroes.json');

describe('heroes list', () => {
  it('links every hero to its page and keeps pick and win rate cells', () => {
    const [row] = heroTableRows(heroes.rows);
    const hero = row?.cells.hero as RichCell;
    expect(hero.href).toMatch(/hero\/\d+\/$/);
    expect((row?.cells.pick_rate as RichCell).text).toMatch(/%$/);
  });

  it('puts magnitude bars on pick and win rate and carries the hero colour on each row', () => {
    const first = heroes.rows[0] as (typeof heroes.rows)[number];
    const colours = new Map([[first.hero.hero_id, '#aabbcc']]);
    const rows = heroTableRows(heroes.rows, colours);
    expect(rows[0]?.hue).toBe('#aabbcc');
    expect((rows[0]?.cells.hero as RichCell).hue).toBe('#aabbcc');
    for (const key of ['pick_rate', 'win_rate']) {
      const col = HERO_COLUMNS.find((c) => c.key === key);
      expect(col?.bar).toEqual(key === 'win_rate' ? { mid: 0.5, hue: 'row' } : { hue: 'row' });
    }
    expect(HERO_COLUMNS.find((c) => c.key === 'hero')?.portraitSize).toBe('lg');
    expect(heroTableRows(heroes.rows)[0]?.hue).toBeUndefined();
  });

  it('resolves the exported portrait path against the site base (docs/schema.md "Hero art")', () => {
    const withArt = heroes.rows.filter((r) => r.hero.portrait !== null);
    expect(withArt.length).toBeGreaterThan(0);
    for (const row of withArt) {
      // Exported: site-relative, no leading slash; the copied file is in the fixture.
      expect(row.hero.portrait).toBe(`data/heroes/${row.hero.hero_id}/portrait.webp`);
      expect(existsSync(resolve(__dirname, 'fixtures', row.hero.portrait as string))).toBe(true);
    }
    const cells = heroTableRows(withArt).map((r) => r.cells.hero as RichCell);
    expect(cells.map((c) => c.portrait)).toEqual(withArt.map((r) => href(r.hero.portrait as string)));
    expect(cells[0]?.portrait).toMatch(/^\/.*data\/heroes\/\d+\/portrait\.webp$/);
    const [textOnly] = heroTableRows([{ ...(withArt[0] as (typeof withArt)[number]), hero: { hero_id: 1, name: 'X', portrait: null } }]);
    expect((textOnly?.cells.hero as RichCell).portrait).toBeNull();
    expect(assetHref(null)).toBeNull();
    expect(assetHref(undefined)).toBeNull();
  });

  it('offers the scope filters without a minimum-games control', () => {
    expect(heroFilterDefs(facts.dimensions).map((f) => f.key)).toEqual(['event', 'last', 'region', 'stage', 'patch', 'side']);
  });

  it('under a side filter counts picks on that side over eligible matches only (PLAN-13)', () => {
    const rows = heroRowsFromFacts(facts, { side: 'amber' }, heroDirectory(heroes.rows));
    const scope = resolveScope({ side: 'amber' }, facts.dimensions);
    const eligible = filterFacts(facts.scope_matches, scope, 'player_hero').length;
    expect(eligible).toBeLessThanOrEqual(facts.scope_matches.length);
    for (const row of rows) {
      const amberPicks = facts.rows.filter((r) => r.hero_id === row.hero.hero_id && r.side === 'amber' && r.status === 'eligible').length;
      expect(row.picks).toBe(amberPicks);
      expect(row.pick_rate.denominator).toBe(eligible);
      expect(row.hero.name).not.toMatch(/^Hero /);
    }
  });

  it('has a Ban rate column right after Pick rate, with a bar and a reason when unavailable', () => {
    const keys = HERO_COLUMNS.map((c) => c.key);
    expect(keys.indexOf('ban_rate')).toBe(keys.indexOf('pick_rate') + 1);
    expect(HERO_COLUMNS.find((c) => c.key === 'ban_rate')?.label).toBe('Ban rate');
    const [row] = heroRowsFromFacts({ ...facts, scope_matches: facts.scope_matches.map((m) => ({ ...m, drafted: 0 as const })), ban_rows: [] }, {}, heroDirectory(heroes.rows));
    expect((heroTableRows([row as HeroListRow])[0]?.cells.ban_rate as RichCell).text).toBe('No draft recorded');
    expect((heroTableRows(heroes.rows)[0]?.cells.ban_rate as RichCell).text).toMatch(/%$/);
  });

  it('shows bans and ban rate per hero from the facts, banned-only heroes included', () => {
    const rows = heroRowsFromFacts(facts, {}, heroDirectory(heroes.rows));
    const drafted = facts.scope_matches.filter((m) => m.drafted === 1).length;
    expect(rows.length).toBe(heroes.rows.length);
    for (const row of rows) {
      const bans = facts.ban_rows.filter((b) => b.hero_id === row.hero.hero_id).length;
      expect(row.bans).toBe(bans);
      expect(row.ban_rate).toMatchObject({ numerator: bans, denominator: drafted });
    }
  });

  it('names a hero missing from the directory by id', () => {
    const [row] = heroRowsFromFacts(facts, {}, {});
    expect(row?.hero.name).toMatch(/^Hero \d+$/);
  });
});

describe('hero page', () => {
  const page: PageHero = {
    ...read<PageHero>(`pages/hero/${heroes.rows[0]?.hero.hero_id}.json`),
  };

  it('labels the unknown patch with its reason', () => {
    const [first] = page.by_patch;
    if (first === undefined) throw new Error('fixture hero has no patch row');
    const unknown = { ...first, patch: { value: null, unavailable_reason: 'patch_unknown' as const } };
    expect(trendLabel(unknown)).toBe('Patch unknown');
    expect(trendRows([unknown])[0]?.id).toBe('unknown-0');
  });

  it('charts each trend row with its picks as the sample size', () => {
    const points = trendPoints(page.by_event);
    expect(points.map((p) => p.games)).toEqual(page.by_event.map((r) => r.picks));
    expect(points[0]?.label).toBe(page.by_event[0]?.event.name);
  });

  it('shows each trend row its own pick-rate denominator (Codex phase 4 r1)', () => {
    const [first] = page.by_event;
    if (first === undefined) throw new Error('fixture hero has no event row');
    const six = { ...first, picks: 2, pick_rate: rate(2, 6) };
    const forty = { ...first, picks: 8, pick_rate: rate(8, 40) };
    expect(TREND_COLUMNS('Event').map((c) => c.key)).toContain('matches');
    const rows = trendRows([six, forty]);
    expect(rows.map((r) => r.cells.matches)).toEqual([6, 40]);
    expect(rows.map((r) => r.cells.picks)).toEqual([2, 8]);
    const patchRows = trendRows(page.by_patch);
    expect(patchRows.map((r) => r.cells.matches)).toEqual(page.by_patch.map((r) => r.pick_rate.denominator));
  });

  it('links top players and recent matches', () => {
    const top = topPlayerRows(page.top_players);
    for (const row of top) expect((row.cells.player as RichCell).href).toMatch(/player\/\d+\/$/);
    const [recent] = recentMatchRows(page.recent_matches);
    expect((recent?.cells.date as RichCell).href).toMatch(/match\/\d+\/$/);
    expect(recent?.side).toBe(page.recent_matches[0]?.side);
  });
});
