<script lang="ts">
  /**
   * Heroes list island: URL-bound scope filters over a sortable table. The default scope uses
   * the exported rows as is; any other scope fetches the hero facts once and recomputes every
   * row with `summarizeHeroes` (metrics.ts, via hero-tables.ts), which also applies the
   * pick-rate side rule (PLAN-13).
   */
  import { onMount } from 'svelte';
  import type { FactsHeroMatch, ScopeDimensions } from '../lib/contracts.gen';
  import { playerQuery } from '../lib/entity-tables';
  import { HERO_COLUMNS, heroDirectory, heroFilterDefs, heroRowsFromFacts, heroTableRows, type HeroListRow } from '../lib/hero-tables';
  import { FILTER_EVENT, schemaFromFilters } from '../lib/filters';
  import { LOW_SAMPLE_GAMES, draftedMatchCount } from '../lib/metrics';
  import { columnMaxima } from '../lib/table-bars';
  import { parseQuery } from '../lib/url-state';
  import DataTable from './DataTable.svelte';
  import ErrorState from './ErrorState.svelte';
  import FilterBar from './FilterBar.svelte';
  import LoadingState from './LoadingState.svelte';

  interface Props {
    /** Default-scope rows from pages/heroes.json. */
    rows: HeroListRow[];
    dimensions: ScopeDimensions;
    /** Counted matches of the default scope (pick-rate denominator), for the sample line. */
    scopeMatches: number;
    /** Drafted matches of the default scope (ban-rate denominator), for the ban-rate note. */
    draftedMatches: number;
    /** URL of facts/hero_match.json. */
    factsUrl: string;
    /** Gallery only: pin a state instead of reacting to filters. */
    pinned?: 'loading' | 'error';
    /** Unique per page: DataTable element ids derive from it. */
    id?: string;
    filterLabel?: string;
    /** Lifted hero colours by hero id (build-time `heroColours()`); bars and portrait rings. */
    colours?: Record<string, string>;
  }
  let { rows, dimensions, scopeMatches, draftedMatches, factsUrl, pinned, id = 'heroes', filterLabel = 'Hero filters', colours = {} }: Props = $props();

  // svelte-ignore state_referenced_locally
  const filters = heroFilterDefs(dimensions);
  const schema = schemaFromFilters(filters);
  // svelte-ignore state_referenced_locally
  const directory = heroDirectory(rows);

  let query = $state(playerQuery({}, LOW_SAMPLE_GAMES));
  let facts = $state<FactsHeroMatch | null>(null);
  // svelte-ignore state_referenced_locally
  let status = $state<'ready' | 'loading' | 'error'>(pinned ?? 'ready');
  let failure = $state('');
  // The default view needs no facts: its payload is always on hand, so a failed or slow facts
  // request never blocks it after Reset (Codex phase 4 r1, as in PlayersExplorer). Loading and
  // error apply to other views only; a completion after Reset only fills `facts`.
  const view = $derived(pinned ?? (query.isDefaultScope ? 'ready' : status));

  const scoped = $derived(
    query.isDefaultScope || facts === null ? rows : heroRowsFromFacts(facts, query.filter, directory, LOW_SAMPLE_GAMES),
  );
  const colourMap = $derived(new Map(Object.entries(colours).map(([k, v]) => [Number(k), v])));
  const shown = $derived(heroTableRows(scoped, colourMap));
  // Bars keep the default-scope scale: a filter never stretches a smaller value to full width.
  const barMax = $derived(columnMaxima(heroTableRows(rows, colourMap), HERO_COLUMNS));
  const matches = $derived(query.isDefaultScope || facts === null ? scopeMatches : (scoped[0]?.pick_rate.denominator ?? 0));
  const note = $derived(
    `${scoped.filter((r) => r.picks > 0).length} heroes picked in ${matches} matches · win rates under ${LOW_SAMPLE_GAMES} picks are flagged · ` +
      `rates with 95% Wilson interval`,
  );

  const drafted = $derived(query.isDefaultScope || facts === null ? draftedMatches : draftedMatchCount(facts, query.filter));
  const banNote = $derived(`Ban rate: share of games with a recorded draft (${drafted})`);

  async function ensureFacts() {
    if (facts !== null || query.isDefaultScope || status === 'loading') return;
    status = 'loading';
    try {
      const response = await fetch(factsUrl);
      if (!response.ok) throw new Error(`GET ${factsUrl} → ${response.status}`);
      facts = (await response.json()) as FactsHeroMatch;
      status = 'ready';
    } catch (error) {
      failure = error instanceof Error ? error.message : String(error);
      status = 'error';
    }
  }

  function readUrl() {
    if (pinned) return;
    query = playerQuery(parseQuery(window.location.search, schema), LOW_SAMPLE_GAMES);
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
  <FilterBar {filters} label={filterLabel} />
  {#if view === 'loading'}
    <LoadingState variant="table" rows={6} label="Recomputing heroes for this scope" />
  {:else if view === 'error'}
    <ErrorState detail={failure || `GET ${factsUrl} failed`} />
  {:else}
    <DataTable
      {id}
      caption="Heroes"
      {note}
      columns={HERO_COLUMNS}
      rows={shown}
      {barMax}
      initialSort={{ key: 'picks', direction: 'descending' }}
      pageSize={0}
      emptyTitle="No heroes in this scope"
      emptyMessage="No counted match is in this scope. Clear a filter to widen it."
    />
    <p class="ban-note" id="{id}-ban-note">{banNote}</p>
  {/if}
</div>

<style>
  .explorer {
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
  }
  .ban-note {
    font-size: var(--text-xs);
    color: var(--text-muted);
  }
</style>
