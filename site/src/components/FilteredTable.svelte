<script lang="ts">
  /**
   * A DataTable with URL-bound filters over precomputed row facets (e.g. a player's match
   * history by event, hero and result). Filter keys share `prefix`, so several filtered
   * tables can live on one page and in one URL.
   */
  import { onMount } from 'svelte';
  import { filterFacetRows, type FacetRow } from '../lib/entity-tables';
  import { FILTER_EVENT, schemaFromFilters, type FilterDef } from '../lib/filters';
  import type { SortState } from '../lib/sort';
  import type { Column } from '../lib/table-types';
  import { defaults, parseQuery } from '../lib/url-state';
  import DataTable from './DataTable.svelte';
  import FilterBar from './FilterBar.svelte';

  interface Props {
    id: string;
    caption: string;
    columns: Column[];
    rows: FacetRow[];
    /** Filter keys must start with `prefix`; the rest of the key names a facet. */
    filters: FilterDef[];
    prefix: string;
    filterLabel: string;
    initialSort?: SortState | null;
    pageSize?: number;
    note?: string;
  }
  let { id, caption, columns, rows, filters, prefix, filterLabel, initialSort = null, pageSize = 25, note }: Props = $props();

  // svelte-ignore state_referenced_locally
  const schema = schemaFromFilters(filters);
  let state = $state<Record<string, string | number>>(defaults(schema));
  const shown = $derived(filterFacetRows(rows, state, prefix));

  function readUrl() {
    state = parseQuery(window.location.search, schema);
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

<div class="filtered">
  <FilterBar {filters} label={filterLabel} />
  <DataTable
    {id}
    {caption}
    hideCaption
    note={note ?? (shown.length === rows.length ? undefined : `${shown.length} of ${rows.length} rows`)}
    {columns}
    rows={shown}
    {initialSort}
    {pageSize}
    emptyTitle="Nothing matches these filters"
    emptyMessage="Clear a filter to see more rows."
  />
</div>

<style>
  .filtered {
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
  }
</style>
