import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import type { FactsHeroMatch, PageHero, PageHeroes } from '../src/lib/contracts.gen';
import {
  heroDirectory,
  heroFilterDefs,
  heroRowsFromFacts,
  heroTableRows,
  recentMatchRows,
  topPlayerRows,
  trendLabel,
  trendPoints,
  trendRows,
} from '../src/lib/hero-tables';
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

  it('links top players and recent matches', () => {
    const top = topPlayerRows(page.top_players);
    for (const row of top) expect((row.cells.player as RichCell).href).toMatch(/player\/\d+\/$/);
    const [recent] = recentMatchRows(page.recent_matches);
    expect((recent?.cells.date as RichCell).href).toMatch(/match\/\d+\/$/);
    expect(recent?.side).toBe(page.recent_matches[0]?.side);
  });
});
