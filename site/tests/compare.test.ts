// @vitest-environment node
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import {
  COMPARE_METRICS,
  compareFilterDefs,
  comparePlayers,
  compareRows,
  metricCell,
  ordinal,
  percentileView,
  type CompareDirectory,
} from '../src/lib/compare';
import type { FactsPlayerMatch, PagePlayers } from '../src/lib/contracts.gen';
import { playerFilterDefs } from '../src/lib/entity-tables';
import { groupRows, percentile, summarizePlayerRows } from '../src/lib/metrics';
import { filterFacts, resolveScope } from '../src/lib/scope';
import { parseQuery } from '../src/lib/url-state';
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
    expect(winRate?.a).toMatchObject({ sub: expect.stringMatching(/^CI \d+–\d+% · \d+ games?$/) });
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
