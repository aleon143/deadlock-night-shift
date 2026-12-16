// @vitest-environment node
/**
 * Vitest half of the differential test (plan §7). `tests/differential` (pytest) computed every
 * metric for each scope in DuckDB SQL and wrote the results next to the facts rows they came
 * from. Here `scope.ts` and `metrics.ts` recompute them from those rows; any difference fails.
 */
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import type { FactsHeroMatch, FactsPlayerMatch, FactsTeamMatch } from '../src/lib/contracts.gen';
import {
  groupRows,
  percentileRanks,
  summarizeHeroes,
  summarizePlayerRows,
  summarizeTeamRows,
} from '../src/lib/metrics';
import { filterFacts, resolveScope, type ScopeFilter } from '../src/lib/scope';

/** A JSON value of the fixture's `expected` blocks. */
type Json = number | string | boolean | null | Json[] | { [key: string]: Json };

interface FixtureScope {
  name: string;
  filter: ScopeFilter;
  percentile_min_games: number;
  low_sample_threshold: number;
  expected: Record<'scope_matches' | 'all_players' | 'players' | 'all_teams' | 'teams' | 'heroes', Json>;
}

interface Fixture {
  facts: { player_match: FactsPlayerMatch; team_match: FactsTeamMatch; hero_match: FactsHeroMatch };
  scopes: FixtureScope[];
}

const fixture = JSON.parse(
  readFileSync(fileURLToPath(new URL('./fixtures/differential.json', import.meta.url)), 'utf8'),
) as Fixture;

/** Both sides do the same arithmetic on the same integers, so only rounding noise may differ. */
const RELATIVE_TOLERANCE = 1e-9;

/**
 * Reshapes a metrics result into the fixture's layout: a rate's interval becomes `low` and
 * `high`, and the reason of an unavailable value is dropped (SQL has no notion of it) after
 * checking that it is present exactly when the value is null.
 */
function comparable(value: unknown): Json {
  if (value === null || typeof value === 'number' || typeof value === 'string' || typeof value === 'boolean') {
    return value;
  }
  if (Array.isArray(value)) return value.map(comparable);
  const { unavailable_reason: reason, interval, ...rest } = value as Record<string, unknown>;
  if ('value' in rest) expect(reason !== undefined, 'a reason accompanies exactly the null values').toBe(rest.value === null);
  const out: { [key: string]: Json } = {};
  for (const [key, child] of Object.entries(rest)) out[key] = comparable(child);
  if (interval !== undefined) {
    const bounds = interval as { low: number; high: number } | null;
    out.low = bounds?.low ?? null;
    out.high = bounds?.high ?? null;
  }
  return out;
}

/** Fails with the path of the first value that differs between the two implementations. */
function expectSame(actual: Json, expected: Json, path: string): void {
  if (typeof expected === 'number' && typeof actual === 'number') {
    const tolerance = RELATIVE_TOLERANCE * Math.max(1, Math.abs(expected));
    expect(Math.abs(actual - expected), `${path}: ${actual} vs ${expected}`).toBeLessThanOrEqual(tolerance);
  } else if (Array.isArray(expected) && Array.isArray(actual)) {
    expect(actual.length, `${path}: number of items`).toBe(expected.length);
    expected.forEach((item, i) => expectSame(actual[i] ?? null, item, `${path}[${i}]`));
  } else if (expected !== null && actual !== null && typeof expected === 'object' && typeof actual === 'object') {
    const actualObject = actual as { [key: string]: Json };
    const expectedObject = expected as { [key: string]: Json };
    expect(Object.keys(actualObject).sort(), `${path}: keys`).toEqual(Object.keys(expectedObject).sort());
    for (const [key, item] of Object.entries(expectedObject)) {
      expectSame(actualObject[key] ?? null, item, `${path}.${key}`);
    }
  } else {
    expect(actual, path).toBe(expected);
  }
}

/** Everything `metrics.ts` computes for one scope, laid out like the fixture's `expected`. */
function computeScope(scope: FixtureScope): FixtureScope['expected'] {
  const { facts } = fixture;
  const options = { lowSampleThreshold: scope.low_sample_threshold };

  const playerScope = resolveScope(scope.filter, facts.player_match.dimensions);
  const playerRows = filterFacts(facts.player_match.rows, playerScope, 'player_hero');
  const players = [...groupRows(playerRows, (row) => row.account_id)]
    .sort(([a], [b]) => a - b)
    .map(([account_id, rows]) => ({ account_id, ...summarizePlayerRows(rows, options) }));
  const percentiles = percentileRanks(
    players.map((player) => ({ key: player.account_id, games: player.games, value: player.souls_per_min.value })),
    scope.percentile_min_games,
  );

  const teamScope = resolveScope(scope.filter, facts.team_match.dimensions);
  const teamRows = filterFacts(facts.team_match.rows, teamScope, 'team');
  const teams = [...groupRows(teamRows, (row) => row.team_id)]
    .sort(([a], [b]) => (a < b ? -1 : 1))
    .map(([team_id, rows]) => ({ team_id, ...summarizeTeamRows(rows, options) }));

  const heroScope = resolveScope(scope.filter, facts.hero_match.dimensions);
  return {
    scope_matches: filterFacts(facts.hero_match.scope_matches, heroScope, 'player_hero').length,
    all_players: comparable(summarizePlayerRows(playerRows, options)),
    players: comparable(
      players.map((player) => ({ ...player, souls_per_min_percentile: percentiles.get(player.account_id) })),
    ),
    all_teams: comparable(summarizeTeamRows(teamRows, options)),
    teams: comparable(teams),
    heroes: comparable(summarizeHeroes(facts.hero_match, scope.filter, options)),
  };
}

describe('metrics.ts agrees with the DuckDB reference', () => {
  it('covers about twenty scopes', () => {
    expect(fixture.scopes.length).toBeGreaterThanOrEqual(20);
  });

  it.each(fixture.scopes.map((scope) => [scope.name, scope] as const))('%s', (_name, scope) => {
    const actual = computeScope(scope);
    for (const [section, expected] of Object.entries(scope.expected)) {
      expectSame(actual[section as keyof FixtureScope['expected']], expected, section);
    }
  });

  it('includes scopes without any games, so zero denominators are exercised', () => {
    const empty = fixture.scopes.filter((scope) => scope.expected.scope_matches === 0);
    expect(empty.length).toBeGreaterThanOrEqual(2);
  });
});
