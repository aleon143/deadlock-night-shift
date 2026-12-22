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
    /** Keys always on screen; on phones the others open with "More filters". Default: all of them. */
    primary?: readonly string[];
  }
  let { filters, label = 'Filters', howTo, hidden = [], primary }: Props = $props();

  // svelte-ignore state_referenced_locally
  const schema = schemaFromFilters(filters);
  let values = $state<Record<string, string | number>>(defaults(schema));
  let expanded = $state(false);
  const uid = $props.id();

  const active = $derived(
    filters
      .map((f) => ({ f, value: String(values[f.key]) }))
      .filter(({ f, value }) => value !== (f.options[0]?.value ?? '')),
  );

  const shown = $derived(filters.filter((f) => !hidden.includes(f.key)));
  /** "More filters" comes right before the controls it opens, so Tab reaches them next. */
  const lastPrimary = $derived(primary === undefined ? -1 : shown.findLastIndex((f) => primary.includes(f.key)));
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
    values = parseQuery(window.location.search, schema);
  }

  function writeUrl() {
    const search = mergeQuery(window.location.search, values, schema);
    const url = `${window.location.pathname}${search}${window.location.hash}`;
    window.history.replaceState(window.history.state, '', url);
    window.dispatchEvent(new CustomEvent(FILTER_EVENT, { detail: { ...values } }));
  }

  function set(key: string, value: string) {
    values = { ...values, [key]: value };
    writeUrl();
  }

  function reset() {
    values = defaults(schema);
    writeUrl();
  }

  function optionLabel(f: FilterDef, value: string): string {
    return f.options.find((o) => o.value === value)?.label ?? value;
  }

  onMount(() => {
    readUrl();
    window.dispatchEvent(new CustomEvent(FILTER_EVENT, { detail: { ...values } }));
    const onPop = () => readUrl();
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  });
</script>

<form class="bar" role="search" aria-label={label} onsubmit={(e) => e.preventDefault()}>
  <div class="fields" class:folded={primary !== undefined && !expanded}>
    {#each shown as f, i (f.key)}
      <div class="field" class:extra={primary !== undefined && !primary.includes(f.key)}>
        <label for="{uid}-{f.key}">{f.label}</label>
        <span class="select-wrap" class:set={String(values[f.key]) !== f.options[0]?.value}>
          <select
            id="{uid}-{f.key}"
            name={f.key}
            value={String(values[f.key])}
            onchange={(e) => set(f.key, e.currentTarget.value)}
          >
            {#each groups(f) as g, gi (gi)}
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
      {#if i === lastPrimary}
        <button type="button" class="btn more" aria-expanded={expanded} onclick={() => (expanded = !expanded)}>{expanded ? 'Fewer filters' : 'More filters'}</button>
      {/if}
    {/each}
    <div class="tail">
      {#if howTo}<a class="how" href={`${href('glossary/')}#${howTo}`}>How it's counted</a>{/if}
      <button type="button" class="btn reset" onclick={reset} disabled={active.length === 0}>Reset</button>
    </div>
  </div>
  <p class="summary" class:empty={pills.length === 0} aria-live="polite">
    {#if pills.length > 0}
      <span class="muted">Scope:</span>
      {#each pills as { f, value } (f.key)}
        <span class="pill"><span class="muted">{f.label}</span> {optionLabel(f, value)}</span>
      {/each}
    {/if}
  </p>
</form>

<style>
  .bar {
    position: relative;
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
    min-width: 128px;
    /* A long option (a patch name) must not widen its box and push the others to a new line. */
    max-width: 190px;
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
  /* The link and Reset share the last line of filters instead of taking two of their own. */
  .tail {
    display: flex;
    align-items: center;
    gap: var(--space-4);
    margin-left: auto;
    font-size: var(--text-xs);
  }
  .more {
    display: none;
  }
  @media (max-width: 640px) {
    .more {
      display: inline-flex;
    }
    .folded .extra {
      display: none;
    }
    /* Two filters a row. */
    .field {
      flex: 1 1 calc(50% - var(--space-3));
      max-width: none;
    }
  }
  .summary {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2);
    min-height: 22px;
    font-size: var(--text-xs);
  }
  /* Takes no line while empty, but stays rendered: a live region that appears together with its
     first text is often not announced. */
  .summary.empty {
    position: absolute;
    width: 1px;
    height: 1px;
    min-height: 0;
    overflow: hidden;
  }
  .pill {
    padding: 2px var(--space-2);
    border: 1px solid rgb(110 231 224 / 0.35);
    border-radius: var(--radius-sm);
    background: var(--accent-tint);
    color: var(--text);
  }
</style>
