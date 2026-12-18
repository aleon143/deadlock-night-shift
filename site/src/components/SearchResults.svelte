<script lang="ts">
  /**
   * Full results for the query in `?q=` (the shell search's "See all results" and its no-JS
   * fallback): up to 50 entries, best match first, each linking to its page.
   */
  import { onMount } from 'svelte';
  import EmptyState from './EmptyState.svelte';
  import ErrorState from './ErrorState.svelte';
  import LoadingState from './LoadingState.svelte';
  import { buildSearch, KIND_LABEL, loadEntries, type SearchEntry, type SearchHit } from '../lib/search-index';

  interface Props {
    indexUrl: string;
    /** Gallery only: entries and query to show without fetching or reading the URL. */
    entries?: SearchEntry[];
    query?: string;
    pinned?: 'loading' | 'error';
    /** Unique per page: element ids derive from it. */
    id?: string;
  }
  let { indexUrl, entries, query: fixedQuery, pinned, id = 'results' }: Props = $props();

  // svelte-ignore state_referenced_locally
  let query = $state(fixedQuery ?? '');
  // svelte-ignore state_referenced_locally
  let status = $state<'loading' | 'ready' | 'error'>(pinned ?? (entries ? 'ready' : 'loading'));
  // svelte-ignore state_referenced_locally
  let search = $state<((q: string, limit?: number) => SearchHit[]) | null>(entries ? buildSearch(entries) : null);
  let failure = $state('');
  const hits = $derived(search ? search(query, 50) : []);

  onMount(() => {
    if (fixedQuery === undefined) query = new URLSearchParams(window.location.search).get('q') ?? '';
    if (search || pinned) return;
    loadEntries(indexUrl)
      .then((loaded) => {
        search = buildSearch(loaded);
        status = 'ready';
      })
      .catch((error: unknown) => {
        failure = error instanceof Error ? error.message : String(error);
        status = 'error';
      });
  });
</script>

<section class="results" aria-labelledby="{id}-heading">
  <h2 id="{id}-heading" class="heading">
    {query.trim() ? `Results for “${query.trim()}”` : 'Search'}
  </h2>
  {#if status === 'loading'}
    <LoadingState variant="table" rows={4} label="Loading the search index" />
  {:else if status === 'error'}
    <ErrorState detail={failure || `GET ${indexUrl} failed`} />
  {:else if query.trim() === ''}
    <EmptyState title="Type a search" message="Search by player handle, team name or alias, hero, event or match id." />
  {:else if hits.length === 0}
    <EmptyState title="No results" message="No player, team, hero, event or match matches this search." />
  {:else}
    <p class="count" aria-live="polite">{hits.length} result{hits.length === 1 ? '' : 's'}</p>
    <ul class="list">
      {#each hits as hit (hit.key)}
        <li>
          <span class="kind">{KIND_LABEL[hit.entry.kind]}</span>
          <a href={hit.href}>{hit.entry.name}</a>
          {#if hit.via}<span class="meta">also known as {hit.via}</span>
          {:else if hit.entry.detail}<span class="meta">{hit.entry.detail}</span>{/if}
        </li>
      {/each}
    </ul>
  {/if}
</section>

<style>
  .results {
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
  }
  .heading {
    margin: 0;
    font-size: var(--text-lg);
  }
  .count {
    margin: 0;
    font-size: var(--text-sm);
    color: var(--text-muted);
  }
  .list {
    margin: 0;
    padding: 0;
    list-style: none;
    border-top: 1px solid var(--border);
  }
  li {
    display: grid;
    grid-template-columns: 72px 1fr;
    gap: 0 var(--space-3);
    padding: var(--space-3) var(--space-2);
    border-bottom: 1px solid var(--border);
  }
  .kind {
    grid-row: span 2;
    font-size: var(--text-xs);
    font-weight: 600;
    letter-spacing: var(--tracking-label);
    text-transform: uppercase;
    color: var(--text-muted);
    align-self: center;
  }
  a {
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .meta {
    grid-column: 2;
    font-size: var(--text-xs);
    color: var(--text-muted);
  }
</style>
