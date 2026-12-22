<script lang="ts">
  /**
   * Player comparison island (F15): two players, URL-bound (`?a=&b=`), over one scope with the
   * players explorer's filters (`event`, `last`, `region`, `stage`, `patch`, `side`, and `min`
   * as the percentile pool). Fetches `facts/player_match.json` once and recomputes everything
   * with metrics.ts through compare.ts.
   */
  import { onMount } from 'svelte';
  import type { FactsPlayerMatch, ScopeDimensions } from '../lib/contracts.gen';
  import {
    COMPARE_METRICS,
    COMPARE_PLAYER_SCHEMA,
    HERO_POOL_COMPARE_COLUMNS,
    compareColumns,
    compareFilterDefs,
    compareLabels,
    comparePlayerHref,
    comparePlayers,
    compareRows,
    compareTeamHref,
    percentileExplanation,
    type CompareDirectory,
    type CompareSide,
    type CompareSlot,
    type CompareView,
  } from '../lib/compare';
  import { playerFilterDefs, playerQuery } from '../lib/entity-tables';
  import { FILTER_EVENT, schemaFromFilters } from '../lib/filters';
  import { PERCENTILE_MIN_GAMES } from '../lib/metrics';
  import { mergeQuery, parseQuery } from '../lib/url-state';
  import DataTable from './DataTable.svelte';
  import EmptyState from './EmptyState.svelte';
  import ErrorState from './ErrorState.svelte';
  import FilterBar from './FilterBar.svelte';
  import LoadingState from './LoadingState.svelte';
  import PercentileBars from './PercentileBars.svelte';
  import PlayerPicker from './PlayerPicker.svelte';

  interface Props {
    dimensions: ScopeDimensions;
    directory: CompareDirectory;
    /** Hero names by hero id. */
    heroNames: Record<string, string>;
    /** Exported portrait paths by hero id (`hero.portrait`); a hero without one shows initials. */
    heroPortraits?: Record<string, string | null>;
    /** URL of facts/player_match.json. */
    factsUrl: string;
    /** URL of search/index.json (player picker). */
    indexUrl: string;
    /** Unique per page: element ids derive from it. */
    id?: string;
    /** Gallery only: facts to use without fetching, fixed players and pool, a pinned state. */
    facts?: FactsPlayerMatch;
    ids?: { a: number; b: number };
    minGames?: number;
    pinned?: 'loading' | 'error';
  }
  let { dimensions, directory, heroNames, heroPortraits = {}, factsUrl, indexUrl, id = 'compare', facts: givenFacts, ids: givenIds, minGames: givenMin, pinned }: Props = $props();

  // svelte-ignore state_referenced_locally
  const gallery = givenIds !== undefined;
  // svelte-ignore state_referenced_locally
  const filters = compareFilterDefs(playerFilterDefs(dimensions, PERCENTILE_MIN_GAMES));
  const schema = schemaFromFilters(filters);

  // svelte-ignore state_referenced_locally
  let query = $state(playerQuery(givenMin ? { min: String(givenMin) } : {}, PERCENTILE_MIN_GAMES));
  // svelte-ignore state_referenced_locally
  let ids = $state(givenIds ?? { a: 0, b: 0 });
  // svelte-ignore state_referenced_locally
  let facts = $state<FactsPlayerMatch | null>(givenFacts ?? null);
  // svelte-ignore state_referenced_locally
  let status = $state<'ready' | 'loading' | 'error'>(pinned ?? (givenFacts ? 'ready' : 'loading'));
  let failure = $state('');
  /** The URL's players are known: before that, a shared comparison must not say "Choose two players". */
  let urlRead = $state(false);
  /** Nobody is picked yet: the prompt needs no facts, so it does not wait for them. */
  const nobodyPicked = $derived(urlRead && !pinned && !ids.a && !ids.b);

  const view = $derived(
    facts === null ? null : comparePlayers(facts, query.filter, ids, directory, heroNames, query.minGames, heroPortraits),
  );
  /** The slot's player as a list of zero or one, so markup can bind it without a cast. */
  const readySide = (v: CompareView | null, slot: CompareSlot) => {
    const side = v?.[slot];
    return side?.status === 'ready' ? [side] : [];
  };
  /** Names, or "Name (account id)" for both when two accounts share a handle. */
  const labels = $derived(view === null ? { a: '', b: '' } : compareLabels(view));
  const nameOf = (side: CompareSide | undefined): string | null => (side?.status === 'ready' ? labels[side.slot] : null);
  const ready = $derived(view !== null && view.a.status === 'ready' && view.b.status === 'ready' ? { a: view.a, b: view.b } : null);
  const note = $derived(
    view === null
      ? ''
      : `Percentiles need ${view.minGames}+ games`,
  );

  let requested = false;
  /** Loads the facts (about 240 KB gzipped) once: for players in the URL, or when a picker gets focus. */
  async function ensureFacts() {
    if (requested || facts !== null || pinned) return;
    requested = true;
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
    if (gallery) return;
    query = playerQuery(parseQuery(window.location.search, schema), PERCENTILE_MIN_GAMES);
    ids = parseQuery(window.location.search, COMPARE_PLAYER_SCHEMA);
    urlRead = true;
    if (ids.a || ids.b) void ensureFacts();
  }

  function setPlayer(slot: CompareSlot, accountId: number) {
    ids = { ...ids, [slot]: accountId };
    if (gallery) return;
    void ensureFacts();
    const search = mergeQuery(window.location.search, ids, COMPARE_PLAYER_SCHEMA);
    window.history.replaceState(window.history.state, '', `${window.location.pathname}${search}${window.location.hash}`);
  }

  onMount(() => {
    readUrl();
    if (gallery) {
      void ensureFacts();
      return;
    }
    window.addEventListener(FILTER_EVENT, readUrl);
    window.addEventListener('popstate', readUrl);
    return () => {
      window.removeEventListener(FILTER_EVENT, readUrl);
      window.removeEventListener('popstate', readUrl);
    };
  });

  const SLOTS: CompareSlot[] = ['a', 'b'];
  const SLOT_LABEL: Record<CompareSlot, string> = { a: 'Player A', b: 'Player B' };
</script>

<div class="compare">
  {#if !gallery}<FilterBar {filters} label="Comparison scope" howTo="percentile" primary={['min', 'event']} />{/if}

  <div class="pickers" onfocusin={() => void ensureFacts()}>
    {#each SLOTS as slot (slot)}
      <div class="slot" data-slot={slot}>
        <PlayerPicker
          id="{id}-pick-{slot}"
          label={SLOT_LABEL[slot]}
          {indexUrl}
          selected={nameOf(view?.[slot]) ?? (ids[slot] ? String(ids[slot]) : null)}
          onpick={(accountId) => setPlayer(slot, accountId)}
          onclear={() => setPlayer(slot, 0)}
        />
        {#each readySide(view, slot) as side (side.slot)}
          <p class="who">
            <a href={comparePlayerHref(side.accountId)}>{labels[side.slot]}</a>
            <span class="muted">
              ·
              {#if side.currentTeam}<a href={compareTeamHref(side.currentTeam.team_id)}>{side.currentTeam.name}</a>{:else}No current team{/if}
              · <span class="num" data-testid="{id}-games-{slot}">{side.summary.games}</span>
              {side.summary.games === 1 ? 'game' : 'games'} in scope
            </span>
          </p>
        {/each}
      </div>
    {/each}
  </div>

  {#if status === 'loading' && nobodyPicked}
    <EmptyState title="Choose two players" message="Search two players above." />
  {:else if status === 'loading'}
    <LoadingState variant="table" rows={8} label="Loading player facts" />
  {:else if status === 'error'}
    <ErrorState detail={failure || `GET ${factsUrl} failed`} />
  {:else if view !== null}
    {#each SLOTS as slot (slot)}
      {@const side = view[slot]}
      {#if side.status === 'unknown'}
        <EmptyState
          title="No player with account id {side.accountId}"
          message="{SLOT_LABEL[slot]} is not in the data. Pick a player with the search above."
        />
      {/if}
    {/each}
    {#if ready}
      {@const { a, b } = ready}
      <section class="block" aria-labelledby="{id}-h-stats">
        <h2 id="{id}-h-stats">Side by side</h2>
        <DataTable
          id="{id}-stats"
          caption="{labels.a} vs {labels.b}"
          {note}
          columns={compareColumns(labels.a, labels.b, { a: comparePlayerHref(a.accountId), b: comparePlayerHref(b.accountId) })}
          rows={compareRows(a.summary, b.summary)}
          pageSize={0}
          maxHeight="none"
        />
      </section>

      <section class="block" aria-labelledby="{id}-h-pct">
        <h2 id="{id}-h-pct">Percentiles</h2>
        <p class="muted small" data-testid="{id}-pct-note">{percentileExplanation(view.minGames)}</p>
        <div class="pct-grid" data-testid="{id}-percentiles">
          {#each COMPARE_METRICS as metric (metric.key)}
            <PercentileBars
              label={metric.label}
              hint={metric.lowerIsBetter ? 'fewer is better' : undefined}
              entries={[
                { name: labels.a, slot: 'a', view: a.percentiles[metric.key] },
                { name: labels.b, slot: 'b', view: b.percentiles[metric.key] },
              ]}
            />
          {/each}
        </div>
      </section>

      <section class="block" aria-labelledby="{id}-h-heroes">
        <h2 id="{id}-h-heroes">Hero pools</h2>
        <div class="pools">
          {#each [a, b] as side (side.slot)}
            <DataTable
              id="{id}-heroes-{side.slot}"
              caption="{labels[side.slot]}: hero pool"
              captionLead={{ text: labels[side.slot], href: comparePlayerHref(side.accountId) }}
              columns={HERO_POOL_COMPARE_COLUMNS}
              rows={side.heroes}
              initialSort={{ key: 'games', direction: 'descending' }}
              pageSize={10}
              emptyTitle="No heroes in this scope"
              emptyMessage="This player has no game in the scope; clear a filter to widen it."
            />
          {/each}
        </div>
      </section>
    {:else if view.a.status === 'empty' || view.b.status === 'empty'}
      <EmptyState
        title={view.a.status === 'empty' && view.b.status === 'empty' ? 'Choose two players' : 'Choose a second player'}
        message="Search two players above."
      />
    {/if}
  {/if}
</div>

<style>
  .compare {
    display: flex;
    flex-direction: column;
    gap: var(--space-6);
  }
  .pickers {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr));
    gap: var(--space-4);
  }
  .slot {
    display: flex;
    flex-direction: column;
    gap: var(--space-2);
    padding: var(--space-3);
    border: 1px solid var(--border);
    border-top: 2px solid var(--accent);
    border-radius: var(--radius-md);
    background: var(--surface-1);
    box-shadow: var(--lit-edge);
  }
  .slot[data-slot='b'] {
    border-top-color: var(--text);
  }
  .who {
    margin: 0;
    font-size: var(--text-sm);
  }
  .block {
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
  }
  h2 {
    margin: 0;
  }
  .small {
    margin: 0;
    font-size: var(--text-sm);
  }
  .pct-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 300px), 1fr));
    gap: var(--space-3);
  }
  .pools {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 640px), 1fr));
    gap: var(--space-4);
  }
</style>
