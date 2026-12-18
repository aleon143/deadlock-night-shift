<script lang="ts">
  /**
   * Player picker for the comparison page: an ARIA 1.2 combobox over the players of the search
   * index (same index and matching as the global search). Arrow keys move through suggestions,
   * Enter or a click picks one, Escape closes the list. Picking calls `onpick`; the page decides
   * what to do with it (write the URL). The current choice is shown with a Clear button.
   * Players sharing a handle are suggested as "Name (account id)" so they can be told apart.
   */
  import { buildSearch, disambiguateNames, loadEntries, type SearchEntry, type SearchHit } from '../lib/search-index';

  interface Props {
    /** Visible label, e.g. "Player A". */
    label: string;
    /** URL of search/index.json. */
    indexUrl: string;
    /** Name of the chosen player, if any. */
    selected?: string | null;
    onpick?: (accountId: number) => void;
    onclear?: () => void;
    /** Unique per page: element ids derive from it. */
    id: string;
    /** Gallery only: entries to search without fetching, a pinned state, a starting query. */
    entries?: SearchEntry[];
    pinned?: 'loading' | 'error';
    initialQuery?: string;
  }
  let { label, indexUrl, selected = null, onpick, onclear, id, entries, pinned, initialQuery = '' }: Props = $props();

  const playersOf = (list: readonly SearchEntry[]) => list.filter((e) => e.kind === 'player');
  const playersOnly = (list: readonly SearchEntry[]) => buildSearch(playersOf(list));

  // svelte-ignore state_referenced_locally
  let query = $state(initialQuery);
  // svelte-ignore state_referenced_locally
  let status = $state<'idle' | 'loading' | 'ready' | 'error'>(pinned ?? (entries ? 'ready' : 'idle'));
  // svelte-ignore state_referenced_locally
  let search = $state<((q: string, limit?: number) => SearchHit[]) | null>(entries ? playersOnly(entries) : null);
  // svelte-ignore state_referenced_locally
  let labels = $state<Map<string, string>>(entries ? disambiguateNames(playersOf(entries)) : new Map());
  // svelte-ignore state_referenced_locally
  let open = $state(initialQuery !== '' || pinned !== undefined);
  let active = $state(-1);

  const hits = $derived(search && query.trim() ? search(query, 8) : []);
  const listId = $derived(`${id}-list`);
  const optionId = (i: number) => `${id}-opt-${i}`;
  const expanded = $derived(open && query.trim() !== '');
  const message = $derived(
    status === 'loading'
      ? 'Loading players…'
      : status === 'error'
        ? 'Player search is unavailable: the index failed to load.'
        : hits.length === 0
          ? 'No player matches.'
          : `${hits.length} player${hits.length === 1 ? '' : 's'}; use the arrow keys to choose.`,
  );

  async function ensureIndex() {
    if (search || pinned || status === 'loading') return;
    status = 'loading';
    try {
      const loaded = await loadEntries(indexUrl);
      search = playersOnly(loaded);
      labels = disambiguateNames(playersOf(loaded));
      status = 'ready';
    } catch {
      status = 'error';
    }
  }

  function pick(hit: SearchHit) {
    query = '';
    open = false;
    active = -1;
    onpick?.(Number(hit.entry.id));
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
      event.preventDefault();
      const hit = expanded ? (hits[active] ?? (hits.length === 1 ? hits[0] : undefined)) : undefined;
      if (hit) pick(hit);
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

<div class="picker" onfocusout={onBlur}>
  <label for={id}>{label}</label>
  <p class="current" id="{id}-current">
    {#if selected}
      <span class="name">{selected}</span>
      {#if onclear}<button type="button" class="btn clear" onclick={() => onclear?.()} aria-label="Clear {label}">Clear</button>{/if}
    {:else}
      <span class="muted">No player chosen</span>
    {/if}
  </p>
  <div class="field">
    <input
      {id}
      type="search"
      placeholder={selected ? 'Search another player' : 'Search a player by handle or id'}
      autocomplete="off"
      role="combobox"
      aria-autocomplete="list"
      aria-expanded={expanded}
      aria-controls={listId}
      aria-activedescendant={expanded && active >= 0 ? optionId(active) : undefined}
      aria-describedby="{id}-current {id}-status"
      value={query}
      onfocus={ensureIndex}
      oninput={onInput}
      onkeydown={onKeydown}
    />
    <p id="{id}-status" class="visually-hidden" aria-live="polite">{expanded ? message : ''}</p>
    <div class="popover" hidden={!expanded}>
      <ul id={listId} role="listbox" aria-label="{label} suggestions">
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
            onclick={() => pick(hit)}
          >
            <span class="name">{labels.get(hit.entry.id) ?? hit.entry.name}</span>
            {#if hit.via}<span class="meta">also known as {hit.via}</span>
            {:else if hit.entry.detail}<span class="meta">{hit.entry.detail}</span>{/if}
          </li>
        {/each}
      </ul>
      {#if hits.length === 0}<p class="note" class:error={status === 'error'}>{message}</p>{/if}
    </div>
  </div>
</div>

<style>
  .picker {
    display: flex;
    flex-direction: column;
    gap: var(--space-1);
    min-width: 0;
  }
  label {
    font-size: var(--text-xs);
    font-weight: 600;
    letter-spacing: var(--tracking-label);
    text-transform: uppercase;
    color: var(--text-muted);
  }
  .current {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    min-height: var(--control-height);
    margin: 0;
    font-size: var(--text-md);
  }
  .current .name {
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .clear {
    margin-left: auto;
  }
  .field {
    position: relative;
  }
  input {
    width: 100%;
    height: var(--control-height);
    padding: 0 var(--space-3);
    background: var(--surface-2);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-md);
    font-size: var(--text-sm);
  }
  input::placeholder {
    color: var(--text-muted);
  }
  input:focus-visible {
    box-shadow: var(--focus-ring);
  }
  .popover {
    position: absolute;
    top: calc(100% + var(--space-1));
    left: 0;
    z-index: var(--z-popover);
    width: 100%;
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
  li {
    display: flex;
    flex-direction: column;
    padding: var(--space-2) var(--space-3);
    border-radius: var(--radius-sm);
    cursor: pointer;
  }
  li.active,
  li:hover {
    background: var(--accent-tint);
    box-shadow: inset 2px 0 0 var(--accent);
  }
  li .name {
    font-size: var(--text-sm);
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .meta {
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
</style>
