/**
 * The matches list (plan §12 "Matches"): filter definitions, URL filter state, row filtering and
 * the table model, as pure functions over the `page-matches` payload.
 *
 * Scope dimensions (event, region, stage, patch, last N events) go through `scope.ts`, so the
 * list keeps exactly the matches a stats page in the same scope would count. Team, player and
 * hero are entity filters on top. Player membership comes from `facts/player_match.json`
 * (the matches payload lists heroes per side but not players).
 */
import type {
  AccountId,
  EventId,
  FactsPlayerMatch,
  HeroId,
  HeroRef,
  MatchId,
  PageMatches,
  PlayerRef,
  Region,
  ScopeDimensions,
  Side,
  Stage,
  TeamId,
  TeamRef,
  UnavailableReason,
} from './contracts.gen';
import { formatDate } from './entity-tables';
import type { FilterDef, FilterOption } from './filters';
import { DASH } from './format';
import { href, teamLogoCell } from './nav';
import { resolveScope, rowInScope, type ScopeFilter, type ScopeKeys } from './scope';
import { isGrandFinal } from './stage-region';
import type { Column, TableRow } from './table-types';

export type MatchRow = PageMatches['rows'][number];

export const STAGE_LABELS: Record<Stage, string> = {
  qualifier: 'Qualifier',
  group_stage: 'Group stage',
  challenger: 'Challenger',
  on_stream: 'On stream',
  playoffs: 'Playoffs',
  finals: 'Finals',
  other: 'Other',
};

/** "from 3 games" when a number uses another count than the one already shown beside it, else null. */
export function differingSample(n: number, shown: number): string | null {
  return n === shown ? null : `from ${n} ${n === 1 ? 'game' : 'games'}`;
}

/** " · Finals" after an event name; nothing for `other` (weekly games) or no stage, where a label adds no information. */
export function stageSuffix(stage: Stage | null): string {
  return stage === null || stage === 'other' ? '' : ` · ${STAGE_LABELS[stage]}`;
}

/** Text for every contract `UnavailableReason`: unavailable is shown with its reason, never as 0. */
export const REASON_LABELS: Record<UnavailableReason, string> = {
  not_recorded: 'Not recorded',
  no_snapshot: 'No snapshot',
  lane_unclear: 'Lane unclear',
  patch_unknown: 'Patch unknown',
  no_sides: 'Sides unknown',
  not_destroyed: 'Not destroyed',
  not_damaged: 'Not damaged',
  no_games: 'No games',
  no_draft: 'No draft recorded',
  no_data_source: 'No data source',
  withheld_unvalidated: 'Withheld (not validated)',
  pending_api: 'Pending API',
  not_applicable: 'Not applicable',
};

export const SIDE_LABELS: Record<Side, string> = { amber: 'Amber', sapphire: 'Sapphire' };

/** "11 Dec 2026, 11:45 UTC" from an ISO timestamp. */
export function formatDateTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${formatDate(iso)}, ${d.toISOString().slice(11, 16)} UTC`;
}

/** URL query keys of the matches filter bar, in display order. */
export const MATCH_FILTER_KEYS = ['event', 'region', 'stage', 'patch', 'last', 'team', 'player', 'hero'] as const;
export type MatchFilterKey = (typeof MATCH_FILTER_KEYS)[number];

/** "Last N events" choices offered, capped at the number of events. */
const LAST_N_CHOICES = [1, 2, 3, 5, 10, 20];

/** Build-time extras: names for the player and hero filters (from the match payloads). */
export interface MatchFilterExtras {
  players: readonly PlayerRef[];
  heroes: readonly Pick<HeroRef, 'hero_id' | 'name'>[];
}

const byLabel = (a: FilterOption, b: FilterOption) =>
  a.label.localeCompare(b.label, 'en', { numeric: true, sensitivity: 'base' });

/** Every team that appears in the rows, on a side or in the series, by name. */
export function teamsInRows(rows: readonly MatchRow[]): TeamRef[] {
  const teams = new Map<TeamId, TeamRef>();
  for (const row of rows) {
    for (const team of [row.amber, row.sapphire, row.series?.team_a, row.series?.team_b]) {
      if (team) teams.set(team.team_id, team);
    }
  }
  return [...teams.values()].sort((a, b) => a.name.localeCompare(b.name, 'en', { sensitivity: 'base' }));
}

/**
 * The filter bar's definitions. The first option of each filter is "all" (value ''), stored as
 * an absent URL param. Events are listed newest first, as people look for recent ones.
 */
export function matchFilterDefs(
  payload: Pick<PageMatches, 'dimensions' | 'rows'>,
  extras: MatchFilterExtras,
): FilterDef[] {
  const { dimensions } = payload;
  const events = [...dimensions.events].sort((a, b) => b.order - a.order);
  const lastN = LAST_N_CHOICES.filter((n) => n < events.length);
  const all = (label: string): FilterOption => ({ value: '', label });
  return [
    {
      key: 'event',
      label: 'Event',
      options: [all('All events'), ...events.map((e) => ({ value: e.event_id, label: e.name }))],
    },
    {
      key: 'region',
      label: 'Region',
      options: [all('All regions'), ...dimensions.regions.map((r) => ({ value: r, label: r }))],
    },
    {
      key: 'stage',
      label: 'Stage',
      options: [all('All stages'), ...dimensions.stages.map((s) => ({ value: s, label: STAGE_LABELS[s] }))],
    },
    {
      key: 'patch',
      label: 'Patch',
      options: [
        all('All patches'),
        ...[...dimensions.patches]
          .sort((a, b) => b.effective_utc.localeCompare(a.effective_utc))
          .map((p) => ({ value: p.patch_id, label: p.label })),
      ],
    },
    {
      key: 'last',
      label: 'Recent',
      options: [all('All time'), ...lastN.map((n) => ({ value: String(n), label: n === 1 ? 'Last event' : `Last ${n} events` }))],
    },
    {
      key: 'team',
      label: 'Team',
      options: [all('All teams'), ...teamsInRows(payload.rows).map((t) => ({ value: t.team_id, label: t.name }))],
    },
    {
      key: 'player',
      label: 'Player',
      options: [
        all('All players'),
        ...extras.players.map((p) => ({ value: String(p.account_id), label: p.name })).sort(byLabel),
      ],
    },
    {
      key: 'hero',
      label: 'Hero',
      options: [all('All heroes'), ...extras.heroes.map((h) => ({ value: String(h.hero_id), label: h.name })).sort(byLabel)],
    },
  ];
}

/** A parsed matches filter: the finite scope plus the entity filters. */
export interface MatchFilter {
  scope: ScopeFilter;
  team: TeamId | null;
  player: AccountId | null;
  hero: HeroId | null;
}

const orNull = (value: string | number | undefined): string | null =>
  value === undefined || value === '' ? null : String(value);

/**
 * Turns URL filter state (as FilterBar keeps it: every key a string, '' = all) into a filter.
 * Values were already validated against the options by `parseQuery`.
 */
export function readMatchFilter(state: Readonly<Record<string, string | number>>): MatchFilter {
  const last = orNull(state.last);
  const player = orNull(state.player);
  const hero = orNull(state.hero);
  return {
    scope: {
      event_id: orNull(state.event) as EventId | null,
      region: orNull(state.region) as Region | null,
      stage: orNull(state.stage) as Stage | null,
      patch_id: orNull(state.patch),
      last_n_events: last === null ? null : Number(last),
    },
    team: orNull(state.team),
    player: player === null ? null : Number(player),
    hero: hero === null ? null : Number(hero),
  };
}

/** The scope keys of a match row (a whole match, so no side). */
export function matchScopeKeys(row: MatchRow): ScopeKeys {
  return {
    status: row.status,
    event_id: row.event.event_id,
    region: row.region,
    stage: row.stage,
    patch_id: row.patch.value?.patch_id ?? null,
  };
}

/** Whether a team played the match, on a side or (for games without sides) in its series. */
export function teamPlayed(row: MatchRow, teamId: TeamId): boolean {
  return [row.amber, row.sapphire, row.series?.team_a, row.series?.team_b].some((t) => t?.team_id === teamId);
}

/** The matches an account played, from the player facts. */
export function matchesOfPlayer(rows: FactsPlayerMatch['rows'], accountId: AccountId): Set<MatchId> {
  const out = new Set<MatchId>();
  for (const row of rows) if (row.account_id === accountId) out.add(row.match_id);
  return out;
}

/**
 * The rows a filter keeps. `playerMatches` is the result of `matchesOfPlayer` for
 * `filter.player`; the caller loads the facts first, and must not call this with a player filter
 * and no set (it throws, rather than silently ignoring the filter).
 */
export function filterMatches(
  rows: readonly MatchRow[],
  dimensions: ScopeDimensions,
  filter: MatchFilter,
  playerMatches: ReadonlySet<MatchId> | null = null,
): MatchRow[] {
  if (filter.player !== null && playerMatches === null) {
    throw new Error('filterMatches: a player filter needs the player facts loaded first');
  }
  const scope = resolveScope(filter.scope, dimensions);
  return rows.filter(
    (row) =>
      rowInScope(matchScopeKeys(row), scope, 'player_hero') &&
      (filter.team === null || teamPlayed(row, filter.team)) &&
      (filter.hero === null || row.heroes.amber.includes(filter.hero) || row.heroes.sapphire.includes(filter.hero)) &&
      (playerMatches === null || playerMatches.has(row.match_id)),
  );
}

/** Columns of the matches table (§12: date, event, stage, series score, teams, winner, duration, patch). */
export const MATCH_COLUMNS: Column[] = [
  { key: 'date', label: 'Date', title: 'Start date (UTC); links to the match', sortable: true, defaultDirection: 'descending' },
  // Secondary, so a phone shows who played next to the date.
  { key: 'event', label: 'Event', kind: 'entity', sortable: true, priority: 'secondary' },
  { key: 'stage', label: 'Stage', sortable: true, priority: 'secondary' },
  { key: 'amber', label: 'Amber', title: 'Team on the Amber side', kind: 'entity', sortable: true },
  { key: 'sapphire', label: 'Sapphire', title: 'Team on the Sapphire side', kind: 'entity', sortable: true },
  { key: 'winner', label: 'Winner', sortable: true },
  { key: 'series', label: 'Series', title: 'Series score (team A–team B) and game number', sortable: true, priority: 'secondary' },
  { key: 'duration', label: 'Duration', kind: 'duration', sortable: true },
  { key: 'patch', label: 'Patch', sortable: true, priority: 'secondary' },
];

function sideTeamCell(team: TeamRef | null, side: Side, winningSide: Side) {
  if (team === null) return { text: REASON_LABELS.no_sides, side };
  const outcome = side === winningSide ? ('won' as const) : ('lost' as const);
  return { text: team.name, href: href(`team/${team.team_id}/`), side, outcome, ...teamLogoCell(team) };
}

/** One table row per match, newest first when sorted by date. */
/**
 * The series score in the table's Amber–Sapphire column order. Payload scores are keyed by the
 * registry's team A/B, which is not necessarily amber/sapphire, so they are swapped when amber is
 * team B. When the sides are unknown (eligible_no_sides) each score is labelled with its team.
 */
export function seriesScoreText(
  series: NonNullable<MatchRow['series']>,
  amber: MatchRow['amber'],
): string {
  const { team_a: a, team_b: b } = series.score;
  if (amber?.team_id === series.team_b.team_id) return `${b}–${a}`;
  if (amber?.team_id === series.team_a.team_id) return `${a}–${b}`;
  return `${series.team_a.name} ${a}–${b} ${series.team_b.name}`;
}

export function matchTableRows(rows: readonly MatchRow[]): TableRow[] {
  return rows.map((row) => {
    const winnerTeam = row.winning_side === 'amber' ? row.amber : row.sapphire;
    const sideName = SIDE_LABELS[row.winning_side];
    const series = row.series;
    return {
      id: String(row.match_id),
      side: row.winning_side,
      ...(isGrandFinal(row.stage) ? { highlight: 'final' as const } : {}),
      cells: {
        date: { text: formatDate(row.start_time), href: href(`match/${row.match_id}/`), sort: row.start_time },
        event: { text: row.event.name, href: href(`event/${row.event.event_id}/`) },
        stage:
          row.stage === null
            ? 'Ungrouped'
            : isGrandFinal(row.stage)
              ? { text: STAGE_LABELS[row.stage], badge: 'final' as const }
              : row.stage === 'other'
                ? DASH
                : STAGE_LABELS[row.stage],
        amber: sideTeamCell(row.amber, 'amber', row.winning_side),
        sapphire: sideTeamCell(row.sapphire, 'sapphire', row.winning_side),
        winner: { text: winnerTeam ? winnerTeam.name : sideName, side: row.winning_side },
        series:
          series === null
            ? 'No series'
            : {
                text: seriesScoreText(series, row.amber),
                sub: series.game_number === null ? undefined : `G${series.game_number}`,
                sort: `${series.series_id} ${String(series.game_number ?? 0).padStart(2, '0')}`,
              },
        duration: row.duration_s,
        patch: row.patch.value === null ? REASON_LABELS[row.patch.unavailable_reason] : row.patch.value.label,
      },
    };
  });
}
