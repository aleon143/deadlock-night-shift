/**
 * Player comparison model (F15, plan §12 "Compare"): two players side by side over one scope.
 *
 * Everything is computed from `facts/player_match.json` rows that `scope.ts` selected, summed by
 * `metrics.ts`: the record and rates of each player, their hero pools, and their percentile in
 * every metric among all players of the same scope. Nothing here computes a statistic itself;
 * it picks fields, formats them and turns unavailable values into their contract reason.
 */
import type { AccountId, FactsPlayerMatch, PlayerRef, Rate, Stat, TeamRef } from './contracts.gen';
import { formatDecimal, formatInt, formatPercent } from './format';
import {
  LOW_SAMPLE_GAMES,
  PERCENTILE_MIN_GAMES,
  groupRows,
  percentileRanks,
  summarizePlayerRows,
  type Percentile,
  type PlayerMatchRow,
  type PlayerSummary,
} from './metrics';
import { filterFacts, resolveScope, type ScopeFilter } from './scope';
import { heroHref, playerHref, reasonText, teamHref } from './entity-tables';
import { assetHref } from './nav';
import { disambiguateNames } from './search-index';
import type { FilterDef } from './filters';
import type { ParamSchema } from './url-state';
import type { Column, RichCell, TableRow } from './table-types';

/** URL params of the two players; the scope params are the players explorer's. */
export const COMPARE_PLAYER_SCHEMA = {
  a: { type: 'int', default: 0, min: 1 },
  b: { type: 'int', default: 0, min: 1 },
} as const satisfies ParamSchema;

export type CompareSlot = keyof typeof COMPARE_PLAYER_SCHEMA;

/** Name and current team of every player with a counted game (from pages/players.json). */
export type CompareDirectory = Record<string, { player: PlayerRef; current_team: TeamRef | null }>;

/** A metric of the comparison: where it lives in a `PlayerSummary` and how to show it. */
export interface CompareMetric {
  key: keyof Pick<
    PlayerSummary,
    | 'win_rate'
    | 'kda'
    | 'kills_per_game'
    | 'deaths_per_game'
    | 'assists_per_game'
    | 'souls_per_min'
    | 'damage_per_min'
    | 'healing_per_min'
    | 'last_hits_per_min'
    | 'denies_per_min'
  >;
  label: string;
  /** Decimals of a stat; rates are shown as percentages. */
  digits: number;
  /** Fewer is better (deaths): the percentile ranks the negated value. */
  lowerIsBetter?: boolean;
}

export const COMPARE_METRICS: readonly CompareMetric[] = [
  { key: 'win_rate', label: 'Win rate', digits: 1 },
  { key: 'kda', label: 'KDA', digits: 2 },
  { key: 'kills_per_game', label: 'Kills per game', digits: 1 },
  { key: 'deaths_per_game', label: 'Deaths per game', digits: 1, lowerIsBetter: true },
  { key: 'assists_per_game', label: 'Assists per game', digits: 1 },
  { key: 'souls_per_min', label: 'Souls per minute', digits: 0 },
  { key: 'damage_per_min', label: 'Damage per minute', digits: 0 },
  { key: 'healing_per_min', label: 'Healing per minute', digits: 0 },
  { key: 'last_hits_per_min', label: 'Last hits per minute', digits: 1 },
  { key: 'denies_per_min', label: 'Denies per minute', digits: 1 },
];

function isRate(value: Rate | Stat): value is Rate {
  return 'denominator' in value;
}

/** The number a metric ranks by (null when unavailable) and its sample size. */
function metricValue(summary: PlayerSummary, metric: CompareMetric): { value: number | null; n: number } {
  const v = summary[metric.key];
  return isRate(v) ? { value: v.value, n: v.denominator } : { value: v.value, n: v.n };
}

const plural = (n: number, word: string) => `${formatInt(n)} ${word}${n === 1 ? '' : 's'}`;

/** Text flag appended to a value whose own sample is under the low-sample threshold. */
export const LOW_SAMPLE_TEXT = 'low sample';

/** True when a sample of `n` (> 0) is under `threshold`; 0 means "no games", not a low sample. */
const isLowSample = (n: number, threshold: number | undefined) => threshold !== undefined && n > 0 && n < threshold;

/**
 * A metric cell: the value with its sample size (and interval for a rate), or its reason.
 * With `lowSampleThreshold`, a value whose own denominator (rate) or `n` (stat) is under it
 * says "low sample" in its text, whatever the percentile pool (Codex phase 5 r1).
 */
export function metricCell(summary: PlayerSummary, metric: CompareMetric, lowSampleThreshold?: number): RichCell {
  const v = summary[metric.key];
  if (v.value === null) return { text: reasonText(v.unavailable_reason), sort: null };
  const n = isRate(v) ? v.denominator : v.n;
  const low = isLowSample(n, lowSampleThreshold) ? ` · ${LOW_SAMPLE_TEXT}` : '';
  if (isRate(v)) {
    const ci = v.interval ? `CI ${formatPercent(v.interval.low, 0).replace('%', '')}–${formatPercent(v.interval.high, 0)} · ` : '';
    return { text: formatPercent(v.value, metric.digits), sort: v.value, sub: `${ci}${plural(v.denominator, 'game')}${low}` };
  }
  return { text: formatDecimal(v.value, metric.digits), sort: v.value, sub: `${plural(v.n, 'game')}${low}` };
}

/** "1st", "2nd", "3rd", "11th", "22nd" … */
export function ordinal(n: number): string {
  const tens = n % 100;
  if (tens >= 11 && tens <= 13) return `${n}th`;
  const suffix = ({ 1: 'st', 2: 'nd', 3: 'rd' } as Record<number, string>)[n % 10] ?? 'th';
  return `${n}${suffix}`;
}

/** What a percentile bar shows: the bar fill (0-100) and the text that carries the number. */
export interface PercentileView {
  /** Bar fill 0-100; null draws no bar. */
  fill: number | null;
  /** "75th percentile" or the reason it is unavailable. */
  text: string;
  /** "rank 2 of 8" or the threshold explanation. */
  detail: string;
}

/**
 * The bar of one percentile. `n` is the sample behind the player's ranked value: under
 * `lowSampleThreshold` the detail says "low sample", independently of the pool threshold.
 */
export function percentileView(p: Percentile, minGames: number, n?: number, lowSampleThreshold = LOW_SAMPLE_GAMES): PercentileView {
  if (p.value === null) {
    const text = p.unavailable_reason === 'not_applicable' ? `Under ${minGames} games` : reasonText(p.unavailable_reason);
    return { fill: null, text, detail: `not ranked · pool of ${plural(p.pool, 'player')}` };
  }
  const low = n !== undefined && isLowSample(n, lowSampleThreshold) ? ` · ${LOW_SAMPLE_TEXT} (${plural(n, 'game')})` : '';
  return {
    fill: p.value,
    text: `${percentileOrdinal(p.value)} percentile`,
    detail: `rank ${p.rank} of ${p.pool}${low}`,
  };
}

/**
 * "99th", "99.5th", "100th": 100 is shown only for an exact 100 (an untied best value), so a
 * tied leader or a runner-up never rounds up to it (Codex phase 5 r2, P5-1).
 */
export function percentileOrdinal(value: number): string {
  if (value >= 100) return ordinal(100);
  const whole = Math.round(value);
  if (whole < 100) return ordinal(whole);
  const precise = Math.floor(value * 10) / 10;
  return `${precise.toFixed(1)}th`;
}

/**
 * How the percentiles are ranked, for the text above the bars. The qualifying pool differs per
 * metric (each bar gives it), so no player count is quoted here; ties share the lower rank, so
 * only an untied best value is sure to score 100 (Codex phase 5 r1).
 */
export function percentileExplanation(minGames: number): string {
  return (
    `Rank among the players of this scope with ${minGames}+ games and a value for the metric, counted from the bottom; ` +
    'each bar gives its rank and pool. Tied players share the lower rank, so only an untied best value scores 100. ' +
    'Change the pool with “Percentile pool”.'
  );
}

/** One player of the comparison. */
export type CompareSide =
  | { slot: CompareSlot; status: 'empty' }
  | { slot: CompareSlot; status: 'unknown'; accountId: AccountId }
  | {
      slot: CompareSlot;
      status: 'ready';
      accountId: AccountId;
      player: PlayerRef;
      currentTeam: TeamRef | null;
      summary: PlayerSummary;
      percentiles: Record<CompareMetric['key'], PercentileView>;
      heroes: TableRow[];
    };

export interface CompareView {
  a: CompareSide;
  b: CompareSide;
  /** Players with a game in the scope: the population percentiles are taken from. */
  scopePlayers: number;
  minGames: number;
}

export const HERO_POOL_COMPARE_COLUMNS: Column[] = [
  { key: 'hero', label: 'Hero', kind: 'entity', sortable: true },
  { key: 'games', label: 'Games', kind: 'int', sortable: true },
  { key: 'win_rate', label: 'Win rate', title: 'Win rate (with 95% Wilson interval)', kind: 'pct', sortable: true },
  { key: 'kda', label: 'KDA', title: 'Kills plus assists per death', kind: 'dec2', sortable: true },
  { key: 'spm', label: 'Souls/min', title: 'Souls per minute', kind: 'int', sortable: true },
];

/**
 * Hero pool rows of one player. `heroPortraits` maps `String(hero_id)` to the exported
 * site-relative portrait path; the cell carries it resolved under the site base, or null
 * (unknown hero or no art), for which the table shows the initials fallback.
 */
export function heroRows(
  rows: readonly PlayerMatchRow[],
  heroNames: Record<string, string>,
  lowSampleThreshold: number,
  heroPortraits: Record<string, string | null> = {},
): TableRow[] {
  const byHero = groupRows(rows, (row) => row.hero_id);
  return [...byHero].map(([heroId, heroRowsOf]) => {
    const s = summarizePlayerRows(heroRowsOf, { lowSampleThreshold });
    const name = heroNames[String(heroId)] ?? `Hero ${heroId}`;
    return {
      id: String(heroId),
      lowSample: s.low_sample,
      cells: {
        hero: { text: name, href: heroHref(heroId), portrait: assetHref(heroPortraits[String(heroId)]) },
        games: s.games,
        win_rate: metricCell(s, { key: 'win_rate', label: 'Win rate', digits: 0 }),
        kda: metricCell(s, { key: 'kda', label: 'KDA', digits: 2 }),
        spm: metricCell(s, { key: 'souls_per_min', label: 'Souls per minute', digits: 0 }, lowSampleThreshold),
      },
    };
  });
}

/**
 * The comparison of players `a` and `b` (0 = not chosen) in a scope. Percentiles rank each
 * player among every player with a game in the same scope and at least `minGames` games.
 * An id with no row in the facts file and no directory entry is `unknown`; a known player
 * without games in the scope is `ready` with every value unavailable (`no_games`).
 */
export function comparePlayers(
  facts: Pick<FactsPlayerMatch, 'dimensions' | 'rows'>,
  filter: ScopeFilter,
  ids: { a: number; b: number },
  directory: CompareDirectory,
  heroNames: Record<string, string>,
  minGames = PERCENTILE_MIN_GAMES,
  lowSampleThreshold = LOW_SAMPLE_GAMES,
  heroPortraits: Record<string, string | null> = {},
): CompareView {
  const known = new Set(facts.rows.map((row) => row.account_id));
  const scope = resolveScope(filter, facts.dimensions);
  const byPlayer = groupRows(filterFacts(facts.rows, scope, 'player_hero'), (row) => row.account_id);
  const summaries = new Map<AccountId, PlayerSummary>();
  for (const [accountId, rows] of byPlayer) summaries.set(accountId, summarizePlayerRows(rows, { lowSampleThreshold }));

  const ranks = new Map<CompareMetric['key'], Map<AccountId, Percentile>>();
  for (const metric of COMPARE_METRICS) {
    const entries = [...summaries].map(([key, summary]) => {
      const { value } = metricValue(summary, metric);
      return { key, games: summary.games, value: value === null ? null : metric.lowerIsBetter ? -value : value };
    });
    ranks.set(metric.key, percentileRanks(entries, minGames));
  }

  const side = (slot: CompareSlot): CompareSide => {
    const accountId = ids[slot];
    if (!accountId) return { slot, status: 'empty' };
    const entry = directory[String(accountId)];
    if (!entry && !known.has(accountId)) return { slot, status: 'unknown', accountId };
    const rows = byPlayer.get(accountId) ?? [];
    const summary = summaries.get(accountId) ?? summarizePlayerRows([], { lowSampleThreshold });
    const percentiles = {} as Record<CompareMetric['key'], PercentileView>;
    for (const metric of COMPARE_METRICS) {
      // A player without games in the scope is not in the ranking: same pool, reason no_games.
      const ranking = ranks.get(metric.key);
      const pool = ranking?.values().next().value?.pool ?? 0;
      const p: Percentile = ranking?.get(accountId) ?? { value: null, rank: null, pool, unavailable_reason: 'no_games' };
      percentiles[metric.key] = percentileView(p, minGames, metricValue(summary, metric).n, lowSampleThreshold);
    }
    return {
      slot,
      status: 'ready',
      accountId,
      player: entry?.player ?? { account_id: accountId, name: String(accountId), name_source: 'account_id' },
      currentTeam: entry?.current_team ?? null,
      summary,
      percentiles,
      heroes: heroRows(rows, heroNames, lowSampleThreshold, heroPortraits),
    };
  };

  return { a: side('a'), b: side('b'), scopePlayers: byPlayer.size, minGames };
}

/**
 * Display labels of the two players: their names, with the account id appended to both when
 * two different accounts share a handle (Codex phase 5 r1). Used for every label of the page.
 */
export function compareLabels(view: Pick<CompareView, 'a' | 'b'>): Record<CompareSlot, string> {
  const named = (side: CompareSide) =>
    side.status === 'ready' ? [{ id: String(side.accountId), name: side.player.name }] : [];
  const sides = [...named(view.a), ...named(view.b)];
  const distinct = sides.length === 2 && sides[0]?.id === sides[1]?.id ? sides.slice(0, 1) : sides;
  const labels = disambiguateNames(distinct);
  const label = (side: CompareSide) =>
    side.status === 'ready' ? (labels.get(String(side.accountId)) ?? side.player.name) : side.status === 'unknown' ? String(side.accountId) : '';
  return { a: label(view.a), b: label(view.b) };
}

/** Columns of the side-by-side table: the metric, then one column per player. */
export function compareColumns(nameA: string, nameB: string, hrefs?: Partial<Record<CompareSlot, string>>): Column[] {
  return [
    { key: 'metric', label: 'Metric', kind: 'text' },
    { key: 'a', label: nameA, kind: 'text', align: 'end', ...(hrefs?.a ? { href: hrefs.a } : {}) },
    { key: 'b', label: nameB, kind: 'text', align: 'end', ...(hrefs?.b ? { href: hrefs.b } : {}) },
  ];
}

/** Rows of the side-by-side table: games, record, then every comparison metric. */
export function compareRows(a: PlayerSummary, b: PlayerSummary, lowSampleThreshold = LOW_SAMPLE_GAMES): TableRow[] {
  const record = (s: PlayerSummary): RichCell => ({ text: `${s.wins}–${s.losses}`, sort: s.wins });
  const games = (s: PlayerSummary): RichCell => ({
    text: formatInt(s.games),
    sort: s.games,
    ...(isLowSample(s.games, lowSampleThreshold) ? { sub: `${LOW_SAMPLE_TEXT} (under ${lowSampleThreshold})` } : {}),
  });
  return [
    { id: 'games', cells: { metric: 'Games', a: games(a), b: games(b) } },
    { id: 'record', cells: { metric: 'Record (W–L)', a: record(a), b: record(b) } },
    ...COMPARE_METRICS.map((metric) => ({
      id: metric.key,
      cells: { metric: metric.label, a: metricCell(a, metric, lowSampleThreshold), b: metricCell(b, metric, lowSampleThreshold) },
    })),
  ];
}

/** Links for a ready side (the entity pages). */
export const comparePlayerHref = playerHref;
export const compareTeamHref = teamHref;

/** The scope filters of the comparison: the players explorer's, with "min" as the pool size. */
export function compareFilterDefs(base: readonly FilterDef[]): FilterDef[] {
  return base.map((f) =>
    f.key === 'min'
      ? { ...f, label: 'Percentile pool', options: f.options.map((o) => ({ ...o, label: `${o.value}+ games` })) }
      : f,
  );
}
