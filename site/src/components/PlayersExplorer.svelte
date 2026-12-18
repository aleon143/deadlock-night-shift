<script lang="ts">
  /**
   * Players list island: URL-bound scope filters and games threshold over a sortable table.
   * The default scope uses the exported rows as is; any other scope fetches the player facts
   * once and recomputes every row with metrics.ts (via entity-tables.ts). With `rowsUrl`, the
   * page sends only the first rows (`initial-rows.ts`) and the full list is fetched after mount;
   * any other scope or threshold waits for it.
   */
  import { onMount } from 'svelte';
  import type { FactsPlayerMatch, ScopeDimensions } from '../lib/contracts.gen';
  import {
    PLAYER_COLUMNS,
    playerDirectory,
    playerFilterDefs,
    playerQuery,
    playerRowsFromFacts,
    playerTableRows,
    withMinGames,
    type PlayerListRow,
  } from '../lib/entity-tables';
  import { FILTER_EVENT, schemaFromFilters } from '../lib/filters';
  import { fetchRows } from '../lib/initial-rows';
  import { LOW_SAMPLE_GAMES } from '../lib/metrics';
  import { parseQuery } from '../lib/url-state';
  import DataTable from './DataTable.svelte';
  import ErrorState from './ErrorState.svelte';
  import FilterBar from './FilterBar.svelte';
  import LoadingState from './LoadingState.svelte';

  interface Props {
    /** Default-scope rows from pages/players.json. */
    rows: PlayerListRow[];
    dimensions: ScopeDimensions;
    minGamesDefault: number;
    /** URL of facts/player_match.json. */
    factsUrl: string;
    /** Gallery only: pin a state instead of reacting to filters. */
    pinned?: 'loading' | 'error';
    /** Unique per page: DataTable element ids derive from it. */
    id?: string;
    filterLabel?: string;
    /** Where the full rows live when `rows` holds only the first ones. */
    rowsUrl?: string;
    /** Default-view counts over all rows, when `rows` holds only the first ones. */
    initialCounts?: { shown: number; total: number };
  }
  let {
    rows,
    dimensions,
    minGamesDefault,
    factsUrl,
    pinned,
    id = 'players',
    filterLabel = 'Player filters',
    rowsUrl,
    initialCounts,
  }: Props = $props();

  // svelte-ignore state_referenced_locally
  const filters = playerFilterDefs(dimensions, minGamesDefault);
  const schema = schemaFromFilters(filters);
  // svelte-ignore state_referenced_locally
  let allRows = $state(rows);
  // svelte-ignore state_referenced_locally
  let complete = $state(rowsUrl === undefined);
  let rowsError = $state<string | null>(null);
  const directory = $derived(playerDirectory(allRows));

  // svelte-ignore state_referenced_locally
  let query = $state(playerQuery({}, minGamesDefault));
  let facts = $state<FactsPlayerMatch | null>(null);
  // svelte-ignore state_referenced_locally
  let status = $state<'ready' | 'loading' | 'error'>(pinned ?? 'ready');
  let failure = $state('');

  // The default scope needs no facts: its rows are always on hand, so a failed or slow facts
  // request never blocks it (Codex phase 3 r1). Loading and error apply to other scopes only.
  // Until the full list arrives, only the default view (most games first) is exact.
  const partial = $derived(!complete && !(query.isDefaultScope && query.minGames === minGamesDefault));
  const view = $derived(
    pinned ?? (partial ? (rowsError === null ? 'loading' : 'error') : query.isDefaultScope ? 'ready' : status),
  );
  const scoped = $derived(
    query.isDefaultScope || facts === null ? allRows : playerRowsFromFacts(facts, query.filter, directory, LOW_SAMPLE_GAMES),
  );
  const shown = $derived(playerTableRows(withMinGames(scoped, query.minGames)));
  // Until the full list arrives the table holds only the players with the most games: no
  // sorting, and the note says how many (Codex phase 6 r2).
  const columns = $derived(complete ? PLAYER_COLUMNS : PLAYER_COLUMNS.map((c) => ({ ...c, sortable: false })));
  const resetKey = $derived(JSON.stringify([query.filter, query.minGames]));
  const counts = $derived(
    complete
      ? `${shown.length} of ${scoped.length} players`
      : `Top ${shown.length} by games of ${initialCounts?.shown ?? shown.length} players` +
          (rowsError === null ? ' (loading the rest; sorting starts when it arrives)' : ''),
  );
  const note = $derived(
    `${counts} with ${query.minGames}+ games · ` +
      `rates under ${LOW_SAMPLE_GAMES} games are flagged · win rate with 95% Wilson interval`,
  );

  async function ensureFacts() {
    if (facts !== null || query.isDefaultScope || status === 'loading') return;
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
    query = playerQuery(parseQuery(window.location.search, schema), minGamesDefault);
    void ensureFacts();
  }

  async function loadRows(url: string) {
    try {
      allRows = await fetchRows<PlayerListRow>(url);
      complete = true;
    } catch (error) {
      rowsError = error instanceof Error ? error.message : String(error);
    }
  }

  onMount(() => {
    if (rowsUrl !== undefined && !pinned) void loadRows(rowsUrl);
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
  <FilterBar {filters} label={filterLabel} />
  {#if view === 'loading'}
    <LoadingState variant="table" rows={6} label={partial ? 'Loading all players' : 'Recomputing players for this scope'} />
  {:else if view === 'error'}
    <ErrorState detail={partial ? (rowsError ?? '') : failure || `GET ${factsUrl} failed`} />
  {:else}
    {#if rowsError !== null && !complete}
      <ErrorState
        title="Could not load all players"
        message="Only the players with the most games below are available, without sorting or filters. Reload the page to try again."
        detail={rowsError}
      />
    {/if}
    <DataTable
      {id}
      caption="Players"
      {note}
      {columns}
      rows={shown}
      {resetKey}
      initialSort={{ key: 'games', direction: 'descending' }}
      pageSize={50}
      emptyTitle="No players in this scope"
      emptyMessage="Lower the minimum games or clear a filter to widen the scope."
    />
  {/if}
</div>

<style>
  .explorer {
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
  }
</style>
