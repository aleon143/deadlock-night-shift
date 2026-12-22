/**
 * Leaderboards and records for any finite scope, recomputed from `facts/player_match.json`.
 *
 * The rules mirror `src/dlns/export/leaderboards.py`, which writes the default scope into
 * `pages/leaderboards.json` (tests/leaderboards.test.ts checks that this module reproduces that
 * payload from the fixture facts):
 * - average boards rank players with at least `minGames` games by the `summarizePlayerRows`
 *   metric (metrics.ts computes every value); totals rank every player by the summed facts
 *   column over the rows that recorded it;
 * - a player without a value is not ranked (counted in `unranked`), never ranked as 0;
 * - `low_sample` is `n < LOW_SAMPLE_GAMES`, where `n` is the games that recorded the value
 *   (missing damage or healing, abandons in per-minute rates); `minGames` is only the average
 *   boards' eligibility threshold;
 * - `mvps` lists players with at least one match MVP; `estimated` is how many are our estimate;
 * - order: value descending, more games, lower account id; standard competition ranks;
 * - records: single player-match values (match duration for `duration`), highest first, ties
 *   by match id then account id; rows without the stat are counted in `unrecorded`;
 *   `biggest_swing` is a match value read from `match_swings` (a match without one is unrecorded).
 *   `biggest_comeback` is read from `match_comebacks`, with the two teams (same rule).
 */
import type { EventRef, HeroRef, PageLeaderboards, ScopeDimensions } from './contracts.gen';
import { groupRows, isLowSample, summarizePlayerRows, type PlayerMatchRow, type PlayerSummary } from './metrics';
import { filterFacts, resolveScope, type ScopeFilter } from './scope';

export type Board = PageLeaderboards['boards'][number];
export type Ranking = NonNullable<Board['average']>;
export type RankEntry = Ranking['entries'][number];
export type BoardRecord = PageLeaderboards['records'][number];
export type RecordEntry = BoardRecord['entries'][number];
export type MetricId = Board['metric_id'];
export type RecordId = BoardRecord['record_id'];
export type Mode = 'average' | 'total';

type Column = 'games' | 'wins' | 'net_worth' | 'damage' | 'healing' | 'mvp';
type RecordColumn = 'kills' | 'deaths' | 'assists' | 'net_worth' | 'damage' | 'healing' | 'last_hits' | 'denies' | 'duration_s';

/** The summary field each average board ranks by, and the facts column each total sums. */
export const BOARD_SOURCES: Record<MetricId, { average: keyof PlayerSummary | null; total: Column | null }> = {
  games: { average: null, total: 'games' },
  win_rate: { average: 'win_rate', total: 'wins' },
  kda: { average: 'kda', total: null },
  souls_per_min: { average: 'souls_per_min', total: 'net_worth' },
  damage_per_min: { average: 'damage_per_min', total: 'damage' },
  healing_per_min: { average: 'healing_per_min', total: 'healing' },
  mvps: { average: null, total: 'mvp' },
};

/** Records with one value per match: no player or hero. */
export const MATCH_RECORDS: ReadonlySet<RecordId> = new Set<RecordId>(['duration', 'biggest_swing', 'biggest_comeback']);

/** Every record but the win-probability ones, which are match values from the payload. */
export const RECORD_COLUMNS: Record<Exclude<RecordId, 'biggest_swing' | 'biggest_comeback'>, RecordColumn> = {
  kills: 'kills',
  deaths: 'deaths',
  assists: 'assists',
  souls: 'net_worth',
  damage: 'damage',
  healing: 'healing',
  last_hits: 'last_hits',
  denies: 'denies',
  duration: 'duration_s',
};

export type Directory = PageLeaderboards['players'];

interface Candidate {
  value: number;
  games: number;
  account: number;
  entry: Omit<RankEntry, 'rank' | 'player' | 'current_team'>;
}

function ranked(candidates: Candidate[], limit: number, directory: Map<number, Directory[number]>): RankEntry[] {
  candidates.sort((a, b) => b.value - a.value || b.games - a.games || a.account - b.account);
  const out: RankEntry[] = [];
  candidates.slice(0, limit).forEach((c, position) => {
    const previous = out[out.length - 1];
    const rank = previous && candidates[position - 1]?.value === c.value ? previous.rank : position + 1;
    const known = directory.get(c.account);
    out.push({
      rank,
      player: known?.player ?? { account_id: c.account, name: String(c.account), name_source: 'account_id' },
      current_team: known?.current_team ?? null,
      ...c.entry,
    });
  });
  return out;
}

export interface BoardQuery {
  filter: ScopeFilter;
  minGames: number;
  limit: number;
}

/** Facts rows of a scope (player and hero metrics: both counted statuses). */
export function scopedRows(rows: readonly PlayerMatchRow[], dimensions: ScopeDimensions, filter: ScopeFilter): PlayerMatchRow[] {
  return filterFacts(rows, resolveScope(filter, dimensions), 'player_hero');
}

/** Every board (labels from the default payload) recomputed over already-scoped rows. */
export function boardsFromRows(
  rows: readonly PlayerMatchRow[],
  template: readonly Board[],
  directory: Directory,
  minGames: number,
  limit: number,
): Board[] {
  const names = new Map(directory.map((d) => [d.player.account_id, d]));
  const byPlayer = groupRows(rows, (row) => row.account_id);
  const summaries = new Map([...byPlayer].map(([account, own]) => [account, summarizePlayerRows(own)]));
  return template.map((board) => {
    const source = BOARD_SOURCES[board.metric_id];
    return {
      ...board,
      average: board.average && source.average ? average(summaries, source.average, board.average.label, minGames, limit, names) : null,
      total: board.total && source.total ? total(byPlayer, source.total, board.total.label, limit, names) : null,
    };
  });
}

function average(
  summaries: Map<number, PlayerSummary>,
  field: keyof PlayerSummary,
  label: string,
  minGames: number,
  limit: number,
  names: Map<number, Directory[number]>,
): Ranking {
  const candidates: Candidate[] = [];
  let unranked = 0;
  for (const [account, summary] of summaries) {
    if (summary.games < minGames) continue;
    const metric = summary[field];
    if (typeof metric !== 'object' || metric.value === null) {
      unranked += 1;
      continue;
    }
    const isRate = 'denominator' in metric;
    const n = isRate ? metric.denominator : metric.n;
    candidates.push({
      value: metric.value,
      games: summary.games,
      account,
      entry: {
        games: summary.games,
        value: metric.value,
        n,
        interval: isRate ? metric.interval : null,
        // The flag follows the games behind this value (n), not all games (Codex phase 4 r1).
        low_sample: isLowSample(n),
        estimated: null,
      },
    });
  }
  return { label, entries: ranked(candidates, limit, names), unranked };
}

function total(
  byPlayer: Map<number, PlayerMatchRow[]>,
  column: Column,
  label: string,
  limit: number,
  names: Map<number, Directory[number]>,
): Ranking {
  const candidates: Candidate[] = [];
  let unranked = 0;
  for (const [account, rows] of byPlayer) {
    let sum = 0;
    let recorded = 0;
    for (const row of rows) {
      const value = row[column];
      if (value === null) continue;
      sum += value;
      recorded += 1;
    }
    if (recorded === 0) {
      unranked += 1;
      continue;
    }
    // A ranking of MVPs lists who has one, not everyone who has none.
    if (column === 'mvp' && sum === 0) continue;
    candidates.push({
      value: sum,
      games: rows.length,
      account,
      entry: { games: rows.length, value: sum, n: recorded, interval: null, low_sample: isLowSample(recorded), estimated: column === 'mvp' ? rows.reduce((n, row) => n + row.mvp_estimated, 0) : null },
    });
  }
  return { label, entries: ranked(candidates, limit, names), unranked };
}

/** Every record (names and units from the default payload) over already-scoped rows. */
export function recordsFromRows(
  rows: readonly PlayerMatchRow[],
  template: readonly BoardRecord[],
  directory: Directory,
  heroes: readonly HeroRef[],
  events: readonly EventRef[],
  limit: number,
  swings: PageLeaderboards['match_swings'] = [],
  comebacks: PageLeaderboards['match_comebacks'] = [],
): BoardRecord[] {
  const names = new Map(directory.map((d) => [d.player.account_id, d.player]));
  const heroById = new Map(heroes.map((h) => [h.hero_id, h]));
  const eventById = new Map(events.map((e) => [e.event_id, e]));
  const swingByMatch = new Map(swings.map((s) => [s.match_id, s.value]));
  const comebackByMatch = new Map(comebacks.map((c) => [c.match_id, c]));
  const firstOfMatch = [...groupRows(rows, (row) => row.match_id).values()].map((group) => group[0] as PlayerMatchRow);
  return template.map((record) => {
    const id = record.record_id;
    const isMatch = MATCH_RECORDS.has(id);
    const valueOf = (row: PlayerMatchRow): number | null =>
      id === 'biggest_swing'
        ? (swingByMatch.get(row.match_id) ?? null)
        : id === 'biggest_comeback'
          ? (comebackByMatch.get(row.match_id)?.value ?? null)
          : row[RECORD_COLUMNS[id]];
    const source = isMatch ? firstOfMatch : rows;
    const recorded = source.flatMap((row) => {
      const value = valueOf(row);
      return value === null ? [] : [{ row, value }];
    });
    recorded.sort(
      (a, b) => b.value - a.value || a.row.match_id - b.row.match_id || (isMatch ? 0 : a.row.account_id - b.row.account_id),
    );
    const entries: RecordEntry[] = [];
    recorded.slice(0, limit).forEach(({ row, value }, position) => {
      const previous = entries[entries.length - 1];
      const rank = previous && previous.value === value ? previous.rank : position + 1;
      entries.push({
        rank,
        value,
        match_id: row.match_id,
        event: eventById.get(row.event_id) ?? { event_id: row.event_id, name: row.event_id },
        player: isMatch ? null : (names.get(row.account_id) ?? { account_id: row.account_id, name: String(row.account_id), name_source: 'account_id' }),
        hero: isMatch ? null : (heroById.get(row.hero_id) ?? { hero_id: row.hero_id, name: `Hero ${row.hero_id}`, portrait: null }),
        teams: teamsOf(id, comebackByMatch.get(row.match_id)),
      });
    });
    return { ...record, entries, unrecorded: source.length - recorded.length };
  });
}

/**
 * The leaderboards the page offers. `games` (most games played) stays in the export but is not a
 * statistic people look for here (owner decision 2026-12-21).
 */
export function offeredBoards(boards: readonly Board[]): Board[] {
  return boards.filter((b) => b.metric_id !== 'games');
}

/**
 * The query string with links from before the single Statistic menu translated: `record=` or
 * `metric=` becomes `stat=` (a valid `stat` wins, then the record). Null when nothing changes.
 */
export function migrateStatQuery(search: string, metrics: readonly string[], records: readonly string[]): string | null {
  const params = new URLSearchParams(search);
  const old = [
    [params.get('record'), records],
    [params.get('metric'), metrics],
  ] as const;
  if (old.every(([value]) => value === null)) return null;
  params.delete('record');
  params.delete('metric');
  const current = params.get('stat');
  if (current === null || ![...metrics, ...records].includes(current)) {
    const found = old.find(([value, known]) => value !== null && known.includes(value));
    if (found?.[0]) params.set('stat', found[0]);
  }
  const s = params.toString();
  return s ? `?${s}` : '';
}

/** The two teams of a `biggest_comeback` entry; null for every other record. */
function teamsOf(id: RecordId, comeback: PageLeaderboards['match_comebacks'][number] | undefined): RecordEntry['teams'] {
  return id === 'biggest_comeback' && comeback ? { came_back: comeback.came_back, threw: comeback.threw } : null;
}

/**
 * The missing-data part of a record board's note. Player records count player performances
 * (one row per player per match); `duration` counts matches (Codex phase 4 r2, P4-10).
 */
export function unrecordedNote(recordId: string, unrecorded: number): string | null {
  if (unrecorded <= 0) return null;
  const perMatch = MATCH_RECORDS.has(recordId as RecordId);
  const unit = perMatch ? (unrecorded === 1 ? 'match' : 'matches') : unrecorded === 1 ? 'player performance' : 'player performances';
  return `${unrecorded} ${unit} without this stat ${unrecorded === 1 ? 'is' : 'are'} left out, not counted as 0`;
}
