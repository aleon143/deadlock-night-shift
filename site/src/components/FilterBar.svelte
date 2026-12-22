<script lang="ts">
  import { onMount } from 'svelte';
  import { FILTER_EVENT, schemaFromFilters, type FilterDef } from '../lib/filters';
  import { href } from '../lib/nav';
  import { defaults, mergeQuery, parseQuery } from '../lib/url-state';

  interface Props {
    filters: FilterDef[];
    /** Accessible name, e.g. "Match filters". */
    label?: string;
    /** Glossary entry (`metric_id`) behind the "How it's counted" link at the end of the scope line. */
    howTo?: string;
    /** Keys that do not apply to the current view: no control and no scope pill, value kept. */
    hidden?: readonly string[];
  }
  let { filters, label = 'Filters', howTo, hidden = [] }: Props = $props();

  // svelte-ignore state_referenced_locally
  const schema = schemaFromFilters(filters);
  let state = $state<Record<string, string | number>>(defaults(schema));
  const uid = $props.id();

  const active = $derived(
    filters
      .map((f) => ({ f, value: String(state[f.key]) }))
      .filter(({ f, value }) => value !== (f.options[0]?.value ?? '')),
  );

  const shown = $derived(filters.filter((f) => !hidden.includes(f.key)));
  const pills = $derived(active.filter(({ f }) => !hidden.includes(f.key)));

  /** Options in order, split where the group changes; ungrouped filters give one plain run. */
  function groups(f: FilterDef): { label: string | undefined; options: FilterDef['options'] }[] {
    const out: { label: string | undefined; options: FilterDef['options'] }[] = [];
    for (const o of f.options) {
      const last = out[out.length - 1];
      if (last && last.label === o.group) last.options.push(o);
      else out.push({ label: o.group, options: [o] });
    }
    return out;
  }

  function readUrl() {
    state = parseQuery(window.location.search, schema);
  }

  function writeUrl() {
    const search = mergeQuery(window.location.search, state, schema);
    const url = `${window.location.pathname}${search}${window.location.hash}`;
    window.history.replaceState(window.history.state, '', url);
    window.dispatchEvent(new CustomEvent(FILTER_EVENT, { detail: { ...state } }));
  }

  function set(key: string, value: string) {
    state = { ...state, [key]: value };
    writeUrl();
  }

  function reset() {
    state = defaults(schema);
    writeUrl();
  }

  function optionLabel(f: FilterDef, value: string): string {
    return f.options.find((o) => o.value === value)?.label ?? value;
  }

  onMount(() => {
    readUrl();
    window.dispatchEvent(new CustomEvent(FILTER_EVENT, { detail: { ...state } }));
    const onPop = () => readUrl();
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  });
</script>

<form class="bar" role="search" aria-label={label} onsubmit={(e) => e.preventDefault()}>
  <div class="fields">
    {#each shown as f (f.key)}
      <div class="field">
        <label for="{uid}-{f.key}">{f.label}</label>
        <span class="select-wrap" class:set={String(state[f.key]) !== f.options[0]?.value}>
          <select
            id="{uid}-{f.key}"
            name={f.key}
            value={String(state[f.key])}
            onchange={(e) => set(f.key, e.currentTarget.value)}
          >
            {#each groups(f) as g, i (i)}
              {#if g.label}
                <optgroup label={g.label}>
                  {#each g.options as o (o.value)}<option value={o.value}>{o.label}</option>{/each}
                </optgroup>
              {:else}
                {#each g.options as o (o.value)}<option value={o.value}>{o.label}</option>{/each}
              {/if}
            {/each}
          </select>
          <svg aria-hidden="true" viewBox="0 0 10 6" width="10" height="6"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.4" /></svg>
        </span>
      </div>
    {/each}
    <button type="button" class="btn reset" onclick={reset} disabled={active.length === 0}>Reset</button>
  </div>
  <p class="summary" aria-live="polite">
    {#if pills.length > 0}
      <span class="muted">Scope:</span>
      {#each pills as { f, value } (f.key)}
        <span class="pill"><span class="muted">{f.label}</span> {optionLabel(f, value)}</span>
      {/each}
    {/if}
    {#if howTo}<a class="how" href={`${href('glossary/')}#${howTo}`}>How it's counted</a>{/if}
  </p>
</form>

<style>
  .bar {
    display: flex;
    flex-direction: column;
    gap: var(--space-2);
    padding: var(--space-3);
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
    background: var(--surface-1);
    box-shadow: var(--lit-edge);
  }
  .fields {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    gap: var(--space-3);
  }
  .field {
    display: flex;
    flex-direction: column;
    gap: 4px;
    min-width: 140px;
  }
  label {
    font-size: var(--text-xs);
    font-weight: 600;
    letter-spacing: var(--tracking-label);
    text-transform: uppercase;
    color: var(--text-muted);
  }
  .select-wrap {
    position: relative;
    display: flex;
    align-items: center;
  }
  select {
    appearance: none;
    width: 100%;
    height: var(--control-height);
    padding: 0 28px 0 var(--space-3);
    background: var(--surface-2);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-md);
    color: var(--text);
    font-size: var(--text-sm);
    transition: border-color var(--duration-fast) var(--ease-out);
  }
  select:hover {
    border-color: var(--text-muted);
  }
  .set select {
    border-color: var(--accent);
  }
  select:focus-visible {
    box-shadow: var(--focus-ring);
  }
  option {
    background: var(--surface-3);
    color: var(--text);
  }
  .select-wrap svg {
    position: absolute;
    right: 10px;
    color: var(--text-muted);
    pointer-events: none;
  }
  .reset {
    margin-left: auto;
  }
  .summary {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2);
    min-height: 22px;
    font-size: var(--text-xs);
  }
  .how {
    margin-left: auto;
  }
  .pill {
    padding: 2px var(--space-2);
    border: 1px solid rgb(110 231 224 / 0.35);
    border-radius: var(--radius-sm);
    background: var(--accent-tint);
    color: var(--text);
  }
</style>
