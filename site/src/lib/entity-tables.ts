/**
 * Table models for the events, players and teams pages (plan §12).
 *
 * Every row is built from a page payload or, for filtered player views, from facts rows summed
 * by `metrics.ts`. Nothing here computes a statistic of its own: it only picks fields, formats
 * them, and turns an unavailable value into its contract reason (never 0 or blank).
 */
import type {
  AccountId,
  EventId,
  FactsPlayerMatch,
  GameSummary,
  PageCoverage,
  PagePlayer,
  PagePlayers,
  PageTeam,
  PageTeams,
  PatchId,
  Rate,
  Region,
  ScopeDimensions,
  SeriesSummary,
  Side,
  Stage,
  StandingsGroup,
  Stat,
  TeamRef,
  TopPerformer,
  HeroPickRow,
  UnavailableReason,
} from './contracts.gen';
import { DASH, formatDecimal, formatDuration, formatInt, formatPercent } from './format';
import type { FilterDef } from './filters';
import { groupRows, summarizePlayerRows, LOW_SAMPLE_GAMES } from './metrics';
import { moonPhase, type MoonInfo } from './moon';
import { assetHref, href, teamLogoCell } from './nav';
import { filterFacts, resolveScope, type ScopeFilter } from './scope';
import { isGrandFinal, regionChips } from './stage-region';
import type { Column, RichCell, TableRow } from './table-types';

/** Lifted hero colours by hero id (data.ts `heroColours()`); heroes without one are absent. */
export type HeroColours = ReadonlyMap<number, string>;

/** `hue` fields for a row and its hero cell when the hero has a colour. */
const hueOf = (colours: HeroColours | undefined, heroId: number): { hue?: string } => {
  const hue = colours?.get(heroId);
  return hue ? { hue } : {};
};

// ── Links and labels ─────────────────────────────────────────────────────────

export const playerHref = (id: AccountId): string => href(`player/${id}/`);
export const teamHref = (id: string): string => href(`team/${id}/`);
export const eventHref = (id: EventId): string => href(`event/${id}/`);
export const matchHref = (id: number): string => href(`match/${id}/`);
export const heroHref = (id: number): string => href(`hero/${id}/`);

/** Plain-language text for each contract reason; shown wherever a value is unavailable. */
export const REASON_TEXT: Record<UnavailableReason, string> = {
  not_recorded: 'Not recorded',
  no_snapshot: 'No snapshot',
  lane_unclear: 'Lane unclear',
  patch_unknown: 'Patch unknown',
  no_sides: 'Sides unknown',
  not_destroyed: 'None destroyed',
  not_damaged: 'Not damaged',
  no_games: 'No games',
  no_draft: 'No draft recorded',
  no_data_source: 'No data source',
  withheld_unvalidated: 'Withheld',
  pending_api: 'Pending API',
  not_applicable: 'Not applicable',
};

export function reasonText(reason: UnavailableReason): string {
  return REASON_TEXT[reason];
}

export const STAGE_LABEL: Record<Stage, string> = {
  qualifier: 'Qualifier',
  group_stage: 'Group stage',
  challenger: 'Challenger',
  on_stream: 'On stream',
  playoffs: 'Playoffs',
  finals: 'Finals',
  other: 'Other',
};

/** Caption of one standings table: "EU standings", or just "Standings" when no region is known. */
export function standingsCaption(region: Region | null): string {
  return region === null ? 'Standings' : `${region} standings`;
}

export function regionLabel(region: Region | null): string {
  return region ?? 'No region';
}

/** "2026-12-11" or an ISO timestamp → "11 Dec 2026" (UTC); null → dash. */
export function formatDate(iso: string | null): string {
  if (iso === null) return DASH;
  const date = new Date(iso.length === 10 ? `${iso}T00:00:00Z` : iso);
  if (Number.isNaN(date.getTime())) return DASH;
  return date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
}

// ── Cells ───────────────────────────────────────────────────────────────────

/** Unavailable values sort after every real value in descending order. */
const UNAVAILABLE_SORT = null;

/**
 * A rate as "57.3%", or its unavailable reason. The 95% interval is left out: the games column
 * beside it is the sample signal (owner 2026-12-21); comparisons ask for it with `interval`.
 */
export function rateCell(r: Rate, { interval = false }: { interval?: boolean } = {}): RichCell {
  if (r.value === null) return { text: reasonText(r.unavailable_reason), sort: UNAVAILABLE_SORT };
  const sub = interval && r.interval ? `CI ${formatPercent(r.interval.low, 0).replace('%', '')}–${formatPercent(r.interval.high, 0)}` : undefined;
  return { text: formatPercent(r.value), sort: r.value, ...(sub ? { sub } : {}) };
}

/** A stat with `digits` decimals, or its unavailable reason. */
export function statCell(s: Stat, digits = 1): RichCell {
  if (s.value === null) return { text: reasonText(s.unavailable_reason), sort: UNAVAILABLE_SORT };
  return { text: digits === 0 ? formatInt(s.value) : formatDecimal(s.value, digits), sort: s.value };
}

/** A value for StatTile: the number, its interval (rates) and reason text. */
export interface TileValue {
  value: number | null;
  n: number;
  interval: [number, number] | null;
  unavailableReason?: string;
}

export function rateTile(r: Rate): TileValue {
  return {
    value: r.value === null ? null : r.value * 100,
    n: r.denominator,
    interval: r.interval ? [r.interval.low, r.interval.high] : null,
    ...(r.value === null ? { unavailableReason: reasonText(r.unavailable_reason) } : {}),
  };
}

export function statTile(s: Stat): TileValue {
  return {
    value: s.value,
    n: s.n,
    interval: null,
    ...(s.value === null ? { unavailableReason: reasonText(s.unavailable_reason) } : {}),
  };
}

const teamCell = (team: TeamRef | null): RichCell | null =>
  team === null ? null : { text: team.name, href: teamHref(team.team_id), ...teamLogoCell(team) };

const teamCellOr = (team: TeamRef | null, missing: string): RichCell =>
  teamCell(team) ?? { text: missing, sort: null };

const rateColumn = (key: string, label: string, title: string): Column => ({
  key,
  label,
  title,
  kind: 'pct',
  sortable: true,
});

// ── Players list ────────────────────────────────────────────────────────────

export type PlayerListRow = PagePlayers['rows'][number];

export const PLAYER_COLUMNS: Column[] = [
  { key: 'player', label: 'Player', kind: 'entity', sortable: true, priority: 'primary' },
  { key: 'team', label: 'Team', kind: 'entity', sortable: true },
  { key: 'games', label: 'Games', kind: 'int', sortable: true, priority: 'primary', bar: {} },
  rateColumn('win_rate', 'Win rate', 'Win rate'),
  { key: 'kda', label: 'KDA', title: 'Kills plus assists per death', kind: 'dec2', sortable: true },
  { key: 'spm', label: 'Souls/min', title: 'Souls per minute', kind: 'int', sortable: true },
  { key: 'dpm', label: 'Dmg/min', title: 'Damage per minute', kind: 'int', sortable: true, priority: 'secondary' },
];

export function playerTableRows(rows: readonly PlayerListRow[]): TableRow[] {
  return rows.map((row) => ({
    id: String(row.player.account_id),
    cells: {
      player: { text: row.player.name, href: playerHref(row.player.account_id) },
      team: teamCellOr(row.current_team, 'No team'),
      games: row.games,
      win_rate: rateCell(row.win_rate),
      kda: statCell(row.kda, 2),
      spm: statCell(row.souls_per_min, 0),
      dpm: statCell(row.damage_per_min, 0),
    },
  }));
}

/** Names and current teams from the default payload, used to label recomputed rows. */
export type PlayerDirectory = Record<string, Pick<PlayerListRow, 'player' | 'current_team'>>;

export function playerDirectory(rows: readonly PlayerListRow[]): PlayerDirectory {
  const out: PlayerDirectory = {};
  for (const row of rows) out[String(row.player.account_id)] = { player: row.player, current_team: row.current_team };
  return out;
}

/**
 * The players list for another scope: facts rows filtered by `scope.ts`, summed per player by
 * `summarizePlayerRows`. A player missing from the directory is shown by account id.
 */
export function playerRowsFromFacts(
  facts: Pick<FactsPlayerMatch, 'dimensions' | 'rows'>,
  filter: ScopeFilter,
  directory: PlayerDirectory,
  lowSampleThreshold = LOW_SAMPLE_GAMES,
): PlayerListRow[] {
  const scope = resolveScope(filter, facts.dimensions);
  const byPlayer = groupRows(filterFacts(facts.rows, scope, 'player_hero'), (row) => row.account_id);
  return [...byPlayer].map(([accountId, rows]) => {
    const s = summarizePlayerRows(rows, { lowSampleThreshold });
    const known = directory[String(accountId)];
    return {
      player: known?.player ?? { account_id: accountId, name: String(accountId), name_source: 'account_id' },
      current_team: known?.current_team ?? null,
      games: s.games,
      wins: s.wins,
      win_rate: s.win_rate,
      kda: s.kda,
      souls_per_min: s.souls_per_min,
      damage_per_min: s.damage_per_min,
      low_sample: s.low_sample,
    };
  });
}

/** Players with at least `minGames` games (the threshold control). */
export function withMinGames(rows: readonly PlayerListRow[], minGames: number): PlayerListRow[] {
  return rows.filter((row) => row.games >= minGames);
}

// ── Players list: filters ───────────────────────────────────────────────────

export const MIN_GAMES_CHOICES = [1, 3, 5, 10, 20, 30] as const;
export const LAST_N_CHOICES = [1, 2, 3, 5, 10] as const;

/** The finite scope filters plus the threshold control, as URL-bound FilterBar fields. */
export function playerFilterDefs(dimensions: ScopeDimensions, minGamesDefault: number): FilterDef[] {
  const minChoices = [...new Set([minGamesDefault, ...MIN_GAMES_CHOICES])].sort((a, b) => a - b);
  return [
    {
      key: 'min',
      label: 'Min games',
      options: [minGamesDefault, ...minChoices.filter((n) => n !== minGamesDefault)].map((n) => ({
        value: String(n),
        label: `${n}+`,
      })),
    },
    {
      key: 'event',
      label: 'Event',
      options: [
        { value: '', label: 'All events' },
        ...[...dimensions.events].sort((a, b) => b.order - a.order).map((e) => ({ value: e.event_id, label: e.name })),
      ],
    },
    {
      key: 'last',
      label: 'Last events',
      options: [{ value: '', label: 'Any' }, ...LAST_N_CHOICES.map((n) => ({ value: String(n), label: `Last ${n}` }))],
    },
    {
      key: 'region',
      label: 'Region',
      options: [{ value: '', label: 'All regions' }, ...dimensions.regions.map((r) => ({ value: r, label: r }))],
    },
    {
      key: 'stage',
      label: 'Stage',
      options: [{ value: '', label: 'All stages' }, ...dimensions.stages.map((s) => ({ value: s, label: STAGE_LABEL[s] }))],
    },
    {
      key: 'patch',
      label: 'Patch',
      options: [{ value: '', label: 'All patches' }, ...dimensions.patches.map((p) => ({ value: p.patch_id, label: p.label }))],
    },
    {
      key: 'side',
      label: 'Side',
      options: [
        { value: '', label: 'Both sides' },
        { value: 'amber', label: 'Amber' },
        { value: 'sapphire', label: 'Sapphire' },
      ],
    },
  ];
}

export interface PlayerQuery {
  filter: ScopeFilter;
  minGames: number;
  /** True when no scope dimension is set: the default payload applies as is. */
  isDefaultScope: boolean;
}

/** FilterBar state (already validated against the filter options) → scope and threshold. */
export function playerQuery(state: Record<string, string | number>, minGamesDefault: number): PlayerQuery {
  const text = (key: string): string => String(state[key] ?? '');
  const filter: ScopeFilter = {};
  if (text('event')) filter.event_id = text('event');
  if (text('region')) filter.region = text('region') as Region;
  if (text('stage')) filter.stage = text('stage') as Stage;
  if (text('patch')) filter.patch_id = text('patch') as PatchId;
  if (text('side')) filter.side = text('side') as Side;
  if (text('last')) filter.last_n_events = Number(text('last'));
  const min = Number(text('min'));
  return {
    filter,
    minGames: Number.isInteger(min) && min > 0 ? min : minGamesDefault,
    isDefaultScope: Object.keys(filter).length === 0,
  };
}

// ── Teams list ──────────────────────────────────────────────────────────────

export const TEAM_COLUMNS: Column[] = [
  { key: 'team', label: 'Team', kind: 'entity', sortable: true },
  { key: 'series', label: 'Series W–L', title: 'Series won and lost', kind: 'text', sortable: true, align: 'end' },
  { key: 'games', label: 'Games', kind: 'int', sortable: true, bar: {} },
  { key: 'record', label: 'Game W–L', title: 'Games won and lost', kind: 'text', align: 'end' },
  rateColumn('win_rate', 'Win rate', 'Game win rate'),
  { key: 'last', label: 'Last played', kind: 'text', sortable: true, defaultDirection: 'descending', priority: 'secondary' },
];

/** Aliases other than the team's own name (the export lists the name itself as an alias). */
function otherAliases(name: string, aliases: readonly string[]): string[] {
  const key = (s: string) => s.trim().toLowerCase();
  return aliases.filter((a) => key(a) !== key(name));
}

export function teamTableRows(rows: PageTeams['rows']): TableRow[] {
  return rows.map((row) => {
    const aliases = otherAliases(row.team.name, row.aliases);
    return {
      id: row.team.team_id,
      cells: {
        team: {
          text: row.team.name,
          href: teamHref(row.team.team_id),
          ...teamLogoCell(row.team),
          ...(aliases.length > 0 ? { sub: `aka ${aliases.join(', ')}` } : {}),
        },
        series: { text: `${row.record.series_wins}–${row.record.series_losses}`, sort: row.record.series_wins },
        games: row.record.games,
        record: `${row.record.wins}–${row.record.losses}`,
        win_rate: rateCell(row.record.win_rate),
        last: { text: formatDate(row.last_played), sort: row.last_played ?? null },
      },
    };
  });
}

// ── Events list ─────────────────────────────────────────────────────────────

/** Header tooltip and screen-reader text of the "Not counted" column: what each part means. */
export const NOT_COUNTED_TITLE =
  'Games not fully counted. Without sides: counted for players and heroes only, sides unknown. Pending: waiting for the match API. Not in stats: forfeit, unavailable or rejected.';

/** Where a "Not counted" cell links: the per-event table of the coverage page. */
export const COVERAGE_EVENTS_ANCHOR = 'coverage/#events-title';

type CoverageCounts = PageCoverage['events'][number]['counts'];

/** The three kinds of game an event's "Counted games" does not fully cover, in display order. */
export function notCountedParts(counts: CoverageCounts): { withoutSides: number; pending: number; notInStats: number; total: number } {
  const withoutSides = counts.eligible_no_sides;
  const pending = counts.pending_api;
  const notInStats = counts.forfeit + counts.unavailable + counts.rejected;
  return { withoutSides, pending, notInStats, total: withoutSides + pending + notInStats };
}

/**
 * Text of a "Not counted" cell: only the non-zero parts, e.g. "1 pending · 2 not in stats";
 * a dash when every game of the event is fully counted. The labels take no plural form.
 */
export function notCountedText(counts: CoverageCounts): string {
  const { withoutSides, pending, notInStats } = notCountedParts(counts);
  const parts = [
    withoutSides > 0 ? `${formatInt(withoutSides)} without sides` : null,
    pending > 0 ? `${formatInt(pending)} pending` : null,
    notInStats > 0 ? `${formatInt(notInStats)} not in stats` : null,
  ].filter((part) => part !== null);
  return parts.length > 0 ? parts.join(' · ') : DASH;
}

/** The cell itself: sorted by the total, linked to the coverage page when there is something to explain. */
export function notCountedCell(counts: CoverageCounts | undefined): RichCell | null {
  if (!counts) return null;
  const { total } = notCountedParts(counts);
  return {
    text: notCountedText(counts),
    sort: total,
    ...(total > 0 ? { href: href(COVERAGE_EVENTS_ANCHOR) } : {}),
  };
}

export const EVENT_COLUMNS: Column[] = [
  { key: 'event', label: 'Event', kind: 'entity', sortable: true },
  { key: 'date', label: 'Start', kind: 'text', sortable: true, defaultDirection: 'descending' },
  { key: 'counted', label: 'Counted games', title: 'Games in stats (eligible and eligible without sides)', kind: 'int', sortable: true },
  {
    key: 'not_counted',
    label: 'Not counted',
    title: NOT_COUNTED_TITLE,
    kind: 'text',
    align: 'end',
    sortable: true,
    defaultDirection: 'descending',
    priority: 'secondary',
  },
];

/**
 * One row per event of the scope dimensions, newest first, with coverage counts. `hasPage`
 * says whether the event page was built, so a link never points to a missing page.
 */
export function eventListRows(
  dimensions: ScopeDimensions,
  coverage: PageCoverage['events'],
  hasPage: (id: EventId) => boolean,
): TableRow[] {
  const counts = new Map(coverage.map((entry) => [entry.event.event_id, entry.counts]));
  return [...dimensions.events]
    .sort((a, b) => b.order - a.order)
    .map((event) => {
      const c = counts.get(event.event_id);
      return {
        id: event.event_id,
        cells: {
          event: {
            text: event.name,
            ...(hasPage(event.event_id) ? { href: eventHref(event.event_id) } : {}),
            sub: event.kind,
            chips: regionChips(event.regions),
          },
          date: {
            text: formatDate(event.start_date),
            sort: event.start_date ?? null,
          },
          counted: c ? c.eligible + c.eligible_no_sides : null,
          not_counted: notCountedCell(c),
        },
      };
    });
}

// ── Event page ──────────────────────────────────────────────────────────────

export const STANDINGS_COLUMNS: Column[] = [
  { key: 'team', label: 'Team', kind: 'entity' },
  { key: 'rank', label: 'Rank', kind: 'int' },
  { key: 'series', label: 'Series W–L', title: 'Series won and lost', kind: 'text', align: 'end' },
  { key: 'games', label: 'Game W–L', title: 'Games won and lost', kind: 'text', align: 'end' },
  { key: 'diff', label: 'Diff', title: 'Game difference', kind: 'signed' },
];

/** Standings rows in the payload's rank order (never re-ranked here). */
export function standingsRows(group: StandingsGroup): TableRow[] {
  return group.rows.map((row) => ({
    id: row.team.team_id,
    cells: {
      team: { text: row.team.name, href: teamHref(row.team.team_id), ...teamLogoCell(row.team) },
      rank: row.rank,
      series: `${row.series_wins}–${row.series_losses}`,
      games: `${row.game_wins}–${row.game_losses}`,
      diff: row.game_diff,
    },
  }));
}

/** Glossary names by metric id, for top-performer labels. */
export type MetricNames = Record<string, string>;

export const PERFORMER_COLUMNS: Column[] = [
  { key: 'metric', label: 'Metric', kind: 'text' },
  { key: 'player', label: 'Player', kind: 'entity' },
  { key: 'team', label: 'Team', kind: 'entity' },
  { key: 'value', label: 'Value', kind: 'dec1' },
  { key: 'n', label: 'Games', kind: 'int' },
];

export function performerRows(performers: readonly TopPerformer[], names: MetricNames): TableRow[] {
  return performers.map((p, i) => ({
    id: `${p.metric_id}-${p.player.account_id}-${i}`,
    cells: {
      metric: names[p.metric_id] ?? p.metric_id,
      player: { text: p.player.name, href: playerHref(p.player.account_id) },
      team: teamCellOr(p.team, 'No team'),
      value: statCell(p.stat, p.metric_id === 'kda' ? 2 : p.metric_id.endsWith('_per_min') ? 0 : 1),
      n: p.stat.n,
    },
  }));
}

export const HERO_PICK_COLUMNS: Column[] = [
  { key: 'hero', label: 'Hero', kind: 'entity', sortable: true },
  rateColumn('pick_rate', 'Pick rate', 'Pick rate'),
  { key: 'picks', label: 'Picks', kind: 'int', sortable: true },
  rateColumn('win_rate', 'Win rate', 'Hero win rate'),
];

export function heroPickRows(rows: readonly HeroPickRow[], colours?: HeroColours): TableRow[] {
  return rows.map((row) => ({
    id: String(row.hero.hero_id),
    cells: {
      hero: { text: row.hero.name, href: heroHref(row.hero.hero_id), portrait: assetHref(row.hero.portrait), ...hueOf(colours, row.hero.hero_id) },
      pick_rate: rateCell(row.pick_rate),
      picks: row.pick_rate.numerator,
      win_rate: rateCell(row.win_rate),
    },
  }));
}

// ── Series lists (event and team pages) ─────────────────────────────────────

/** How one game of a series reads in a list: link when it has a match, status otherwise. */
export interface GameLink {
  label: string;
  href: string | null;
  detail: string;
  /** "Leviathan won" / "Amber won", or null when the game has no known winner. */
  winner: string | null;
  /** The remaining detail parts joined by " · ". */
  rest: string;
  side: Side | null;
}

const STATUS_TEXT: Record<GameSummary['status'], string> = {
  pending_api: 'Pending API',
  eligible: 'Counted',
  eligible_no_sides: 'Counted, sides unknown',
  forfeit: 'Forfeit',
  unavailable: 'Unavailable',
  rejected: 'Rejected',
};

export function gameLinks(games: readonly GameSummary[]): GameLink[] {
  return games.map((game, i) => {
    const label = `Game ${game.game_number ?? i + 1}`;
    const counted = game.status === 'eligible' || game.status === 'eligible_no_sides';
    let winner: string | null = null;
    if (game.winner) winner = `${game.winner.name} won`;
    else if (counted && game.winning_side) winner = `${game.winning_side === 'amber' ? 'Amber' : 'Sapphire'} won`;
    const rest: string[] = [];
    if (!counted) rest.push(STATUS_TEXT[game.status]);
    if (game.duration_s !== null) rest.push(formatDuration(game.duration_s));
    const parts = winner ? [winner, ...rest] : rest;
    return {
      label,
      href: counted && game.match_id !== null ? matchHref(game.match_id) : null,
      detail: parts.join(' · '),
      winner,
      rest: rest.join(' · '),
      side: game.winning_side,
    };
  });
}

/** `event_id` → `start_date` from the scope dimensions, so every moon is the moon of its event's week. */
export function eventStartDates(dimensions: { events: readonly { event_id: string; start_date: string | null }[] }): Map<string, string> {
  const dates = new Map<string, string>();
  for (const e of dimensions.events) if (e.start_date) dates.set(e.event_id, e.start_date);
  return dates;
}

/** The moon of a series' event week (null when the event has no start date). */
export function seriesMoon(eventId: string, startDates: ReadonlyMap<string, string | null> | null): MoonInfo | null {
  return moonPhase(startDates?.get(eventId));
}

/** Display fields of one series card. */
export interface SeriesView {
  id: string;
  title: string;
  /** Event · stage · format · date; the region is left out when known (it is drawn as a chip). */
  meta: string;
  /**
   * The same for a card, where the badge, chip and score already say the rest: event and stage
   * (not "Finals" beside the Grand final badge, nor "Other"), date.
   */
  cardMeta: { event: string; rest: string };
  /** Region chip of the series; null = not stated (the meta says "No region"). */
  region: Region | null;
  /** The region's grand final (stage `finals`): gold card and a "Grand final" badge. */
  grandFinal: boolean;
  teamA: { name: string; href: string; logo: string | null; won: boolean; outcome: Outcome };
  teamB: { name: string; href: string; logo: string | null; won: boolean; outcome: Outcome };
  /** True when the winner was awarded the series rather than playing it out. */
  awarded: boolean;
  score: string;
  /** The two games-won numbers, so cards style each side without parsing `score`. */
  scoreA: number;
  scoreB: number;
  /** "Team A won (awarded)", "In progress", … */
  result: string;
  games: GameLink[];
  mvp: SeriesSummary['mvp'];
}

const SERIES_STATUS: Record<SeriesSummary['status'], string> = {
  scheduled: 'Scheduled',
  in_progress: 'In progress',
  completed: 'Completed',
  unresolved: 'Unresolved',
};

export type Outcome = 'won' | 'lost' | 'none';

/** Each team's outcome; `none`/`none` unless the series has a counted winner. */
export function seriesOutcome(
  series: Pick<SeriesSummary, 'team_a' | 'team_b' | 'winner' | 'result_source'>,
): { a: Outcome; b: Outcome; awarded: boolean } {
  if (!series.winner || series.result_source === 'none') return { a: 'none', b: 'none', awarded: false };
  const winnerId = series.winner.team_id;
  return {
    a: winnerId === series.team_a.team_id ? 'won' : 'lost',
    b: winnerId === series.team_b.team_id ? 'won' : 'lost',
    awarded: series.result_source === 'awarded',
  };
}

/** The home card's result line: "X won" only for a counted result (Codex winners r1). */
export function latestResultText(series: SeriesSummary): string {
  if (series.winner && series.result_source !== 'none') return `${series.winner.name} won`;
  if (series.status === 'completed') return 'Completed, no counted result';
  return SERIES_STATUS[series.status];
}

export function seriesView(series: SeriesSummary): SeriesView {
  const outcome = seriesOutcome(series);
  const result =
    series.winner && series.result_source !== 'none'
      ? `${series.winner.name} won${series.result_source === 'awarded' ? ' (awarded)' : ''}`
      : SERIES_STATUS[series.status];
  const meta = [
    series.event.name,
    series.stage === 'other' ? null : STAGE_LABEL[series.stage],
    series.region === null ? regionLabel(null) : null,
    series.format === 'unknown' ? null : series.format.toUpperCase(),
    series.first_start_time ? formatDate(series.first_start_time) : null,
  ]
    .filter((part): part is string => part !== null)
    .join(' · ');
  return {
    id: series.series_id,
    title: `${series.team_a.name} vs ${series.team_b.name}`,
    meta,
    cardMeta: {
      event: series.event.name,
      rest: [
        isGrandFinal(series.stage) || series.stage === 'other' ? null : STAGE_LABEL[series.stage],
        series.region === null ? regionLabel(null) : null,
        series.first_start_time ? formatDate(series.first_start_time) : null,
      ]
        .filter((part): part is string => part !== null)
        .join(' · '),
    },
    region: series.region,
    grandFinal: isGrandFinal(series.stage),
    teamA: { name: series.team_a.name, href: teamHref(series.team_a.team_id), logo: assetHref(series.team_a.logo), won: outcome.a === 'won', outcome: outcome.a },
    teamB: { name: series.team_b.name, href: teamHref(series.team_b.team_id), logo: assetHref(series.team_b.logo), won: outcome.b === 'won', outcome: outcome.b },
    awarded: outcome.awarded,
    score: `${series.score.team_a}–${series.score.team_b}`,
    scoreA: series.score.team_a,
    scoreB: series.score.team_b,
    result,
    games: gameLinks(series.games),
    mvp: series.mvp,
  };
}

// ── Player page ─────────────────────────────────────────────────────────────

export const HERO_POOL_COLUMNS: Column[] = [
  { key: 'hero', label: 'Hero', kind: 'entity', sortable: true },
  { key: 'games', label: 'Games', kind: 'int', sortable: true, bar: { hue: 'row' } },
  rateColumn('win_rate', 'Win rate', 'Win rate'),
  { key: 'kda', label: 'KDA', title: 'Kills plus assists per death', kind: 'dec2', sortable: true },
  { key: 'spm', label: 'Souls/min', title: 'Souls per minute', kind: 'int', sortable: true },
];

export function playerHeroPoolRows(pool: PagePlayer['hero_pool'], colours?: HeroColours): TableRow[] {
  return pool.map((row) => ({
    id: String(row.hero.hero_id),
    ...hueOf(colours, row.hero.hero_id),
    cells: {
      hero: { text: row.hero.name, href: heroHref(row.hero.hero_id), portrait: assetHref(row.hero.portrait), ...hueOf(colours, row.hero.hero_id) },
      games: row.games,
      win_rate: rateCell(row.win_rate),
      kda: statCell(row.kda, 2),
      spm: statCell(row.souls_per_min, 0),
    },
  }));
}

/** One point of the form chart: an event's win rate with its interval. */
export interface FormPoint {
  label: string;
  games: number;
  /** Proportion, null when unavailable. */
  winRate: number | null;
  low: number | null;
  high: number | null;
  kda: string;
  reason: string | null;
}

/** Form by event, oldest first (the payload's order is kept; it is chronological). */
export function formPoints(form: PagePlayer['form']): FormPoint[] {
  return form.map((row) => ({
    label: row.event.name,
    games: row.games,
    winRate: row.win_rate.value,
    low: row.win_rate.interval?.low ?? null,
    high: row.win_rate.interval?.high ?? null,
    kda: statCell(row.kda, 2).text,
    reason: row.win_rate.value === null ? reasonText(row.win_rate.unavailable_reason) : null,
  }));
}

export const TEAMMATE_COLUMNS: Column[] = [
  { key: 'player', label: 'Teammate', kind: 'entity', sortable: true },
  { key: 'games', label: 'Games together', kind: 'int', sortable: true },
  { key: 'wins', label: 'Wins together', kind: 'int', sortable: true },
];

export function teammateRows(rows: PagePlayer['teammates']): TableRow[] {
  return rows.map((row) => ({
    id: String(row.player.account_id),
    cells: {
      player: { text: row.player.name, href: playerHref(row.player.account_id) },
      games: row.games,
      wins: row.wins,
    },
  }));
}

export const MATCH_HISTORY_COLUMNS: Column[] = [
  { key: 'date', label: 'Date', kind: 'entity', sortable: true, defaultDirection: 'descending' },
  { key: 'event', label: 'Event', kind: 'entity', sortable: true },
  { key: 'hero', label: 'Hero', kind: 'entity', sortable: true },
  { key: 'result', label: 'Result', kind: 'text', sortable: true },
  { key: 'opponent', label: 'Opponent', kind: 'entity', sortable: true },
  { key: 'k', label: 'K', title: 'Kills', kind: 'int', sortable: true },
  { key: 'd', label: 'D', title: 'Deaths', kind: 'int', sortable: true },
  { key: 'a', label: 'A', title: 'Assists', kind: 'int', sortable: true },
  { key: 'souls', label: 'Souls', kind: 'souls', sortable: true, priority: 'secondary' },
  { key: 'duration', label: 'Duration', kind: 'duration', sortable: true, priority: 'secondary' },
];

/** Match history rows; `facets` carry the values the history filters match on. */
export type FacetRow = TableRow & { facets: Record<string, string> };

export function matchHistoryRows(rows: PagePlayer['match_history']): FacetRow[] {
  return rows.map((row) => ({
    id: String(row.match_id),
    side: row.side,
    facets: { event: row.event.event_id, hero: String(row.hero.hero_id), result: row.won ? 'win' : 'loss' },
    cells: {
      date: { text: formatDate(row.start_time), href: matchHref(row.match_id), sort: row.start_time },
      event: { text: row.event.name, href: eventHref(row.event.event_id) },
      hero: { text: row.hero.name, href: heroHref(row.hero.hero_id), portrait: assetHref(row.hero.portrait) },
      result: { text: row.won ? 'Win' : 'Loss', outcome: row.won ? 'won' : 'lost' },
      opponent: teamCellOr(row.opponent, 'Unknown'),
      k: row.kills,
      d: row.deaths,
      a: row.assists,
      souls: row.net_worth,
      duration: row.duration_s,
    },
  }));
}

/** History filters: event, hero and result, with options taken from the rows themselves. */
export function matchHistoryFilters(rows: PagePlayer['match_history']): FilterDef[] {
  const unique = <T>(items: T[], key: (item: T) => string, label: (item: T) => string) =>
    [...new Map(items.map((item) => [key(item), label(item)]))]
      .map(([value, text]) => ({ value, label: text }))
      .sort((a, b) => a.label.localeCompare(b.label));
  return [
    { key: 'h_event', label: 'Event', options: [{ value: '', label: 'All events' }, ...unique(rows, (r) => r.event.event_id, (r) => r.event.name)] },
    { key: 'h_hero', label: 'Hero', options: [{ value: '', label: 'All heroes' }, ...unique(rows, (r) => String(r.hero.hero_id), (r) => r.hero.name)] },
    {
      key: 'h_result',
      label: 'Result',
      options: [
        { value: '', label: 'Wins and losses' },
        { value: 'win', label: 'Wins' },
        { value: 'loss', label: 'Losses' },
      ],
    },
  ];
}

/**
 * Rows whose facets match every set filter. Filter keys are the facet names with a prefix
 * (`h_event` filters facet `event`), so several tables can share one URL.
 */
export function filterFacetRows<Row extends FacetRow>(
  rows: readonly Row[],
  state: Record<string, string | number>,
  prefix: string,
): Row[] {
  const wanted = Object.entries(state)
    .filter(([key, value]) => key.startsWith(prefix) && String(value) !== '')
    .map(([key, value]) => [key.slice(prefix.length), String(value)] as const);
  return rows.filter((row) => wanted.every(([facet, value]) => row.facets[facet] === value));
}

// ── Team page ───────────────────────────────────────────────────────────────

export const ROSTER_HISTORY_COLUMNS: Column[] = [
  { key: 'player', label: 'Player', kind: 'entity', sortable: true },
  { key: 'first', label: 'First game', kind: 'text', sortable: true },
  { key: 'last', label: 'Last game', kind: 'text', sortable: true, defaultDirection: 'descending' },
  { key: 'games', label: 'Games', kind: 'int', sortable: true },
];

/** Roster spells (payload order: most recent first). */
export function rosterHistoryRows(rows: PageTeam['roster_history']): TableRow[] {
  return rows.map((row) => ({
    id: String(row.player.account_id),
    cells: {
      player: { text: row.player.name, href: playerHref(row.player.account_id) },
      first: { text: formatDate(row.first_start), sort: row.first_start },
      last: { text: formatDate(row.last_start), sort: row.last_start },
      games: row.games,
    },
  }));
}

/** A player's team spells for the page header, most recent first. */
export function teamSpans(teams: PagePlayer['teams']): { id: string; name: string; href: string; range: string; games: number }[] {
  return teams.map((spell) => ({
    id: spell.team.team_id,
    name: spell.team.name,
    href: teamHref(spell.team.team_id),
    range: `${formatDate(spell.first_start)} – ${formatDate(spell.last_start)}`,
    games: spell.games,
  }));
}

/** A roster spell placed on a shared time axis, as fractions of the axis (0–1). */
export interface TimelineBar {
  id: string;
  label: string;
  href: string;
  start: number;
  width: number;
  range: string;
  games: number;
}

/** Spells on one axis from the earliest first game to the latest last game. */
export function rosterTimeline(rows: PageTeam['roster_history']): TimelineBar[] {
  const times = rows.flatMap((row) => [Date.parse(row.first_start), Date.parse(row.last_start)]);
  const min = Math.min(...times);
  const span = Math.max(...times) - min;
  return rows.map((row) => {
    const start = Date.parse(row.first_start);
    const end = Date.parse(row.last_start);
    return {
      id: String(row.player.account_id),
      label: row.player.name,
      href: playerHref(row.player.account_id),
      start: span > 0 ? (start - min) / span : 0,
      width: span > 0 ? (end - start) / span : 1,
      range: `${formatDate(row.first_start)} – ${formatDate(row.last_start)}`,
      games: row.games,
    };
  });
}

export const TEAM_HERO_POOL_COLUMNS: Column[] = [
  { key: 'hero', label: 'Hero', kind: 'entity', sortable: true },
  { key: 'picks', label: 'Picks', kind: 'int', sortable: true, bar: { hue: 'row' } },
  rateColumn('win_rate', 'Win rate', 'Win rate'),
];

export function teamHeroPoolRows(pool: PageTeam['hero_pool'], colours?: HeroColours): TableRow[] {
  return pool.map((row) => ({
    id: String(row.hero.hero_id),
    ...hueOf(colours, row.hero.hero_id),
    cells: { hero: { text: row.hero.name, href: heroHref(row.hero.hero_id), portrait: assetHref(row.hero.portrait), ...hueOf(colours, row.hero.hero_id) }, picks: row.picks, win_rate: rateCell(row.win_rate) },
  }));
}

export const HEAD_TO_HEAD_COLUMNS: Column[] = [
  { key: 'opponent', label: 'Opponent', kind: 'entity', sortable: true },
  { key: 'series', label: 'Series W–L', kind: 'text', sortable: true, align: 'end' },
  { key: 'games', label: 'Game W–L', kind: 'text', sortable: true, align: 'end' },
];

export function headToHeadRows(rows: PageTeam['head_to_head']): TableRow[] {
  return rows.map((row) => ({
    id: row.opponent.team_id,
    cells: {
      opponent: { text: row.opponent.name, href: teamHref(row.opponent.team_id), ...teamLogoCell(row.opponent) },
      series: { text: `${row.series_wins}–${row.series_losses}`, sort: row.series_wins - row.series_losses },
      games: { text: `${row.game_wins}–${row.game_losses}`, sort: row.game_wins - row.game_losses },
    },
  }));
}

/**
 * Series page framing. Whether the series was played comes from its registered games, never
 * from the history cutoff: an unplayed series of an old event has a cutoff (its event's start)
 * but no result (P4-11). An official award is a result even without games (P4-12).
 */
export function seriesFraming(
  gameCount: number,
  cutoff: string | null,
  resultSource: 'awarded' | 'inferred' | 'none',
): { eyebrow: string | undefined; going: string; played: boolean; emptyGames: { title: string; message: string } } {
  const played = gameCount > 0;
  const awarded = resultSource === 'awarded';
  return {
    eyebrow: played || awarded ? undefined : 'Series preview',
    going: cutoff === null ? 'to date' : `before ${formatDate(cutoff)}`,
    played,
    emptyGames: awarded
      ? { title: 'No games registered', message: 'The result was awarded by the organizers; no game of this series is registered.' }
      : { title: 'Not played yet', message: 'No game of this series is registered yet.' },
  };
}
