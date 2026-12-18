<script lang="ts">
  /**
   * The shell's global search (F12): an ARIA 1.2 combobox over the search index. The index is
   * fetched on first focus. Arrow keys move through the suggestions, Enter opens the active one
   * (or, with none active, submits to the /search/ results page, which is also the no-JS path),
   * Escape closes the list.
   */
  import { buildSearch, KIND_LABEL, loadEntries, type SearchEntry, type SearchHit } from '../lib/search-index';

  interface Props {
    /** URL of search/index.json. */
    indexUrl: string;
    /** The /search/ results page (form action). */
    action: string;
    /** Unique per page: element ids derive from it. */
    id?: string;
    /** Gallery only: entries to search without fetching, a pinned state, a starting query. */
    entries?: SearchEntry[];
    pinned?: 'loading' | 'error';
    initialQuery?: string;
  }
  let { indexUrl, action, id = 'global-search', entries, pinned, initialQuery = '' }: Props = $props();

  // svelte-ignore state_referenced_locally
  let query = $state(initialQuery);
  // svelte-ignore state_referenced_locally
  let status = $state<'idle' | 'loading' | 'ready' | 'error'>(pinned ?? (entries ? 'ready' : 'idle'));
  // svelte-ignore state_referenced_locally
  let search = $state<((q: string, limit?: number) => SearchHit[]) | null>(entries ? buildSearch(entries) : null);
  // svelte-ignore state_referenced_locally
  let open = $state(initialQuery !== '' || pinned !== undefined);
  let active = $state(-1);

  const hits = $derived(search && query.trim() ? search(query, 8) : []);
  const listId = $derived(`${id}-list`);
  const optionId = (i: number) => `${id}-opt-${i}`;
  const expanded = $derived(open && query.trim() !== '');
  const message = $derived(
    status === 'loading'
      ? 'Loading the search index…'
      : status === 'error'
        ? 'Search is unavailable: the index failed to load.'
        : hits.length === 0
          ? 'No players, teams, heroes, events or matches match.'
          : `${hits.length} result${hits.length === 1 ? '' : 's'}; use the arrow keys to choose.`,
  );

  async function ensureIndex() {
    if (search || pinned || status === 'loading') return;
    status = 'loading';
    try {
      search = buildSearch(await loadEntries(indexUrl));
      status = 'ready';
    } catch {
      status = 'error';
    }
  }

  function onInput(event: Event & { currentTarget: HTMLInputElement }) {
    query = event.currentTarget.value;
    active = -1;
    open = true;
    void ensureIndex();
  }

  function onKeydown(event: KeyboardEvent) {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      if (!expanded || hits.length === 0) {
        open = true;
        return;
      }
      event.preventDefault();
      const step = event.key === 'ArrowDown' ? 1 : -1;
      active = (active + step + hits.length) % hits.length;
    } else if (event.key === 'Escape') {
      if (expanded) {
        event.preventDefault();
        open = false;
        active = -1;
      } else {
        query = '';
      }
    } else if (event.key === 'Enter') {
      const hit = expanded ? hits[active] : undefined;
      if (hit) {
        event.preventDefault();
        window.location.assign(hit.href);
      }
    }
  }

  function onBlur(event: FocusEvent & { currentTarget: HTMLElement }) {
    const next = event.relatedTarget as Node | null;
    if (!next || !event.currentTarget.contains(next)) {
      open = false;
      active = -1;
    }
  }
</script>

<form class="search" role="search" {action} method="get" onfocusout={onBlur}>
  <label for={id} class="visually-hidden">Search players, teams, heroes, events and match ids</label>
  <svg aria-hidden="true" viewBox="0 0 16 16" width="14" height="14"
    ><circle cx="7" cy="7" r="5" fill="none" stroke="currentColor" stroke-width="1.5"></circle><path
      d="m11 11 3.5 3.5"
      stroke="currentColor"
      stroke-width="1.5"
      stroke-linecap="round"
    ></path></svg
  >
  <input
    {id}
    name="q"
    type="search"
    placeholder="Search players, teams, match ids"
    autocomplete="off"
    role="combobox"
    aria-autocomplete="list"
    aria-expanded={expanded}
    aria-controls={listId}
    aria-activedescendant={expanded && active >= 0 ? optionId(active) : undefined}
    aria-describedby="{id}-status"
    value={query}
    onfocus={ensureIndex}
    oninput={onInput}
    onkeydown={onKeydown}
  />
  <p id="{id}-status" class="visually-hidden" aria-live="polite">{expanded ? message : ''}</p>
  <div class="popover" hidden={!expanded}>
    <ul id={listId} role="listbox" aria-label="Search suggestions">
      {#each hits as hit, i (hit.key)}
        <!-- Keyboard users choose with the arrow keys and Enter on the combobox input (ARIA
             combobox pattern), so the option itself only needs the pointer handler. -->
        <!-- svelte-ignore a11y_click_events_have_key_events -->
        <li
          id={optionId(i)}
          role="option"
          aria-selected={i === active}
          class:active={i === active}
          onmousedown={(e) => e.preventDefault()}
          onclick={() => window.location.assign(hit.href)}
        >
          <span class="row" data-href={hit.href}>
            <span class="kind">{KIND_LABEL[hit.entry.kind]}</span>
            <span class="name">{hit.entry.name}</span>
            {#if hit.via}<span class="meta">also known as {hit.via}</span>
            {:else if hit.entry.detail}<span class="meta">{hit.entry.detail}</span>{/if}
          </span>
        </li>
      {/each}
    </ul>
    {#if hits.length === 0}
      <p class="note" class:error={status === 'error'}>{message}</p>
    {:else}
      <p class="note">Enter opens the highlighted result · <button type="submit" class="all">See all results</button></p>
    {/if}
  </div>
</form>

<style>
  .search {
    position: relative;
    display: flex;
    align-items: center;
    width: 100%;
  }
  .search svg {
    position: absolute;
    left: 10px;
    color: var(--text-muted);
    pointer-events: none;
  }
  input {
    width: 100%;
    height: var(--control-height);
    padding: 0 var(--space-3) 0 32px;
    background: var(--surface-1);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-md);
    font-size: var(--text-sm);
  }
  input::placeholder {
    color: var(--text-muted);
  }
  .popover {
    position: absolute;
    top: calc(100% + var(--space-1));
    right: 0;
    z-index: var(--z-popover);
    width: max(100%, 360px);
    max-width: calc(100vw - var(--space-8));
    padding: var(--space-1);
    background: var(--surface-2);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-md);
    box-shadow: 0 8px 24px rgb(0 0 0 / 0.45);
  }
  .popover[hidden] {
    display: none;
  }
  ul {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .row {
    display: grid;
    grid-template-columns: 56px 1fr;
    gap: 0 var(--space-2);
    padding: var(--space-2) var(--space-3);
    border-radius: var(--radius-sm);
    color: var(--text);
    text-decoration: none;
  }
  li {
    cursor: pointer;
  }
  li.active .row,
  li:hover .row {
    background: var(--accent-tint);
    box-shadow: inset 2px 0 0 var(--accent);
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
  .name {
    font-size: var(--text-sm);
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .meta {
    grid-column: 2;
    font-size: var(--text-xs);
    color: var(--text-muted);
  }
  .note {
    margin: 0;
    padding: var(--space-2) var(--space-3);
    font-size: var(--text-xs);
    color: var(--text-muted);
  }
  .note.error {
    color: var(--negative);
  }
  .all {
    padding: 0;
    background: none;
    border: 0;
    color: var(--accent);
    font: inherit;
    text-decoration: underline;
    cursor: pointer;
  }
</style>
