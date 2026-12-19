// @vitest-environment node
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import {
  COMPARE_METRICS,
  compareColumns,
  compareFilterDefs,
  compareLabels,
  percentileExplanation,
  comparePlayers,
  compareRows,
  heroRows,
  percentileOrdinal,
  metricCell,
  ordinal,
  percentileView,
  type CompareDirectory,
} from '../src/lib/compare';
import type { FactsPlayerMatch, PagePlayers } from '../src/lib/contracts.gen';
import { playerFilterDefs } from '../src/lib/entity-tables';
import type { RichCell } from '../src/lib/table-types';
import { groupRows, percentile, summarizePlayerRows } from '../src/lib/metrics';
import { href } from '../src/lib/nav';
import { filterFacts, resolveScope } from '../src/lib/scope';
import { parseQuery } from '../src/lib/url-state';
import { disambiguateNames } from '../src/lib/search-index';
import { COMPARE_PLAYER_SCHEMA } from '../src/lib/compare';

const DATA = fileURLToPath(new URL('./fixtures/data/', import.meta.url));
const read = <T>(path: string): T => JSON.parse(readFileSync(DATA + path, 'utf-8')) as T;
const facts = read<FactsPlayerMatch>('facts/player_match.json');
const players = read<PagePlayers>('pages/players.json');
const directory: CompareDirectory = Object.fromEntries(
  players.rows.map((row) => [String(row.player.account_id), { player: row.player, current_team: row.current_team }]),
);
const [first, second] = [...players.rows].sort((x, y) => y.games - x.games);
if (!first || !second) throw new Error('fixture needs two players');
const A = first.player.account_id;
const B = second.player.account_id;

describe('comparePlayers', () => {
  it('summarises both players over the scope with metrics.ts', () => {
    const view = comparePlayers(facts, {}, { a: A, b: B }, directory, {}, 1);
    if (view.a.status !== 'ready' || view.b.status !== 'ready') throw new Error('expected two ready sides');
    const own = (id: number) => facts.rows.filter((row) => row.account_id === id);
    expect(view.a.summary).toEqual(summarizePlayerRows(own(A)));
    expect(view.b.summary).toEqual(summarizePlayerRows(own(B)));
    expect(view.scopePlayers).toBe(new Set(facts.rows.map((row) => row.account_id)).size);
    expect(view.a.player).toEqual(first.player);
    // Hero pool: one row per hero, games adding up to the player's games.
    const heroGames = view.a.heroes.reduce((total, row) => total + Number(row.cells.games), 0);
    expect(heroGames).toBe(view.a.summary.games);
  });

  it('ranks each player among every player of the scope with enough games', () => {
    const firstEvent = facts.dimensions.events[0];
    if (!firstEvent) throw new Error('fixture has no event');
    const filter = { event_id: firstEvent.event_id };
    const view = comparePlayers(facts, filter, { a: A, b: B }, directory, {}, 2);
    if (view.a.status !== 'ready') throw new Error('expected a ready side');
    const scoped = groupRows(filterFacts(facts.rows, resolveScope(filter, facts.dimensions), 'player_hero'), (r) => r.account_id);
    const population = [...scoped].map(([id, rows]) => {
      const s = summarizePlayerRows(rows);
      return { id, games: s.games, value: s.souls_per_min.value };
    });
    const me = population.find((p) => p.id === A);
    const expected = me ? percentile(me, population, 2) : null;
    const shown = view.a.percentiles.souls_per_min;
    if (expected === null) expect(shown.fill).toBeNull();
    else expect(shown.fill).toBe(expected);
  });

  it('ranks deaths with fewer as better', () => {
    const view = comparePlayers(facts, {}, { a: A, b: B }, directory, {}, 1);
    if (view.a.status !== 'ready') throw new Error('expected a ready side');
    const all = [...groupRows(facts.rows, (r) => r.account_id)].map(([id, rows]) => {
      const s = summarizePlayerRows(rows);
      return { id, games: s.games, value: s.deaths_per_game.value === null ? null : -s.deaths_per_game.value };
    });
    const me = all.find((p) => p.id === A);
    if (!me) throw new Error('player A has no rows');
    expect(view.a.percentiles.deaths_per_game.fill).toBe(percentile(me, all, 1));
  });

  it('leaves percentiles unavailable under the pool threshold (default 10 games)', () => {
    const view = comparePlayers(facts, {}, { a: A, b: B }, directory, {});
    if (view.a.status !== 'ready') throw new Error('expected a ready side');
    expect(view.minGames).toBe(10);
    for (const metric of COMPARE_METRICS) {
      expect(view.a.percentiles[metric.key]).toMatchObject({ fill: null, text: 'Under 10 games' });
    }
  });

  it('shows a known player without games in the scope as unavailable, not zero', () => {
    const empty = { region: 'SA' as const };
    const view = comparePlayers(facts, empty, { a: A, b: B }, directory, {}, 1);
    if (view.a.status !== 'ready') throw new Error('expected a ready side');
    expect(view.scopePlayers).toBe(0);
    expect(view.a.summary.games).toBe(0);
    const [, kdaMetric] = COMPARE_METRICS;
    if (!kdaMetric) throw new Error('missing metric');
    expect(metricCell(view.a.summary, kdaMetric).text).toBe('No games');
    expect(view.a.percentiles.kda).toMatchObject({ fill: null, text: 'No games' });
    expect(view.a.heroes).toEqual([]);
  });

  it('tells an empty slot from an unknown id', () => {
    const view = comparePlayers(facts, {}, { a: 0, b: 12345 }, directory, {});
    expect(view.a).toEqual({ slot: 'a', status: 'empty' });
    expect(view.b).toEqual({ slot: 'b', status: 'unknown', accountId: 12345 });
  });
});

describe('comparison table and labels', () => {
  it('lists games, record and every metric with its sample size', () => {
    const a = summarizePlayerRows(facts.rows.filter((row) => row.account_id === A));
    const b = summarizePlayerRows([]);
    const rows = compareRows(a, b);
    expect(rows.map((row) => row.id)).toEqual(['games', 'record', ...COMPARE_METRICS.map((m) => m.key)]);
    const winRate = rows.find((row) => row.id === 'win_rate')?.cells;
    expect(winRate?.a).toMatchObject({ sub: expect.stringMatching(/^CI \d+–\d+% · \d+ games?( · low sample)?$/) });
    expect(winRate?.b).toMatchObject({ text: 'No games' });
  });

  it('formats percentiles as ordinals with the rank', () => {
    expect(['1st', '2nd', '3rd', '4th', '11th', '12th', '13th', '21st', '100th'].join()).toBe(
      [1, 2, 3, 4, 11, 12, 13, 21, 100].map(ordinal).join(),
    );
    expect(percentileView({ value: 100 / 3, rank: 3, pool: 3 }, 10)).toEqual({ fill: 100 / 3, text: '33rd percentile', detail: 'rank 3 of 3' });
    expect(percentileView({ value: null, rank: null, pool: 1, unavailable_reason: 'not_applicable' }, 5)).toEqual({
      fill: null,
      text: 'Under 5 games',
      detail: 'not ranked · pool of 1 player',
    });
  });

  it('reuses the players explorer filters, with "min" as the percentile pool', () => {
    const defs = compareFilterDefs(playerFilterDefs(facts.dimensions, 10));
    expect(defs.map((d) => d.key)).toEqual(['min', 'event', 'last', 'region', 'stage', 'patch', 'side']);
    expect(defs[0]).toMatchObject({ label: 'Percentile pool', options: expect.arrayContaining([{ value: '10', label: '10+ games' }]) });
    expect(defs[0]?.options[0]?.value).toBe('10');
  });

  it('reads the players from the URL and ignores bad ids', () => {
    expect(parseQuery('?a=24362522&b=35187362&event=x', COMPARE_PLAYER_SCHEMA)).toEqual({ a: 24362522, b: 35187362 });
    expect(parseQuery('?a=abc&b=-4', COMPARE_PLAYER_SCHEMA)).toEqual({ a: 0, b: 0 });
  });
});

/** Synthetic facts: `games` rows for each player, `wins` of them won, one match per row. */
function syntheticFacts(players: { id: number; games: number; wins: number }[]): Pick<FactsPlayerMatch, 'dimensions' | 'rows'> {
  const template = facts.rows[0];
  if (!template) throw new Error('fixture has no rows');
  let match = 1;
  const rows = players.flatMap(({ id, games, wins }) =>
    Array.from({ length: games }, (_, i) => ({ ...template, account_id: id, match_id: match++, wins: (i < wins ? 1 : 0) as 0 | 1, abandoned: 0 as const })),
  );
  return { dimensions: facts.dimensions, rows };
}
const synthDirectory = (names: Record<number, string>): CompareDirectory =>
  Object.fromEntries(
    Object.entries(names).map(([id, name]) => [id, { player: { account_id: Number(id), name, name_source: 'curated' as const }, current_team: null }]),
  );

describe('percentile explanation (Codex phase 5 r1, finding 1)', () => {
  it('ranks a tied maximum below 100 when a player under the threshold is in scope', () => {
    // Three players with 10, 10 and 1 games and the same win rate: the pool is the two with 10+.
    const synth = syntheticFacts([
      { id: 1, games: 10, wins: 10 },
      { id: 2, games: 10, wins: 10 },
      { id: 3, games: 1, wins: 1 },
    ]);
    const view = comparePlayers(synth, {}, { a: 1, b: 2 }, synthDirectory({ 1: 'One', 2: 'Two', 3: 'Three' }), {}, 10);
    if (view.a.status !== 'ready' || view.b.status !== 'ready') throw new Error('expected two ready sides');
    expect(view.scopePlayers).toBe(3);
    for (const side of [view.a, view.b]) {
      expect(side.percentiles.win_rate).toMatchObject({ fill: 50, text: '50th percentile' });
      expect(side.percentiles.win_rate.detail).toMatch(/^rank 1 of 2\b/);
    }
  });

  it('never names the scope population as the pool, and promises 100 only to an untied best value', () => {
    const text = percentileExplanation(10);
    expect(text).toContain('10+ games');
    expect(text).toMatch(/untied/);
    expect(text).not.toMatch(/the best value is 100|100 is the best value/);
    expect(text).not.toMatch(/\d+ players/);
  });

  it('glossary definition says only an untied best value is guaranteed 100', () => {
    const glossary = JSON.parse(readFileSync(fileURLToPath(new URL('../../src/dlns/export/glossary.json', import.meta.url)), 'utf-8')) as {
      metric_id: string;
      definition: string;
    }[];
    const entry = glossary.find((e) => e.metric_id === 'percentile');
    expect(entry?.definition).toMatch(/untied/);
    expect(entry?.definition).not.toMatch(/so the best value is 100/);
  });
});

describe('low-sample warnings (Codex phase 5 r1, finding 2)', () => {
  const synth = syntheticFacts([
    { id: 1, games: 1, wins: 1 },
    { id: 2, games: 12, wins: 6 },
  ]);
  // Pool of 1+ games: both are ranked, so the warning cannot come from the percentile threshold.
  const view = comparePlayers(synth, {}, { a: 1, b: 2 }, synthDirectory({ 1: 'Rookie', 2: 'Veteran' }), {}, 1);
  if (view.a.status !== 'ready' || view.b.status !== 'ready') throw new Error('expected two ready sides');
  const rows = compareRows(view.a.summary, view.b.summary);

  it('flags in text every metric of the player under 10 games, and none of the other', () => {
    for (const metric of COMPARE_METRICS) {
      const cells = rows.find((row) => row.id === metric.key)?.cells;
      expect((cells?.a as { sub?: string }).sub, metric.key).toMatch(/low sample/i);
      expect((cells?.b as { sub?: string }).sub ?? '', metric.key).not.toMatch(/low sample/i);
    }
    const games = rows.find((row) => row.id === 'games')?.cells;
    expect((games?.a as { sub?: string }).sub).toMatch(/low sample/i);
    expect((games?.b as { sub?: string }).sub ?? '').not.toMatch(/low sample/i);
  });

  it('flags the ranked percentile of the low-sample player only', () => {
    for (const metric of COMPARE_METRICS) {
      expect(view.a.status === 'ready' && view.a.percentiles[metric.key].fill).not.toBeNull();
      expect(view.a.status === 'ready' && view.a.percentiles[metric.key].detail).toMatch(/low sample/i);
      expect(view.b.status === 'ready' && view.b.percentiles[metric.key].detail).not.toMatch(/low sample/i);
    }
  });

  it('uses the metric sample size, not only the games count', () => {
    expect(percentileView({ value: 100, rank: 1, pool: 3 }, 1, 4)).toMatchObject({ detail: 'rank 1 of 3 · low sample (4 games)' });
    expect(percentileView({ value: 100, rank: 1, pool: 3 }, 1, 10)).toMatchObject({ detail: 'rank 1 of 3' });
  });
});

describe('identical handles (Codex phase 5 r1, finding 5)', () => {
  const synth = syntheticFacts([
    { id: 914913299, games: 2, wins: 1 },
    { id: 1217629348, games: 3, wins: 2 },
  ]);
  const dir = synthDirectory({ 914913299: 'Mayonese', 1217629348: 'Mayonese' });

  it('links the player columns when hrefs are given', () => {
    const cols = compareColumns('A', 'B', { a: '/player/1/', b: '/player/2/' });
    expect(cols.map((c) => c.href)).toEqual([undefined, '/player/1/', '/player/2/']);
    expect(compareColumns('A', 'B').every((c) => c.href === undefined)).toBe(true);
  });

  it('appends the account id to both labels when two accounts share a handle', () => {
    const view = comparePlayers(synth, {}, { a: 914913299, b: 1217629348 }, dir, {}, 1);
    const labels = compareLabels(view);
    expect(labels).toEqual({ a: 'Mayonese (914913299)', b: 'Mayonese (1217629348)' });
    expect(compareColumns(labels.a, labels.b).map((c) => c.label)).toEqual(['Metric', 'Mayonese (914913299)', 'Mayonese (1217629348)']);
  });

  it('keeps plain names when they differ, and when both slots hold the same account', () => {
    const other = comparePlayers(synth, {}, { a: 914913299, b: 1217629348 }, synthDirectory({ 914913299: 'Mayonese', 1217629348: 'rocaine' }), {}, 1);
    expect(compareLabels(other)).toEqual({ a: 'Mayonese', b: 'rocaine' });
    const same = comparePlayers(synth, {}, { a: 914913299, b: 914913299 }, dir, {}, 1);
    expect(compareLabels(same)).toEqual({ a: 'Mayonese', b: 'Mayonese' });
  });

  it('disambiguates picker suggestions by account id, case- and spacing-insensitively', () => {
    const labels = disambiguateNames([
      { id: '914913299', name: 'Mayonese' },
      { id: '1217629348', name: 'mayonese ' },
      { id: '24362522', name: 'Bischu' },
    ]);
    expect(labels.get('914913299')).toBe('Mayonese (914913299)');
    expect(labels.get('1217629348')).toBe('mayonese (1217629348)');
    expect(labels.get('24362522')).toBe('Bischu');
  });
});

describe('Codex phase 5 r2', () => {
  it('P5-1: only an exact 100 reads "100th percentile"; near-100 values keep a decimal', () => {
    expect(percentileOrdinal(100)).toBe('100th');
    expect(percentileOrdinal(99.5)).toBe('99.5th'); // tied leaders among 200 players
    expect(percentileOrdinal(99.96)).toBe('99.9th');
    expect(percentileOrdinal(99)).toBe('99th');
    expect(percentileView({ value: 99.5, rank: 199, pool: 200 }, 10).text).toBe('99.5th percentile');
  });

  it('P5-2: hero-pool souls/min says low sample when abandons leave fewer than 10 games', () => {
    const template = facts.rows[0];
    if (!template) throw new Error('fixture has no rows');
    const rows = Array.from({ length: 10 }, (_, i) => ({
      ...template,
      account_id: 1,
      match_id: 950_000 + i,
      hero_id: template.hero_id,
      net_worth: 30_000,
      duration_s: 1_800,
      abandoned: (i === 0 ? 1 : 0) as 0 | 1,
    }));
    const [row] = heroRows(rows, {}, 10);
    expect(row?.lowSample).toBe(false);
    expect((row?.cells.spm as { sub?: string }).sub).toContain('low sample');
  });
});

describe('hero portraits (contract 1.2.0, docs/schema.md "Hero art")', () => {
  const heroCell = (row: { cells: Record<string, unknown> } | undefined) => row?.cells.hero as RichCell;

  it('heroRows resolves the exported path under the site base; null without art or outside the map', () => {
    const [x, y, z] = facts.rows;
    if (!x || !y || !z) throw new Error('fixture needs three rows');
    const rows = [
      { ...x, hero_id: 15 },
      { ...y, hero_id: 16 },
      { ...z, hero_id: 17 },
    ];
    const portraits = { '15': 'data/heroes/15/portrait.webp', '16': null };
    const byId = new Map(heroRows(rows, { '15': 'Bebop' }, 10, portraits).map((row) => [row.id, heroCell(row)]));
    expect(byId.get('15')).toEqual({ text: 'Bebop', href: '/hero/15/', portrait: href('data/heroes/15/portrait.webp') });
    expect(byId.get('15')?.portrait).toMatch(/^\/.*data\/heroes\/15\/portrait\.webp$/);
    expect(byId.get('16')).toHaveProperty('portrait', null); // exported without art
    expect(byId.get('17')).toHaveProperty('portrait', null); // not in the map
  });

  it('heroRows without the map still sets portrait, as null (initials fallback)', () => {
    const rows = facts.rows.slice(0, 5);
    const cells = heroRows(rows, {}, 10).map(heroCell);
    expect(cells.length).toBeGreaterThan(0);
    for (const cell of cells) expect(cell).toHaveProperty('portrait', null);
  });

  it('comparePlayers threads the map to the hero pools of both players', () => {
    const portraits: Record<string, string | null> = Object.fromEntries(
      [...new Set(facts.rows.filter((row) => row.account_id === A).map((row) => row.hero_id))].map((id) => [
        String(id),
        `data/heroes/${id}/portrait.webp`,
      ]),
    );
    const view = comparePlayers(facts, {}, { a: A, b: B }, directory, {}, 1, 10, portraits);
    if (view.a.status !== 'ready' || view.b.status !== 'ready') throw new Error('expected two ready sides');
    expect(view.a.heroes.length).toBeGreaterThan(0);
    for (const row of view.a.heroes) expect(heroCell(row).portrait).toBe(href(`data/heroes/${row.id}/portrait.webp`));
    for (const row of view.b.heroes) {
      expect(heroCell(row).portrait).toBe(row.id in portraits ? href(`data/heroes/${row.id}/portrait.webp`) : null);
    }
    // The argument is optional: existing callers get null portraits and unchanged statistics.
    const plain = comparePlayers(facts, {}, { a: A, b: B }, directory, {}, 1);
    if (plain.a.status !== 'ready') throw new Error('expected a ready side');
    for (const row of plain.a.heroes) expect(heroCell(row)).toHaveProperty('portrait', null);
    expect(plain.a.summary).toEqual(view.a.summary);
    expect(plain.a.heroes.map((row) => row.cells.games)).toEqual(view.a.heroes.map((row) => row.cells.games));
  });
});
