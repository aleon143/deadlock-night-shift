<script lang="ts">
  /**
   * The matches list island (plan §12 "Matches"): URL-bound filter bar, a sample-size line and a
   * sortable, paginated table. Filtering is `matches-list.ts`; the player filter loads
   * `facts/player_match.json` on first use. With `rowsUrl`, the page sends only the newest rows
   * (`initial-rows.ts`) and the full list is fetched after mount; filters wait for it.
   */
  import { onMount } from 'svelte';
  import type { FactsPlayerMatch, MatchId, PageMatches } from '../lib/contracts.gen';
  import { FILTER_EVENT, schemaFromFilters, type FilterDef } from '../lib/filters';
  import {
    MATCH_COLUMNS,
    filterMatches,
    matchTableRows,
    matchesOfPlayer,
    readMatchFilter,
    type MatchFilter,
  } from '../lib/matches-list';
  import { fetchRows } from '../lib/initial-rows';
  import { isLowSample, LOW_SAMPLE_GAMES } from '../lib/metrics';
  import { dataUrl } from '../lib/nav';
  import { defaults, parseQuery } from '../lib/url-state';
  import DataTable from './DataTable.svelte';
  import ErrorState from './ErrorState.svelte';
  import FilterBar from './FilterBar.svelte';
  import LoadingState from './LoadingState.svelte';
  import LowSampleBadge from './LowSampleBadge.svelte';

  interface Props {
    payload: Pick<PageMatches, 'rows' | 'dimensions'>;
    filters: FilterDef[];
    pageSize?: number;
    /** Where the player facts live; tests and the gallery can point elsewhere. */
    playerFactsUrl?: string;
    /** Where the full rows live when `payload.rows` holds only the first ones. */
    rowsUrl?: string;
    /** Count of all rows, when `payload.rows` holds only the first ones. */
    totalRows?: number;
  }
  let { payload, filters, pageSize = 25, playerFactsUrl = dataUrl('facts/player_match.json'), rowsUrl, totalRows }: Props = $props();

  // svelte-ignore state_referenced_locally
  const schema = schemaFromFilters(filters);
  const defaultFilter = JSON.stringify(readMatchFilter(defaults(schema)));
  let filter = $state<MatchFilter>(readMatchFilter(defaults(schema)));
  // svelte-ignore state_referenced_locally
  let allRows = $state(payload.rows);
  // svelte-ignore state_referenced_locally
  let complete = $state(rowsUrl === undefined);
  let rowsError = $state<string | null>(null);
  const total = $derived(complete ? allRows.length : (totalRows ?? allRows.length));
  let playerFacts = $state<FactsPlayerMatch['rows'] | null>(null);
  let factsError = $state<string | null>(null);
  let loadingFacts = $state(false);

  const playerMatches = $derived<ReadonlySet<MatchId> | null>(
    filter.player !== null && playerFacts !== null ? matchesOfPlayer(playerFacts, filter.player) : null,
  );
  // Until the full list arrives, only the default view (newest first) is exact.
  const partial = $derived(!complete && JSON.stringify(filter) !== defaultFilter);
  const waiting = $derived(partial || (filter.player !== null && playerMatches === null));
  const kept = $derived(waiting ? [] : filterMatches(allRows, payload.dimensions, filter, playerMatches));
  // Until the full list arrives the table holds only the newest rows: no sorting, and the
  // sample line says how many (Codex phase 6 r2).
  const columns = $derived(complete ? MATCH_COLUMNS : MATCH_COLUMNS.map((c) => ({ ...c, sortable: false })));
  const resetKey = $derived(JSON.stringify(filter));
  const rows = $derived(matchTableRows(kept));
  const low = $derived(kept.length > 0 && isLowSample(kept.length));

  async function loadPlayerFacts() {
    if (playerFacts !== null || loadingFacts) return;
    loadingFacts = true;
    factsError = null;
    try {
      const res = await fetch(playerFactsUrl);
      if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
      const facts = (await res.json()) as FactsPlayerMatch;
      playerFacts = facts.rows;
    } catch (err) {
      factsError = err instanceof Error ? err.message : String(err);
    } finally {
      loadingFacts = false;
    }
  }

  function apply(state: Record<string, string | number>) {
    filter = readMatchFilter(state);
    if (filter.player !== null) void loadPlayerFacts();
  }

  async function loadRows(url: string) {
    try {
      allRows = await fetchRows<PageMatches['rows'][number]>(url);
      complete = true;
    } catch (err) {
      rowsError = err instanceof Error ? err.message : String(err);
    }
  }

  onMount(() => {
    if (rowsUrl !== undefined) void loadRows(rowsUrl);
    // FilterBar announces its state on mount, before this listener exists: read the URL too.
    apply(parseQuery(window.location.search, schema));
    const onFilters = (e: Event) => apply((e as CustomEvent<Record<string, string | number>>).detail);
    const onPop = () => apply(parseQuery(window.location.search, schema));
    window.addEventListener(FILTER_EVENT, onFilters);
    window.addEventListener('popstate', onPop);
    return () => {
      window.removeEventListener(FILTER_EVENT, onFilters);
      window.removeEventListener('popstate', onPop);
    };
  });
</script>

<div class="explorer">
  <FilterBar {filters} label="Match filters" howTo="games" />

  <p class="sample" aria-live="polite" data-testid="sample-size">
    {#if partial && rowsError === null}
      <span class="muted">Loading all matches…</span>
    {:else if waiting && !partial}
      <span class="muted">Loading player matches…</span>
    {:else if !complete && !partial}
      <span class="num">Newest <strong>{allRows.length.toLocaleString('en-US')}</strong> of {total.toLocaleString('en-US')} matches</span>
      {#if rowsError === null}<span class="muted">Loading the rest; sorting starts when it arrives.</span>{/if}
    {:else if !partial}
      <span class="num"><strong>{kept.length.toLocaleString('en-US')}</strong> of {total.toLocaleString('en-US')} matches</span>
      {#if low}
        <LowSampleBadge n={kept.length} />
        <span class="muted">Under {LOW_SAMPLE_GAMES} games: treat rates in this scope with caution.</span>
      {/if}
    {/if}
  </p>

  {#if partial && rowsError !== null}
    <ErrorState
      title="Could not load all matches"
      message="Filtering needs the full match list. Reload the page to try again."
      detail={rowsError}
    />
  {:else if partial}
    <LoadingState variant="table" rows={6} label="Loading all matches" />
  {:else if factsError !== null && filter.player !== null}
    <ErrorState
      title="Could not load player matches"
      message="The player filter needs the player facts file. Reload the page to try again."
      detail={factsError}
    />
  {:else if waiting}
    <LoadingState variant="table" rows={6} label="Loading player matches" />
  {:else}
    {#if rowsError !== null && !complete}
      <ErrorState
        title="Could not load all matches"
        message="Only the newest matches below are available, without sorting or filters. Reload the page to try again."
        detail={rowsError}
      />
    {/if}
    <DataTable
      id="matches"
      caption="Matches"
      hideCaption
      {columns}
      {rows}
      {resetKey}
      {pageSize}
      initialSort={{ key: 'date', direction: 'descending' }}
      emptyTitle="No matches in this scope"
      emptyMessage="No counted match fits every filter. Remove a filter or press Reset."
      maxHeight="none"
    />
  {/if}
</div>

<style>
  .explorer {
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
  }
  .sample {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-3);
    margin: 0;
    font-size: var(--text-sm);
    color: var(--text);
  }
</style>
