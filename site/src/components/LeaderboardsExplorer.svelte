<script lang="ts">
  /**
   * Leaderboards and records island (F11): metric picker, average vs total, games threshold
   * and the finite scope filters, all bound to the URL. The default scope and threshold show
   * the exported payload; anything else fetches the player facts once and recomputes with
   * leaderboards-model.ts (metrics.ts for every value).
   */
  import { onMount } from 'svelte';
  import type { FactsPlayerMatch, PageLeaderboards } from '../lib/contracts.gen';
  import { matchHref, playerFilterDefs, playerHref, playerQuery, teamHref } from '../lib/entity-tables';
  import { comebackLabels } from '../lib/comebacks';
  import { FILTER_EVENT, schemaFromFilters, type FilterDef } from '../lib/filters';
  import { DASH, formatDecimal, formatDuration, formatInt, formatPercent } from '../lib/format';
  import { assetHref, href, teamLogoCell } from '../lib/nav';
  import type { Column, RichCell, TableRow } from '../lib/table-types';
  import { parseQuery } from '../lib/url-state';
  import DataTable from './DataTable.svelte';
  import ErrorState from './ErrorState.svelte';
  import FilterBar from './FilterBar.svelte';
  import LoadingState from './LoadingState.svelte';
  import {
    boardsFromRows,
    migrateStatQuery,
    offeredBoards,
    recordsFromRows,
    scopedRows,
    unrecordedNote,
    type Board,
    type BoardRecord,
    type Mode,
    type RankEntry,
  } from '../lib/leaderboards-model';

  interface Props {
    payload: Pick<PageLeaderboards, 'boards' | 'records' | 'players' | 'heroes' | 'min_games_default' | 'top_n' | 'records_top_n' | 'match_swings' | 'match_comebacks'>;
    dimensions: FactsPlayerMatch['dimensions'];
    /** URL of facts/player_match.json. */
    factsUrl: string;
    /** Gallery only: pin a state instead of reacting to filters. */
    pinned?: 'loading' | 'error';
    /** Unique per page: element ids derive from it. */
    id?: string;
    filterLabel?: string;
  }
  let { payload, dimensions, factsUrl, pinned, id = 'leaderboards', filterLabel = 'Leaderboard filters' }: Props = $props();

  // svelte-ignore state_referenced_locally
  const { boards: defaultBoards, records: defaultRecords, min_games_default: minDefault } = payload;
  const offered = offeredBoards(defaultBoards);
  // One menu for every statistic and one table under it, so a choice always changes what is on
  // screen (owner report 2026-12-21: the records table sat below a 25-row leaderboard).
  const pickers: FilterDef[] = [
    {
      key: 'stat',
      label: 'Statistic',
      options: [
        ...offered.map((b) => ({ value: b.metric_id, label: b.name, group: 'Player leaderboards' })),
        ...defaultRecords.map((r) => ({ value: r.record_id, label: r.name, group: 'Single-game records' })),
      ],
    },
    {
      key: 'mode',
      label: 'Rank by',
      options: [
        { value: 'average', label: 'Average' },
        { value: 'total', label: 'Total' },
      ],
    },
  ];
  // Before FilterBar mounts and reads the URL.
  // svelte-ignore state_referenced_locally
  if (typeof window !== 'undefined' && !pinned) {
    const search = migrateStatQuery(window.location.search, offered.map((b) => b.metric_id), defaultRecords.map((r) => r.record_id));
    if (search !== null) window.history.replaceState(window.history.state, '', `${window.location.pathname}${search}${window.location.hash}`);
  }
  // svelte-ignore state_referenced_locally
  const filters = [...pickers, ...playerFilterDefs(dimensions, minDefault)];
  const schema = schemaFromFilters(filters);

  let params = $state<Record<string, string | number>>({});
  const query = $derived(playerQuery(params, minDefault));
  const isRecord = $derived(defaultRecords.some((r) => r.record_id === params.stat));
  // Which rankings a board has never depends on the scope, so the exported board answers this
  // before any facts load. A board without the chosen mode falls back to the one it has.
  const modes = $derived(offered.find((b) => b.metric_id === params.stat) ?? (offered[0] as Board));
  const mode = $derived<Mode>(params.mode === 'total' ? (modes.total ? 'total' : 'average') : modes.average ? 'average' : 'total');
  /** Min games is the threshold of an average ranking; totals and single-game records have none. */
  const usesMin = $derived(!isRecord && mode === 'average');
  const isDefault = $derived(query.isDefaultScope && (!usesMin || query.minGames === minDefault));
  let facts = $state<FactsPlayerMatch | null>(null);
  // svelte-ignore state_referenced_locally
  let status = $state<'ready' | 'loading' | 'error'>(pinned ?? 'ready');
  let failure = $state('');
  // The default view needs no facts: its payload is always on hand, so a failed or slow facts
  // request never blocks it after Reset (Codex phase 4 r1, as in PlayersExplorer). Loading and
  // error apply to other views only; a completion after Reset only fills `facts`.
  const view = $derived(pinned ?? (isDefault ? 'ready' : status));

  const scoped = $derived(isDefault || facts === null ? null : scopedRows(facts.rows, dimensions, query.filter));
  const boards = $derived(
    scoped === null ? defaultBoards : boardsFromRows(scoped, defaultBoards, payload.players, query.minGames, payload.top_n),
  );
  const records = $derived(
    scoped === null
      ? defaultRecords
      : recordsFromRows(
          scoped,
          defaultRecords,
          payload.players,
          payload.heroes,
          dimensions.events.map((e) => ({ event_id: e.event_id, name: e.name })),
          payload.records_top_n,
          payload.match_swings,
          payload.match_comebacks,
        ),
  );

  const board = $derived(boards.find((b) => b.metric_id === params.stat) ?? (offeredBoards(boards)[0] as Board));
  const record = $derived(records.find((r) => r.record_id === params.stat) ?? (records[0] as BoardRecord));
  /** Menus that would do nothing for the chosen statistic. */
  const hidden = $derived([...(isRecord || !modes.average || !modes.total ? ['mode'] : []), ...(usesMin ? [] : ['min'])]);
  /** Glossary entry behind "How it's counted"; plain single-game counts need none. */
  const howTo = $derived(
    !isRecord
      ? mode === 'total' && board.metric_id !== 'mvps'
        ? 'leaderboard_total'
        : board.metric_id
      : record.record_id === 'biggest_swing'
        ? 'win_probability_swing'
        : record.record_id === 'biggest_comeback'
          ? 'comeback'
          : undefined,
  );
  const ranking = $derived(mode === 'average' ? board.average : board.total);

  function valueCell(entry: RankEntry): RichCell {
    let text: string;
    let sub: string | undefined;
    if (mode === 'average' && board.metric_id === 'win_rate') {
      text = formatPercent(entry.value);
      if (entry.interval) sub = `CI ${formatPercent(entry.interval.low, 0).replace('%', '')}–${formatPercent(entry.interval.high, 0)}`;
    } else if (mode === 'average' && board.metric_id === 'kda') {
      text = formatDecimal(entry.value, 2);
    } else {
      text = formatInt(entry.value);
    }
    if (entry.estimated) sub = `${entry.estimated} est.`;
    if (!sub && entry.n !== entry.games) sub = `from ${entry.n} of ${entry.games} games`;
    return { text, sort: entry.value, ...(sub ? { sub } : {}) };
  }

  const rankColumns = $derived<Column[]>([
    { key: 'rank', label: 'Rank', kind: 'int', priority: 'primary' },
    { key: 'player', label: 'Player', kind: 'entity', priority: 'primary' },
    { key: 'team', label: 'Team', kind: 'entity', priority: 'secondary' },
    // MVPs carry an "est." count beside the value, which needs the room on a phone.
    { key: 'games', label: 'Games', kind: 'int', priority: board.metric_id === 'mvps' ? 'secondary' : undefined },
    { key: 'value', label: ranking?.label ?? board.name, kind: 'int', align: 'end', priority: 'primary', bar: {} },
  ]);
  const rankRows = $derived<TableRow[]>(
    (ranking?.entries ?? []).map((entry) => ({
      id: String(entry.player.account_id),
      cells: {
        rank: entry.rank,
        player: { text: entry.player.name, href: playerHref(entry.player.account_id) },
        team: entry.current_team ? { text: entry.current_team.name, href: teamHref(entry.current_team.team_id), ...teamLogoCell(entry.current_team) } : { text: 'No team', sort: null },
        games: entry.games,
        value: valueCell(entry),
      },
    })),
  );
  const rankNote = $derived(
    [
      board.metric_id === 'mvps' ? "The game's own picks; before 2026 our estimate (est.)" : null,
      mode === 'average' ? `Players with ${query.minGames}+ games` : board.metric_id === 'mvps' ? 'Players with at least one MVP' : 'Every player, no games threshold',
      `top ${payload.top_n}`,
      ranking && ranking.unranked > 0 ? `${ranking.unranked} without a recorded value not ranked` : null,
    ]
      .filter(Boolean)
      .join(' · '),
  );

  // A comeback names the two teams in the player column; its value is the loser's highest chance.
  const isComeback = $derived(record.record_id === 'biggest_comeback');
  const recordColumns: Column[] = $derived([
    { key: 'rank', label: 'Rank', kind: 'int', priority: 'primary' },
    {
      key: 'value',
      label: isComeback ? 'Won from' : 'Value',
      title: isComeback ? "The winner's lowest win chance (the loser's highest was 100 minus it)" : undefined,
      kind: 'int',
      align: 'end',
      priority: 'primary',
      // The number is the winner's chance, the sort value the loser's: a bar would contradict it.
      ...(isComeback ? {} : { bar: {} }),
    },
    { key: 'player', label: isComeback ? 'Winner · loser' : 'Player', kind: 'entity', priority: 'primary' },
    { key: 'hero', label: 'Hero', kind: 'entity', priority: 'secondary' },
    { key: 'match', label: 'Match', kind: 'entity', priority: 'primary' },
    { key: 'event', label: 'Event', kind: 'entity', priority: 'secondary' },
  ]);
  const recordRows = $derived<TableRow[]>(
    record.entries.map((entry, i) => ({
      id: `${entry.match_id}-${entry.player?.account_id ?? 'match'}-${i}`,
      cells: {
        rank: entry.rank,
        value: {
          text:
            record.unit === 'seconds'
              ? formatDuration(entry.value)
              : record.unit === 'percentage_points'
                ? `${formatInt(entry.value)} pts`
                : record.unit === 'percent'
                  ? `${100 - entry.value}%`
                  : formatInt(entry.value),
          sort: entry.value,
        },
        player: entry.player
          ? { text: entry.player.name, href: playerHref(entry.player.account_id) }
          : entry.teams
            ? {
                text: `${entry.teams.came_back.name} over ${entry.teams.threw.name}`,
                items: [
                  { text: entry.teams.came_back.name, href: teamHref(entry.teams.came_back.team_id), sub: comebackLabels(entry.value).winner },
                  { text: entry.teams.threw.name, href: teamHref(entry.teams.threw.team_id), sub: comebackLabels(entry.value).loser },
                ],
              }
            : { text: 'Whole match', sort: null },
        hero: entry.hero ? { text: entry.hero.name, href: href(`hero/${entry.hero.hero_id}/`), portrait: assetHref(entry.hero.portrait) } : { text: DASH, sort: null },
        match: { text: String(entry.match_id), href: matchHref(entry.match_id) },
        event: { text: entry.event.name, href: href(`event/${entry.event.event_id}/`) },
      },
    })),
  );
  // Bars measure against the unfiltered record, so a filter does not rescale them.
  const recordBarMax = $derived(
    Math.max(0, ...(defaultRecords.find((r) => r.record_id === record.record_id)?.entries.map((e) => e.value) ?? [])),
  );
  const barMax = $derived({ value: recordBarMax });
  const recordNote = $derived(
    [
      `Top ${payload.records_top_n} single-game values`,
      unrecordedNote(record.record_id, record.unrecorded),
    ]
      .filter(Boolean)
      .join(' · '),
  );

  async function ensureFacts() {
    if (facts !== null || isDefault || status === 'loading') return;
    status = 'loading';
    try {
      const response = await fetch(factsUrl);
      if (!response.ok) throw new Error(`GET ${factsUrl} → ${response.status}`);
      facts = (await response.json()) as FactsPlayerMatch;
      status = 'ready';
    } catch (error) {
      failure = error instanceof Error ? error.message : String(error);
      status = 'error';
    }
  }

  function readUrl() {
    if (pinned) return;
    params = parseQuery(window.location.search, schema);
    void ensureFacts();
  }

  onMount(() => {
    readUrl();
    window.addEventListener(FILTER_EVENT, readUrl);
    window.addEventListener('popstate', readUrl);
    return () => {
      window.removeEventListener(FILTER_EVENT, readUrl);
      window.removeEventListener('popstate', readUrl);
    };
  });
</script>

<div class="explorer">
  <FilterBar {filters} label={filterLabel} {howTo} {hidden} primary={['stat', 'mode']} />
  {#if view === 'loading'}
    <LoadingState variant="table" rows={6} label="Recomputing leaderboards for this scope" />
  {:else if view === 'error'}
    <ErrorState detail={failure || `GET ${factsUrl} failed`} />
  {:else if !isRecord}
    <section class="block" aria-labelledby="{id}-board-h">
      <h2 id="{id}-board-h" class="heading">
        {board.name}{board.metric_id === 'mvps' ? '' : ` · ${mode === 'average' ? 'average' : 'total'}`}
      </h2>
      <DataTable
        id="{id}-board"
        caption="{board.name} leaderboard"
        hideCaption
        note={rankNote}
        columns={rankColumns}
        rows={rankRows}
        pageSize={0}
        emptyTitle="No ranked players in this scope"
        emptyMessage={mode === 'average' ? 'Lower the minimum games or widen the scope.' : 'Widen the scope.'}
      />
    </section>
  {:else}
    <section class="block" aria-labelledby="{id}-record-h">
      <h2 id="{id}-record-h" class="heading">{record.name} · single game</h2>
      <DataTable
        id="{id}-record"
        caption="{record.name} record"
        hideCaption
        note={recordNote}
        columns={recordColumns}
        rows={recordRows}
        {barMax}
        pageSize={0}
        emptyTitle="No records in this scope"
        emptyMessage="No counted game in this scope recorded this stat."
      />
    </section>
  {/if}
</div>

<style>
  .explorer {
    display: flex;
    flex-direction: column;
    gap: var(--space-6);
  }
  .block {
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
  }
  .heading {
    margin: 0;
    font-size: var(--text-lg);
  }
</style>
