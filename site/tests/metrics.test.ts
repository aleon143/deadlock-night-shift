import { describe, expect, it } from 'vitest';
import type { FactsHeroMatch, ScopeDimensions } from '../src/lib/contracts.gen';
import {
  groupRows,
  isLowSample,
  kda,
  perGame,
  perMinute,
  percentile,
  percentileRanks,
  banRate,
  draftedMatchCount,
  pickRate,
  rate,
  sideWinRates,
  summarizeHeroes,
  summarizePlayerRows,
  summarizeTeamRows,
  wilson,
  type HeroBanRow,
  type HeroMatchRow,
  type PlayerMatchRow,
  type ScopeMatch,
  type TeamMatchRow,
} from '../src/lib/metrics';

/** Scope keys of an ordinary eligible game; the metrics under test do not read them. */
const KEYS = {
  status: 'eligible',
  event_id: 'shift06',
  region: 'APAC',
  stage: 'finals',
  series_id: null,
  patch_id: null,
} as const;

function playerRow(overrides: Partial<PlayerMatchRow>): PlayerMatchRow {
  return {
    ...KEYS,
    match_id: 1,
    account_id: 100,
    hero_id: 25,
    team_id: 'auskr',
    side: 'amber',
    games: 1,
    wins: 0,
    kills: 0,
    deaths: 0,
    assists: 0,
    net_worth: 0,
    last_hits: 0,
    denies: 0,
    damage: 0,
    healing: 0,
    duration_s: 1800,
    abandoned: 0,
    mvp: 0,
    mvp_estimated: 0,
    ...overrides,
  };
}

function teamRow(overrides: Partial<TeamMatchRow>): TeamMatchRow {
  return {
    ...KEYS,
    match_id: 1,
    team_id: 'auskr',
    opponent_team_id: 'team-focus',
    side: 'amber',
    games: 1,
    wins: 0,
    kills: 0,
    deaths: 0,
    assists: 0,
    net_worth: 0,
    damage: 0,
    healing: 0,
    duration_s: 1800,
    objectives_taken: 0,
    objectives_lost: 0,
    guardians_taken: 0,
    objective_damage: 0,
    first_guardian_decided: 0,
    first_guardian: 0,
    mid_boss_claims: 0,
    match_mid_boss_claims: 0,
    soul_lead_720: null,
    comeback_wins: 0,
    comeback_decided_wins: 0,
    ...overrides,
  };
}

/**
 * Three games of one player, chosen so every exclusion rule changes a number:
 * a win, a loss without recorded damage, and a loss the player abandoned.
 */
const PLAYER_ROWS = [
  playerRow({ wins: 1, kills: 5, deaths: 2, assists: 10, net_worth: 30000, last_hits: 200, denies: 4, damage: 20000, healing: 1000, duration_s: 1800 }),
  playerRow({ kills: 3, deaths: 4, assists: 5, net_worth: 18000, last_hits: 100, denies: 2, damage: null, healing: 500, duration_s: 1200 }),
  playerRow({ kills: 0, deaths: 6, assists: 1, net_worth: 5000, last_hits: 20, denies: 0, damage: 3000, healing: 0, duration_s: 2400, abandoned: 1 }),
];

describe('wilson', () => {
  it('matches a known 95% interval', () => {
    const [low, high] = wilson(26, 38) ?? [];
    expect(low).toBeCloseTo(0.525442, 6);
    expect(high).toBeCloseTo(0.809154, 6);
  });
  it('has a lower bound of exactly 0 at 0/n and an upper bound z²/(n + z²)', () => {
    const [low, high] = wilson(0, 10) ?? [];
    expect(low).toBe(0);
    expect(high).toBeCloseTo(0.277533, 6);
  });
  it('has an upper bound of exactly 1 at n/n and a lower bound n/(n + z²)', () => {
    const [low, high] = wilson(10, 10) ?? [];
    expect(low).toBeCloseTo(0.722467, 6);
    expect(high).toBe(1);
  });
  it('is symmetric: the interval of k/n mirrors that of (n - k)/n', () => {
    const [low, high] = wilson(1, 3) ?? [];
    const [mirrorLow, mirrorHigh] = wilson(2, 3) ?? [];
    expect(low).toBeCloseTo(0.061492, 6);
    expect(high).toBeCloseTo(0.79234, 6);
    expect(mirrorLow).toBeCloseTo(1 - (high ?? 0), 12);
    expect(mirrorHigh).toBeCloseTo(1 - (low ?? 0), 12);
  });
  it('returns null without trials', () => {
    expect(wilson(0, 0)).toBeNull();
  });
});

describe('rate', () => {
  it('carries counts, value, interval and the low-sample flag', () => {
    const r = rate(1, 2);
    expect(r.value).toBe(0.5);
    expect(r).toMatchObject({ numerator: 1, denominator: 2, low_sample: true });
    expect(r.interval?.level).toBe(0.95);
    expect(r.interval?.low).toBeCloseTo(0.094531, 6);
    expect(r.interval?.high).toBeCloseTo(0.905469, 6);
    expect('unavailable_reason' in r).toBe(false);
  });
  it('is unavailable with a reason, not 0 or NaN, when the denominator is 0', () => {
    expect(rate(0, 0)).toEqual({
      value: null,
      numerator: 0,
      denominator: 0,
      interval: null,
      low_sample: true,
      unavailable_reason: 'no_games',
    });
    expect(rate(0, 0, { emptyReason: 'no_snapshot' }).unavailable_reason).toBe('no_snapshot');
  });
  it('flags a denominator under the threshold and not one at it', () => {
    expect(rate(4, 9).low_sample).toBe(true);
    expect(rate(4, 10).low_sample).toBe(false);
    expect(rate(4, 9, { lowSampleThreshold: 5 }).low_sample).toBe(false);
    expect(rate(0, 0, { lowSampleThreshold: null }).low_sample).toBe(false);
  });
  it('omits the interval on request and keeps the value', () => {
    expect(rate(3, 6, { interval: false })).toMatchObject({ value: 0.5, interval: null });
  });
  it('rejects counts that are not a proportion', () => {
    expect(() => rate(3, 2)).toThrow(RangeError);
    expect(() => rate(-1, 2)).toThrow(RangeError);
  });
});

describe('isLowSample', () => {
  it('uses a threshold of 10 games by default', () => {
    expect(isLowSample(9)).toBe(true);
    expect(isLowSample(10)).toBe(false);
    expect(isLowSample(3, 3)).toBe(false);
  });
});

describe('kda', () => {
  it('divides summed kills and assists by summed deaths', () => {
    // (8 + 16) / 12, not the mean of 7.5, 2 and 1/6.
    expect(kda(PLAYER_ROWS)).toEqual({ value: 2, n: 3 });
  });
  it('divides by 1 when nobody died', () => {
    expect(kda([playerRow({ kills: 4, assists: 3 })])).toEqual({ value: 7, n: 1 });
  });
  it('is unavailable without games', () => {
    expect(kda([])).toEqual({ value: null, n: 0, unavailable_reason: 'no_games' });
  });
});

describe('perMinute', () => {
  it('is a ratio of sums over rows that were not abandoned', () => {
    // (30000 + 18000) souls over (1800 + 1200) s = 50 min; the abandoned game is left out.
    expect(perMinute(PLAYER_ROWS, (row) => row.net_worth)).toEqual({ value: 960, n: 2 });
  });
  it('drops a row without the stat from the minutes as well', () => {
    // Only the first game has damage and was finished: 20000 over 30 min.
    const stat = perMinute(PLAYER_ROWS, (row) => row.damage);
    expect(stat.n).toBe(1);
    expect(stat.value).toBeCloseTo(666.666667, 6);
  });
  it('says why it is unavailable', () => {
    const abandoned = [playerRow({ abandoned: 1, net_worth: 9000 })];
    const unrecorded = [playerRow({ damage: null })];
    expect(perMinute([], (row: PlayerMatchRow) => row.net_worth)).toEqual({ value: null, n: 0, unavailable_reason: 'no_games' });
    expect(perMinute(abandoned, (row) => row.net_worth)).toEqual({ value: null, n: 0, unavailable_reason: 'not_applicable' });
    expect(perMinute(unrecorded, (row) => row.damage)).toEqual({ value: null, n: 0, unavailable_reason: 'not_recorded' });
  });
  it('counts a recorded zero as a value', () => {
    expect(perMinute([playerRow({ healing: 0 })], (row) => row.healing)).toEqual({ value: 0, n: 1 });
  });
});

describe('perGame', () => {
  it('averages over rows that have the stat', () => {
    expect(perGame([{ v: 4 }, { v: null }, { v: 8 }], (row) => row.v)).toEqual({ value: 6, n: 2 });
  });
  it('is unavailable without games or without any recorded value', () => {
    expect(perGame([], (row: { v: number }) => row.v)).toEqual({ value: null, n: 0, unavailable_reason: 'no_games' });
    expect(perGame([{ v: null }], (row) => row.v, 'no_snapshot')).toEqual({ value: null, n: 0, unavailable_reason: 'no_snapshot' });
  });
});

describe('summarizePlayerRows', () => {
  const summary = summarizePlayerRows(PLAYER_ROWS);

  it('counts games, wins and losses, abandoned games included', () => {
    expect(summary).toMatchObject({ games: 3, wins: 1, losses: 2, low_sample: true });
  });
  it('gives the win rate with its Wilson interval', () => {
    expect(summary.win_rate).toMatchObject({ numerator: 1, denominator: 3, low_sample: true });
    expect(summary.win_rate.value).toBeCloseTo(1 / 3, 12);
    expect(summary.win_rate.interval?.low).toBeCloseTo(0.061492, 6);
    expect(summary.win_rate.interval?.high).toBeCloseTo(0.79234, 6);
  });
  it('gives per-game and per-minute averages', () => {
    expect(summary.kda).toEqual({ value: 2, n: 3 });
    expect(summary.kills_per_game.value).toBeCloseTo(8 / 3, 12);
    expect(summary.deaths_per_game).toEqual({ value: 4, n: 3 });
    expect(summary.assists_per_game.value).toBeCloseTo(16 / 3, 12);
    expect(summary.souls_per_min).toEqual({ value: 960, n: 2 });
    expect(summary.healing_per_min).toEqual({ value: 30, n: 2 });
    expect(summary.last_hits_per_min).toEqual({ value: 6, n: 2 });
    expect(summary.denies_per_min).toEqual({ value: 0.12, n: 2 });
    expect(summary.damage_per_min.n).toBe(1);
  });
  it('honours an adjusted low-sample threshold', () => {
    const relaxed = summarizePlayerRows(PLAYER_ROWS, { lowSampleThreshold: 3 });
    expect(relaxed.low_sample).toBe(false);
    expect(relaxed.win_rate.low_sample).toBe(false);
  });
  it('returns unavailable values, not zeros, for an empty scope', () => {
    const empty = summarizePlayerRows([]);
    expect(empty).toMatchObject({ games: 0, wins: 0, losses: 0, low_sample: true });
    expect(empty.win_rate).toMatchObject({ value: null, interval: null, unavailable_reason: 'no_games' });
    for (const stat of [empty.kda, empty.kills_per_game, empty.souls_per_min, empty.damage_per_min]) {
      expect(stat).toEqual({ value: null, n: 0, unavailable_reason: 'no_games' });
    }
  });
});

describe('summarizeTeamRows', () => {
  /** A win with everything decided, a loss where nothing can be told, and a comeback win. */
  const rows = [
    teamRow({ wins: 1, side: 'amber', kills: 30, deaths: 20, assists: 60, net_worth: 240000, damage: 200000, healing: 50000, duration_s: 2400, objective_damage: 30000, first_guardian_decided: 1, first_guardian: 1, mid_boss_claims: 2, match_mid_boss_claims: 4, soul_lead_720: 1750 }),
    teamRow({ wins: 0, side: 'sapphire', kills: 10, deaths: 25, assists: 15, net_worth: 90000, damage: null, healing: 20000, duration_s: 1200, objective_damage: 10000 }),
    teamRow({ wins: 1, side: 'sapphire', kills: 20, deaths: 5, assists: 45, net_worth: 180000, damage: 150000, healing: null, duration_s: 1800, objective_damage: 20000, first_guardian_decided: 1, first_guardian: 0, mid_boss_claims: 1, match_mid_boss_claims: 2, soul_lead_720: -750, comeback_wins: 1, comeback_decided_wins: 1 }),
  ];
  const summary = summarizeTeamRows(rows);

  it('counts the record', () => {
    expect(summary).toMatchObject({ games: 3, wins: 2, losses: 1, low_sample: true });
    expect(summary.win_rate).toMatchObject({ numerator: 2, denominator: 3 });
  });
  it('gives team KDA and per-minute rates as ratios of sums', () => {
    expect(summary.kda).toEqual({ value: (60 + 120) / 50, n: 3 });
    expect(summary.souls_per_min).toEqual({ value: 510000 / 90, n: 3 });
    // The game with a player lacking damage leaves the minutes too: 350000 over 70 min.
    expect(summary.damage_per_min).toEqual({ value: 5000, n: 2 });
    expect(summary.healing_per_min).toEqual({ value: 70000 / 60, n: 2 });
  });
  it('averages objective damage over games', () => {
    expect(summary.objective_damage_per_game).toEqual({ value: 20000, n: 3 });
  });
  it('divides first guardians by decided games only', () => {
    expect(summary.first_guardian_rate).toMatchObject({ numerator: 1, denominator: 2, value: 0.5 });
  });
  it('gives mid boss control as a share of claims, without an interval', () => {
    expect(summary.mid_boss_control).toMatchObject({ numerator: 3, denominator: 6, value: 0.5, interval: null });
  });
  it('averages the soul lead at 12:00 over games that have the snapshot', () => {
    expect(summary.soul_lead_720).toEqual({ value: 500, n: 2 });
  });
  it('divides comeback wins by wins the snapshots can judge', () => {
    expect(summary.comeback_rate).toMatchObject({ numerator: 1, denominator: 1, value: 1 });
    expect(summary.comeback_rate.interval?.low).toBeCloseTo(0.206549, 6);
    expect(summary.comeback_rate.interval?.high).toBe(1);
  });
  it('splits the record by side', () => {
    expect(summary.side_split.amber).toMatchObject({ numerator: 1, denominator: 1, value: 1 });
    expect(summary.side_split.sapphire).toMatchObject({ numerator: 1, denominator: 2, value: 0.5 });
    expect(sideWinRates(rows)).toEqual(summary.side_split);
  });

  it('gives the reason when games exist but none can decide a metric', () => {
    const undecided = summarizeTeamRows([teamRow({ wins: 1 }), teamRow({ wins: 0 })]);
    expect(undecided.first_guardian_rate).toMatchObject({ value: null, denominator: 0, unavailable_reason: 'not_destroyed' });
    expect(undecided.mid_boss_control).toMatchObject({ value: null, unavailable_reason: 'not_applicable' });
    expect(undecided.soul_lead_720).toEqual({ value: null, n: 0, unavailable_reason: 'no_snapshot' });
    expect(undecided.comeback_rate).toMatchObject({ value: null, unavailable_reason: 'no_snapshot' });
    expect(undecided.side_split.sapphire).toMatchObject({ value: null, unavailable_reason: 'no_games' });
    // An objective damage of 0 is a recorded value.
    expect(undecided.objective_damage_per_game).toEqual({ value: 0, n: 2 });
  });
  it('says a comeback rate does not apply to a team without wins', () => {
    const winless = summarizeTeamRows([teamRow({ wins: 0 })]);
    expect(winless.comeback_rate).toMatchObject({ value: null, unavailable_reason: 'not_applicable' });
  });
  it('reports no_games for every metric of an empty scope', () => {
    const empty = summarizeTeamRows([]);
    expect(empty).toMatchObject({ games: 0, wins: 0, losses: 0 });
    for (const r of [empty.win_rate, empty.first_guardian_rate, empty.mid_boss_control, empty.comeback_rate, empty.side_split.amber]) {
      expect(r).toMatchObject({ value: null, interval: null, unavailable_reason: 'no_games' });
    }
    for (const stat of [empty.kda, empty.souls_per_min, empty.objective_damage_per_game, empty.soul_lead_720]) {
      expect(stat).toEqual({ value: null, n: 0, unavailable_reason: 'no_games' });
    }
  });
});

describe('hero metrics', () => {
  const dimensions: ScopeDimensions = { events: [], regions: [], stages: [], patches: [] };
  const match = (match_id: number, status: ScopeMatch['status']): ScopeMatch => ({ ...KEYS, match_id, status, duration_s: 1800, drafted: 0 });
  const pick = (match_id: number, hero_id: number, side: HeroMatchRow['side'], wins: 0 | 1, status: HeroMatchRow['status'] = 'eligible'): HeroMatchRow => ({
    ...KEYS,
    status,
    match_id,
    hero_id,
    side,
    picks: 1,
    wins,
    kills: 2,
    deaths: 1,
    assists: 4,
    net_worth: 30000,
    damage: 15000,
    healing: 0,
    duration_s: 1800,
    abandoned: 0,
  });
  /** Hero 25: amber win, sapphire loss, amber win in a no-sides game. Hero 67: sapphire only. */
  const facts: Pick<FactsHeroMatch, 'dimensions' | 'rows' | 'scope_matches' | 'ban_rows'> = {
    dimensions,
    ban_rows: [],
    scope_matches: [match(1, 'eligible'), match(2, 'eligible'), match(3, 'eligible_no_sides')],
    rows: [
      pick(1, 25, 'amber', 1),
      pick(1, 67, 'sapphire', 0),
      pick(2, 25, 'sapphire', 0),
      pick(3, 25, 'amber', 1, 'eligible_no_sides'),
    ],
  };

  it('counts picks on either side over all matches when no side is filtered', () => {
    const [warden, paige] = summarizeHeroes(facts, {});
    expect(warden).toMatchObject({ hero_id: 25, picks: 3, wins: 2, low_sample: true });
    expect(warden?.pick_rate).toMatchObject({ numerator: 3, denominator: 3, value: 1, low_sample: false });
    expect(warden?.win_rate).toMatchObject({ numerator: 2, denominator: 3, low_sample: true });
    expect(paige?.pick_rate.value).toBeCloseTo(1 / 3, 12);
    expect(warden?.kda).toEqual({ value: 6, n: 3 });
    expect(warden?.souls_per_min).toEqual({ value: 1000, n: 3 });
  });
  it('under a side filter counts picks on that side over eligible matches only', () => {
    const amber = summarizeHeroes(facts, { side: 'amber' });
    expect(amber.map((hero) => hero.hero_id)).toEqual([25]);
    expect(amber[0]?.pick_rate).toMatchObject({ numerator: 1, denominator: 2, value: 0.5 });
    expect(amber[0]?.win_rate).toMatchObject({ numerator: 1, denominator: 1, value: 1 });

    const [warden, paige] = summarizeHeroes(facts, { side: 'sapphire' });
    expect(warden?.pick_rate).toMatchObject({ numerator: 1, denominator: 2 });
    expect(warden?.win_rate).toMatchObject({ numerator: 0, denominator: 1, value: 0 });
    expect(paige?.pick_rate).toMatchObject({ numerator: 1, denominator: 2 });
  });
  it('gives an interval to the pick rate and no low-sample flag', () => {
    const [warden] = summarizeHeroes(facts, { side: 'amber' });
    expect(warden?.pick_rate.interval?.low).toBeCloseTo(0.094531, 6);
    expect(warden?.pick_rate.low_sample).toBe(false);
  });
  it('is unavailable when the scope has no matches', () => {
    expect(summarizeHeroes(facts, { region: 'SA' })).toEqual([]);
    expect(pickRate([], [])).toMatchObject({ value: null, denominator: 0, unavailable_reason: 'no_games' });
  });
});

describe('ban rate', () => {
  const dimensions: ScopeDimensions = { events: [], regions: [], stages: [], patches: [] };
  const match = (match_id: number, drafted: 0 | 1, status: ScopeMatch['status'] = 'eligible', region: ScopeMatch['region'] = 'APAC'): ScopeMatch => ({
    ...KEYS,
    region,
    match_id,
    status,
    duration_s: 1800,
    drafted,
  });
  const ban = (match_id: number, hero_id: number, side: HeroBanRow['side'], status: HeroBanRow['status'] = 'eligible', region: HeroBanRow['region'] = 'APAC'): HeroBanRow => ({
    ...KEYS,
    region,
    status,
    match_id,
    hero_id,
    side,
    bans: 1,
  });
  const pick = (match_id: number, hero_id: number, side: HeroMatchRow['side']): HeroMatchRow => ({
    ...KEYS,
    match_id,
    hero_id,
    side,
    picks: 1,
    wins: 1,
    kills: 1,
    deaths: 1,
    assists: 1,
    net_worth: 1000,
    damage: 1000,
    healing: 0,
    duration_s: 1800,
    abandoned: 0,
  });

  it('is bans over drafted matches, not over all matches in scope', () => {
    const matches = [...Array.from({ length: 10 }, (_, i) => match(i + 1, 1)), ...[11, 12, 13, 14].map((id) => match(id, 0))];
    const bans = [ban(1, 7, 'amber'), ban(2, 7, 'sapphire'), ban(3, 7, 'amber')];
    expect(banRate(bans, matches)).toMatchObject({ numerator: 3, denominator: 10, value: 0.3, low_sample: false });
  });
  it('is unavailable (no_draft), not 0, when no match in scope has a draft', () => {
    const rate = banRate([], [match(1, 0), match(2, 0)]);
    expect(rate).toMatchObject({ numerator: 0, denominator: 0, value: null, interval: null, unavailable_reason: 'no_draft' });
  });
  it('counts drafted matches in draftedMatchCount, honouring the filter', () => {
    const facts = { dimensions, rows: [], ban_rows: [], scope_matches: [match(1, 1), match(2, 0), match(3, 1, 'eligible_no_sides'), match(4, 1, 'eligible', 'EU')] };
    expect(draftedMatchCount(facts, {})).toBe(3);
    expect(draftedMatchCount(facts, { region: 'EU' })).toBe(1);
    expect(draftedMatchCount(facts, { side: 'amber' })).toBe(2);
    expect(draftedMatchCount({ ...facts, scope_matches: [match(1, 0)] }, {})).toBe(0);
  });
  it('lists a hero that was banned but never picked in scope, with picks 0', () => {
    const facts = {
      dimensions,
      scope_matches: [match(1, 1), match(2, 1, 'eligible', 'EU')],
      rows: [pick(1, 25, 'amber')],
      ban_rows: [ban(1, 67, 'sapphire'), ban(2, 25, 'amber', 'eligible', 'EU')],
    };
    const all = summarizeHeroes(facts, {});
    expect(all.map((h) => h.hero_id)).toEqual([25, 67]);
    expect(all[1]).toMatchObject({ hero_id: 67, picks: 0, wins: 0, bans: 1 });
    expect(all[1]?.win_rate).toMatchObject({ value: null, unavailable_reason: 'no_games' });
    expect(all[1]?.ban_rate).toMatchObject({ numerator: 1, denominator: 2, value: 0.5 });
    // Region EU: hero 25 is banned there but not picked there.
    const eu = summarizeHeroes(facts, { region: 'EU' });
    expect(eu).toHaveLength(1);
    expect(eu[0]).toMatchObject({ hero_id: 25, picks: 0, bans: 1 });
    expect(eu[0]?.ban_rate).toMatchObject({ numerator: 1, denominator: 1 });
  });
  it('gives every hero the same denominator and a no_draft ban rate when nothing is drafted', () => {
    const facts = { dimensions, scope_matches: [match(1, 0)], rows: [pick(1, 25, 'amber')], ban_rows: [] };
    const [hero] = summarizeHeroes(facts, {});
    expect(hero).toMatchObject({ bans: 0 });
    expect(hero?.ban_rate).toMatchObject({ value: null, denominator: 0, unavailable_reason: 'no_draft' });
  });
  it('under a side filter drops a ban in an eligible_no_sides game from both counts', () => {
    const facts = {
      dimensions,
      scope_matches: [match(1, 1), match(2, 1, 'eligible_no_sides')],
      rows: [pick(1, 25, 'sapphire')],
      ban_rows: [ban(1, 67, 'sapphire'), ban(1, 68, 'amber'), ban(2, 25, 'sapphire', 'eligible_no_sides')],
    };
    const [hero25, hero67] = summarizeHeroes(facts, { side: 'sapphire' });
    expect(hero25).toMatchObject({ hero_id: 25, bans: 0 });
    expect(hero25?.ban_rate).toMatchObject({ numerator: 0, denominator: 1, value: 0 });
    // Only the sapphire ban in the eligible game counts; the amber ban belongs to the other side.
    expect(hero67).toMatchObject({ hero_id: 67, bans: 1 });
    expect(hero67?.ban_rate).toMatchObject({ numerator: 1, denominator: 1, value: 1 });
  });
});

describe('percentile', () => {
  const low = { games: 12, value: 10 };
  const tieA = { games: 12, value: 20 };
  const tieB = { games: 12, value: 20 };
  const high = { games: 12, value: 30 };
  const few = { games: 5, value: 99 };
  const none = { games: 0, value: null };
  const unrecorded = { games: 12, value: null };
  const pool = [low, tieA, tieB, high, few, none, unrecorded];

  it('is 100 × rank / pool with the rank counted from the bottom', () => {
    // Pool (10+ games, with a value): 10, 20, 20, 30.
    expect(percentile(low, pool)).toBe(25);
    expect(percentile(high, pool)).toBe(100);
  });
  it('gives tied values the lower rank', () => {
    // 20 and 20 hold ranks 2 and 3; both get 2, so 50, not 62.5 or 75.
    expect(percentile(tieA, pool)).toBe(50);
    expect(percentile(tieB, pool)).toBe(50);
    expect(percentile({ games: 10, value: 7 }, [{ games: 10, value: 7 }, { games: 10, value: 7 }])).toBe(50);
  });
  it('is unavailable below the threshold or without a value', () => {
    expect(percentile(few, pool)).toBeNull();
    expect(percentile(none, pool)).toBeNull();
    expect(percentile(unrecorded, pool)).toBeNull();
  });
  it('takes the threshold as an argument, inclusive', () => {
    // Threshold 5: 99 joins the pool (10, 20, 20, 30, 99).
    expect(percentile(few, pool, 5)).toBe(100);
    expect(percentile(high, pool, 5)).toBe(80);
    expect(percentile(low, pool, 13)).toBeNull();
    expect(percentile({ games: 10, value: 1 }, [{ games: 10, value: 1 }])).toBe(100);
  });
  it('defaults to ten games', () => {
    const subject = { games: 9, value: 5 };
    expect(percentile(subject, [subject])).toBeNull();
    expect(percentile(subject, [subject], 9)).toBe(100);
  });
  it('rejects a subject missing from its population', () => {
    expect(() => percentile({ games: 12, value: 15 }, pool)).toThrow(RangeError);
  });
});

describe('percentileRanks', () => {
  const entries = [
    { key: 'a', games: 12, value: 10 },
    { key: 'b', games: 12, value: 20 },
    { key: 'c', games: 12, value: 20 },
    { key: 'd', games: 12, value: 30 },
    { key: 'few', games: 5, value: 99 },
    { key: 'none', games: 0, value: null },
    { key: 'unrecorded', games: 12, value: null },
  ];

  it('ranks among entries with at least 10 games by default, ties sharing the lower percentile', () => {
    const ranks = percentileRanks(entries);
    // Pool: 10, 20, 20, 30. Percentile = 100 × (1 + below) / 4; rank counts from the top.
    expect(ranks.get('a')).toEqual({ value: 25, rank: 4, pool: 4 });
    expect(ranks.get('b')).toEqual({ value: 50, rank: 2, pool: 4 });
    expect(ranks.get('c')).toEqual({ value: 50, rank: 2, pool: 4 });
    expect(ranks.get('d')).toEqual({ value: 100, rank: 1, pool: 4 });
  });
  it('says why an entry is outside the pool', () => {
    const ranks = percentileRanks(entries);
    expect(ranks.get('few')).toEqual({ value: null, rank: null, pool: 4, unavailable_reason: 'not_applicable' });
    expect(ranks.get('none')).toEqual({ value: null, rank: null, pool: 4, unavailable_reason: 'no_games' });
    expect(ranks.get('unrecorded')).toEqual({ value: null, rank: null, pool: 4, unavailable_reason: 'not_recorded' });
  });
  it('lets the threshold be adjusted', () => {
    const ranks = percentileRanks(entries, 5);
    expect(ranks.get('few')).toEqual({ value: 100, rank: 1, pool: 5 });
    expect(ranks.get('d')).toEqual({ value: 80, rank: 2, pool: 5 });
  });
  it('gives the top to a pool of one', () => {
    expect(percentileRanks([{ key: 'solo', games: 10, value: 3 }]).get('solo')).toEqual({ value: 100, rank: 1, pool: 1 });
  });
});

describe('groupRows', () => {
  it('groups by key in first-seen order', () => {
    const groups = groupRows([{ k: 'b', v: 1 }, { k: 'a', v: 2 }, { k: 'b', v: 3 }], (row) => row.k);
    expect([...groups.keys()]).toEqual(['b', 'a']);
    expect(groups.get('b')).toEqual([{ k: 'b', v: 1 }, { k: 'b', v: 3 }]);
  });
});
