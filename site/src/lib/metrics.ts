/**
 * The one implementation of every displayed formula (plan §7 and §11).
 *
 * The pipeline exports additive facts only: counts and sums per player, team and hero per match.
 * This module turns rows that `scope.ts` selected into ratios of sums, Wilson intervals,
 * percentiles and low-sample flags. Astro pages call it at build time and islands call it in the
 * browser, so a filtered view can never disagree with the default one.
 *
 * A metric whose denominator is zero is returned as unavailable with a reason (the contracts'
 * "unavailable is not zero" convention), never as 0 or NaN.
 */
import type {
  FactsHeroMatch,
  FactsPlayerMatch,
  FactsTeamMatch,
  HeroId,
  Rate,
  Side,
  Stat,
  UnavailableReason,
} from './contracts.gen';
import { filterFacts, resolveScope, type ScopeFilter } from './scope';

export type PlayerMatchRow = FactsPlayerMatch['rows'][number];
export type TeamMatchRow = FactsTeamMatch['rows'][number];
export type HeroMatchRow = FactsHeroMatch['rows'][number];
/** A match counted in scope: one unit of the pick-rate denominator. */
export type ScopeMatch = FactsHeroMatch['scope_matches'][number];
/** One ban in a counted match; ban rate = bans / drafted matches in scope. */
export type HeroBanRow = FactsHeroMatch['ban_rows'][number];

/** Default sample size below which a rate is flagged "low sample" (plan §11). */
export const LOW_SAMPLE_GAMES = 10;

/** Default games a player needs to enter the percentile pool (plan §11; adjustable on leaderboards). */
export const PERCENTILE_MIN_GAMES = 10;

/** Two-sided 95% quantile of the standard normal distribution. */
export const WILSON_Z_95 = 1.959963984540054;

/**
 * Wilson score interval for a binomial proportion, as `[low, high]`. Returns null when n = 0.
 *
 * Wilson is used instead of the normal approximation because samples here are small and many
 * rates sit at 0 or 1, where the normal interval collapses to zero width.
 */
export function wilson(successes: number, n: number, z = WILSON_Z_95): [number, number] | null {
  if (n <= 0) return null;
  const p = successes / n;
  const z2 = z * z;
  const denom = 1 + z2 / n;
  const centre = p + z2 / (2 * n);
  const margin = z * Math.sqrt((p * (1 - p)) / n + z2 / (4 * n * n));
  // At 0/n the lower bound is exactly 0 and at n/n the upper bound is exactly 1; the formula
  // only reaches them up to rounding, so they are set rather than computed.
  const low = successes === 0 ? 0 : Math.max(0, (centre - margin) / denom);
  const high = successes === n ? 1 : Math.min(1, (centre + margin) / denom);
  return [low, high];
}

export interface RateOptions {
  /** Denominator below which the rate is flagged; null for metrics without a threshold. */
  lowSampleThreshold?: number | null;
  /** Why the rate is unavailable when the denominator is 0. */
  emptyReason?: UnavailableReason;
  /**
   * Set to false when the denominator does not count independent trials, so a binomial
   * interval would claim more certainty than the data has.
   */
  interval?: boolean;
}

/** A proportion with its counts, 95% Wilson interval and low-sample flag. */
export function rate(numerator: number, denominator: number, options: RateOptions = {}): Rate {
  const { lowSampleThreshold = LOW_SAMPLE_GAMES, emptyReason = 'no_games', interval = true } = options;
  if (numerator < 0 || numerator > denominator) {
    throw new RangeError(`rate needs 0 <= numerator <= denominator, got ${numerator}/${denominator}`);
  }
  const low_sample = lowSampleThreshold !== null && denominator < lowSampleThreshold;
  if (denominator === 0) {
    const unavailable_reason = emptyReason;
    return { value: null, numerator, denominator, interval: null, low_sample, unavailable_reason };
  }
  const bounds = interval ? wilson(numerator, denominator) : null;
  return {
    value: numerator / denominator,
    numerator,
    denominator,
    interval: bounds === null ? null : { low: bounds[0], high: bounds[1], level: 0.95 },
    low_sample,
  };
}

/** True when a sample is too small to show a rate without a warning. */
export function isLowSample(games: number, threshold = LOW_SAMPLE_GAMES): boolean {
  return games < threshold;
}

function sumOf<Row>(rows: readonly Row[], pick: (row: Row) => number): number {
  let total = 0;
  for (const row of rows) total += pick(row);
  return total;
}

function unavailable(reason: UnavailableReason, n = 0): Stat {
  return { value: null, n, unavailable_reason: reason };
}

/** Columns the KDA needs; shared by player, hero and team rows. */
interface CombatRow {
  kills: number;
  deaths: number;
  assists: number;
}

/**
 * KDA = (Σ kills + Σ assists) / max(1, Σ deaths). Sums are taken before dividing, so one
 * deathless game does not dominate, and the floor of 1 keeps a deathless record finite.
 */
export function kda(rows: readonly CombatRow[]): Stat {
  if (rows.length === 0) return unavailable('no_games');
  const takedowns = sumOf(rows, (row) => row.kills + row.assists);
  return { value: takedowns / Math.max(1, sumOf(rows, (row) => row.deaths)), n: rows.length };
}

/** Columns a per-minute rate needs besides the stat itself. */
interface TimedRow {
  duration_s: number;
  /** 1 = the player left the match early. Team rows have no such flag. */
  abandoned?: number;
}

/**
 * Per-minute rate = Σ stat / (Σ duration_s / 60): a ratio of sums, so long games weigh more
 * than short ones, as they should for a rate.
 *
 * A row leaves both the numerator and the denominator when the player abandoned (their totals
 * stop early while the match clock runs on) or when the stat was not recorded. `n` is the
 * number of rows actually used.
 */
export function perMinute<Row extends TimedRow>(
  rows: readonly Row[],
  stat: (row: Row) => number | null,
): Stat {
  if (rows.length === 0) return unavailable('no_games');
  const played = rows.filter((row) => row.abandoned !== 1);
  if (played.length === 0) return unavailable('not_applicable');
  let total = 0;
  let seconds = 0;
  let used = 0;
  for (const row of played) {
    const value = stat(row);
    if (value === null) continue;
    total += value;
    seconds += row.duration_s;
    used += 1;
  }
  if (used === 0) return unavailable('not_recorded');
  return { value: total / (seconds / 60), n: used };
}

/**
 * Mean of a stat over the rows that recorded it. `emptyReason` says why the stat is missing
 * when there are games but none recorded it.
 */
export function perGame<Row>(
  rows: readonly Row[],
  stat: (row: Row) => number | null,
  emptyReason: UnavailableReason = 'not_recorded',
): Stat {
  if (rows.length === 0) return unavailable('no_games');
  let total = 0;
  let used = 0;
  for (const row of rows) {
    const value = stat(row);
    if (value === null) continue;
    total += value;
    used += 1;
  }
  if (used === 0) return unavailable(emptyReason);
  return { value: total / used, n: used };
}

/** Groups rows by a key, keeping first-seen key order. */
export function groupRows<Row, Key>(rows: readonly Row[], key: (row: Row) => Key): Map<Key, Row[]> {
  const groups = new Map<Key, Row[]>();
  for (const row of rows) {
    const k = key(row);
    const group = groups.get(k);
    if (group) group.push(row);
    else groups.set(k, [row]);
  }
  return groups;
}

export interface SummaryOptions {
  /** Games below which rates are flagged "low sample". */
  lowSampleThreshold?: number;
}

/** Everything shown for one player (or any set of player rows) in a scope. */
export interface PlayerSummary {
  games: number;
  wins: number;
  losses: number;
  win_rate: Rate;
  kda: Stat;
  kills_per_game: Stat;
  deaths_per_game: Stat;
  assists_per_game: Stat;
  souls_per_min: Stat;
  damage_per_min: Stat;
  healing_per_min: Stat;
  last_hits_per_min: Stat;
  denies_per_min: Stat;
  /** True when `games` is under the threshold. */
  low_sample: boolean;
}

/** Player metrics from player-match rows already filtered to a scope (and usually one player). */
export function summarizePlayerRows(
  rows: readonly PlayerMatchRow[],
  options: SummaryOptions = {},
): PlayerSummary {
  const { lowSampleThreshold = LOW_SAMPLE_GAMES } = options;
  const games = sumOf(rows, (row) => row.games);
  const wins = sumOf(rows, (row) => row.wins);
  return {
    games,
    wins,
    losses: games - wins,
    win_rate: rate(wins, games, { lowSampleThreshold }),
    kda: kda(rows),
    kills_per_game: perGame(rows, (row) => row.kills),
    deaths_per_game: perGame(rows, (row) => row.deaths),
    assists_per_game: perGame(rows, (row) => row.assists),
    souls_per_min: perMinute(rows, (row) => row.net_worth),
    damage_per_min: perMinute(rows, (row) => row.damage),
    healing_per_min: perMinute(rows, (row) => row.healing),
    last_hits_per_min: perMinute(rows, (row) => row.last_hits),
    denies_per_min: perMinute(rows, (row) => row.denies),
    low_sample: isLowSample(games, lowSampleThreshold),
  };
}

/**
 * Win rate of each side. Over all team rows of a scope this is the amber/sapphire balance;
 * over one team's rows it is that team's side split.
 */
export function sideWinRates(
  rows: readonly TeamMatchRow[],
  options: SummaryOptions = {},
): Record<Side, Rate> {
  const { lowSampleThreshold = LOW_SAMPLE_GAMES } = options;
  const forSide = (side: Side): Rate => {
    const played = rows.filter((row) => row.side === side);
    return rate(sumOf(played, (row) => row.wins), sumOf(played, (row) => row.games), { lowSampleThreshold });
  };
  return { amber: forSide('amber'), sapphire: forSide('sapphire') };
}

/** Everything shown for one team (or any set of team rows) in a scope. */
export interface TeamSummary {
  games: number;
  wins: number;
  losses: number;
  win_rate: Rate;
  kda: Stat;
  souls_per_min: Stat;
  damage_per_min: Stat;
  healing_per_min: Stat;
  objective_damage_per_game: Stat;
  first_guardian_rate: Rate;
  mid_boss_control: Rate;
  soul_lead_720: Stat;
  comeback_rate: Rate;
  side_split: Record<Side, Rate>;
  /** True when `games` is under the threshold. */
  low_sample: boolean;
}

/**
 * Team metrics from team-match rows already filtered to a scope (and usually one team).
 *
 * Each rate divides by the games that could decide it, not by all games:
 * - first guardian: games where one side took the first guardian (none fell, or both sides
 *   took one in the same second, are in neither term);
 * - mid boss control: all mid boss claims in the team's games, so games without a mid boss
 *   drop out. Claims in one game are not independent trials (the side that is ahead tends to
 *   take the next one too), so no binomial interval is given;
 * - comeback rate: wins whose snapshots can tell whether the team was ever 10% behind.
 */
export function summarizeTeamRows(
  rows: readonly TeamMatchRow[],
  options: SummaryOptions = {},
): TeamSummary {
  const { lowSampleThreshold = LOW_SAMPLE_GAMES } = options;
  const games = sumOf(rows, (row) => row.games);
  const wins = sumOf(rows, (row) => row.wins);
  const whenPlayed = (reason: UnavailableReason): UnavailableReason => (games === 0 ? 'no_games' : reason);
  return {
    games,
    wins,
    losses: games - wins,
    win_rate: rate(wins, games, { lowSampleThreshold }),
    kda: kda(rows),
    souls_per_min: perMinute(rows, (row) => row.net_worth),
    damage_per_min: perMinute(rows, (row) => row.damage),
    healing_per_min: perMinute(rows, (row) => row.healing),
    objective_damage_per_game: perGame(rows, (row) => row.objective_damage),
    first_guardian_rate: rate(
      sumOf(rows, (row) => row.first_guardian),
      sumOf(rows, (row) => row.first_guardian_decided),
      { lowSampleThreshold, emptyReason: whenPlayed('not_destroyed') },
    ),
    mid_boss_control: rate(
      sumOf(rows, (row) => row.mid_boss_claims),
      sumOf(rows, (row) => row.match_mid_boss_claims),
      { lowSampleThreshold, emptyReason: whenPlayed('not_applicable'), interval: false },
    ),
    soul_lead_720: perGame(rows, (row) => row.soul_lead_720, 'no_snapshot'),
    comeback_rate: rate(
      sumOf(rows, (row) => row.comeback_wins),
      sumOf(rows, (row) => row.comeback_decided_wins),
      { lowSampleThreshold, emptyReason: whenPlayed(wins === 0 ? 'not_applicable' : 'no_snapshot') },
    ),
    side_split: sideWinRates(rows, options),
    low_sample: isLowSample(games, lowSampleThreshold),
  };
}

/** Everything shown for one hero in a scope. */
export interface HeroSummary {
  hero_id: HeroId;
  picks: number;
  wins: number;
  /** Bans in the scope (a ban counts for the side that made it). */
  bans: number;
  pick_rate: Rate;
  /** Bans over drafted matches in scope; unavailable (`no_draft`) when none is drafted. */
  ban_rate: Rate;
  win_rate: Rate;
  kda: Stat;
  souls_per_min: Stat;
  damage_per_min: Stat;
  healing_per_min: Stat;
  /** True when `picks` is under the threshold. */
  low_sample: boolean;
}

/**
 * Pick rate = Σ picks / matches in scope. A hero is unique within a match, so Σ picks is the
 * number of matches the hero appeared in. Both arguments must come from the same scope; under
 * a side filter that means picks on that side over `eligible` matches (`summarizeHeroes` does
 * this). The glossary sets no low-sample threshold for pick rate.
 */
export function pickRate(heroRows: readonly HeroMatchRow[], scopeMatches: readonly ScopeMatch[]): Rate {
  return rate(sumOf(heroRows, (row) => row.picks), scopeMatches.length, { lowSampleThreshold: null });
}

/**
 * Ban rate = Σ bans / drafted matches in scope. The denominator is one number per scope, the
 * same for every hero; a scope with no drafted match is unavailable (`no_draft`), never 0. No
 * low-sample flag. `banRows` and `scopeMatches` must come from the same scope (`summarizeHeroes`).
 */
export function banRate(banRows: readonly HeroBanRow[], scopeMatches: readonly ScopeMatch[]): Rate {
  const drafted = scopeMatches.filter((match) => match.drafted === 1).length;
  return rate(sumOf(banRows, (row) => row.bans), drafted, { lowSampleThreshold: null, emptyReason: 'no_draft' });
}

/**
 * Drafted matches in a scope: the number in the heroes note and the ban-rate denominator. A side
 * filter leaves `eligible_no_sides` games out, as for every hero metric.
 */
export function draftedMatchCount(facts: Pick<FactsHeroMatch, 'dimensions' | 'scope_matches'>, filter: ScopeFilter): number {
  const scope = resolveScope(filter, facts.dimensions);
  return filterFacts(facts.scope_matches, scope, 'player_hero').filter((match) => match.drafted === 1).length;
}

/** Hero metrics for one hero's rows, bans and the matches of the same scope. */
export function summarizeHeroRows(
  heroId: HeroId,
  rows: readonly HeroMatchRow[],
  scopeMatches: readonly ScopeMatch[],
  options: SummaryOptions = {},
  banRows: readonly HeroBanRow[] = [],
): HeroSummary {
  const { lowSampleThreshold = LOW_SAMPLE_GAMES } = options;
  const picks = sumOf(rows, (row) => row.picks);
  const wins = sumOf(rows, (row) => row.wins);
  return {
    hero_id: heroId,
    picks,
    wins,
    bans: sumOf(banRows, (row) => row.bans),
    pick_rate: pickRate(rows, scopeMatches),
    ban_rate: banRate(banRows, scopeMatches),
    win_rate: rate(wins, picks, { lowSampleThreshold }),
    kda: kda(rows),
    souls_per_min: perMinute(rows, (row) => row.net_worth),
    damage_per_min: perMinute(rows, (row) => row.damage),
    healing_per_min: perMinute(rows, (row) => row.healing),
    low_sample: isLowSample(picks, lowSampleThreshold),
  };
}

/**
 * One summary per hero picked or banned in a scope, by hero id (a hero banned but never picked
 * has picks 0 and an unavailable win rate). Takes the whole facts file because the
 * pick-rate side rule (PLAN-13) spans its two lists: the same scope must filter the hero rows
 * (numerator) and `scope_matches` (denominator), and a side filter removes
 * `eligible_no_sides` games from both.
 */
export function summarizeHeroes(
  facts: Pick<FactsHeroMatch, 'dimensions' | 'rows' | 'scope_matches' | 'ban_rows'>,
  filter: ScopeFilter,
  options: SummaryOptions = {},
): HeroSummary[] {
  const scope = resolveScope(filter, facts.dimensions);
  const scopeMatches = filterFacts(facts.scope_matches, scope, 'player_hero');
  const byHero = groupRows(filterFacts(facts.rows, scope, 'player_hero'), (row) => row.hero_id);
  const bansByHero = groupRows(filterFacts(facts.ban_rows, scope, 'player_hero'), (row) => row.hero_id);
  const heroIds = [...new Set([...byHero.keys(), ...bansByHero.keys()])].sort((a, b) => a - b);
  return heroIds.map((heroId) =>
    summarizeHeroRows(heroId, byHero.get(heroId) ?? [], scopeMatches, options, bansByHero.get(heroId) ?? []),
  );
}

/** One member of a percentile population: its games in scope and its metric value. */
export interface PercentileSubject {
  games: number;
  /** null when the metric is unavailable for this entity. */
  value: number | null;
}

/** One candidate for a percentile ranking: an entity, its games in scope and its metric value. */
export interface PercentileEntry<Key> extends PercentileSubject {
  key: Key;
}

/**
 * Percentile of `subject` among `population` (plan §11): 100 × rank / pool, where the pool is
 * every member with at least `minGames` games in scope and an available value, and the rank
 * counts from the bottom (1 = lowest value). Tied values share the lower rank, so a tie never
 * lifts anyone: rank = 1 + members strictly below. Only an untied maximum scores 100 (tied
 * leaders share the lower rank); a pool of one scores 100. Higher values rank higher; pass negated values for a lower-is-better metric.
 *
 * `population` must include the subject (every player in scope, the subject among them).
 * Returns null (unavailable) when the subject is below the threshold or has no value.
 */
export function percentile(
  subject: PercentileSubject,
  population: readonly PercentileSubject[],
  minGames = PERCENTILE_MIN_GAMES,
): number | null {
  const value = subject.value;
  if (subject.games < minGames || value === null) return null;
  let pool = 0;
  let below = 0;
  let tied = 0;
  for (const other of population) {
    if (other.games < minGames || other.value === null) continue;
    pool += 1;
    if (other.value < value) below += 1;
    else if (other.value === value) tied += 1;
  }
  if (tied === 0) throw new RangeError('percentile: the population must include the subject');
  return (100 * (below + 1)) / pool;
}

/** An entity's standing among the qualified pool, or why it has none. */
export type Percentile =
  | {
      /** Percentile, 0-100 (see `percentile`): 100 × (1 + values below) / pool. */
      value: number;
      /** 1 = highest value; tied values share the better rank number. */
      rank: number;
      /** Entities in the pool (games >= threshold and a value). */
      pool: number;
      unavailable_reason?: never;
    }
  | { value: null; rank: null; pool: number; unavailable_reason: UnavailableReason };

/**
 * `percentile` for every entry at once, with the rank from the top for display ("3rd of 12").
 *
 * Entries outside the pool are unavailable: `no_games` with zero games, `not_applicable`
 * below the threshold (the contracts have no dedicated reason), `not_recorded` without a value.
 */
export function percentileRanks<Key>(
  entries: readonly PercentileEntry<Key>[],
  minGames = PERCENTILE_MIN_GAMES,
): Map<Key, Percentile> {
  const pool: number[] = [];
  for (const entry of entries) {
    if (entry.games >= minGames && entry.value !== null) pool.push(entry.value);
  }
  const ranks = new Map<Key, Percentile>();
  for (const entry of entries) {
    const value = entry.value;
    const pct = percentile(entry, entries, minGames);
    if (pct === null || value === null) {
      const reason: UnavailableReason =
        entry.games === 0 ? 'no_games' : entry.games < minGames ? 'not_applicable' : 'not_recorded';
      ranks.set(entry.key, { value: null, rank: null, pool: pool.length, unavailable_reason: reason });
      continue;
    }
    const above = pool.filter((other) => other > value).length;
    ranks.set(entry.key, { value: pct, rank: above + 1, pool: pool.length });
  }
  return ranks;
}
