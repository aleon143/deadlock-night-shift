<script lang="ts">
  import type { Snippet } from 'svelte';

  export interface LegendItem {
    label: string;
    /** CSS colour or var(), e.g. "var(--amber)". */
    color: string;
    shape?: 'square' | 'diamond' | 'circle' | 'line';
  }
  export interface FrameTable {
    columns: { key: string; label: string; align?: 'start' | 'end' }[];
    /** A cell is text, or text with a link. */
    rows: Record<string, string | { text: string; href: string }>[];
  }

  interface Props {
    title: string;
    /** One-sentence text summary of what the chart shows (also its accessible description). */
    summary: string;
    legend?: LegendItem[];
    /** The same data as a table: the text alternative behind "Show as table". */
    table: FrameTable;
    /** Source / sample-size line under the chart. */
    footnote?: string;
    children?: Snippet;
  }
  let { title, summary, legend = [], table, footnote, children }: Props = $props();
  let asTable = $state(false);
  const uid = $props.id();
</script>

<figure class="frame card" aria-labelledby="{uid}-title" aria-describedby="{uid}-summary">
  <header class="head">
    <div>
      <h3 class="title" id="{uid}-title">{title}</h3>
      <p class="summary" id="{uid}-summary">{summary}</p>
    </div>
    <button
      type="button"
      class="btn toggle"
      aria-pressed={asTable}
      aria-controls="{uid}-body"
      onclick={() => (asTable = !asTable)}
    >
      <svg aria-hidden="true" viewBox="0 0 14 12" width="14" height="12">
        {#if asTable}
          <path d="M1 10 5 5l3 3 5-6" fill="none" stroke="currentColor" stroke-width="1.4" />
        {:else}
          <path d="M1 1.5h12M1 6h12M1 10.5h12M5 1v10" fill="none" stroke="currentColor" stroke-width="1.2" />
        {/if}
      </svg>
      {asTable ? 'Show as chart' : 'Show as table'}
    </button>
  </header>
  {#if legend.length > 0 && !asTable}
    <ul class="legend" aria-label="Legend">
      {#each legend as item (item.label)}
        <li><span class="key {item.shape ?? 'square'}" style:--c={item.color} aria-hidden="true"></span>{item.label}</li>
      {/each}
    </ul>
  {/if}
  <div class="body" id="{uid}-body">
    {#if asTable}
      <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
      <div class="table-wrap" tabindex="0" role="region" aria-label="{title}, data table">
        <table>
          <caption class="visually-hidden">{title}</caption>
          <thead>
            <tr>
              {#each table.columns as c (c.key)}
                <th scope="col" class:r={c.align === 'end'}>{c.label}</th>
              {/each}
            </tr>
          </thead>
          <tbody>
            {#each table.rows as row, i (i)}
              <tr>
                {#each table.columns as c (c.key)}
                  {@const cell = row[c.key] ?? '—'}
                  <td class:r={c.align === 'end'}>{#if typeof cell === 'string'}{cell}{:else}<a href={cell.href}>{cell.text}</a>{/if}</td>
                {/each}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {/if}
    <!-- Kept mounted while the table shows: charts draw imperatively into their host once. -->
    <div class="chart" aria-hidden="true" hidden={asTable}>{#if children}{@render children()}{/if}</div>
  </div>
  {#if footnote}<figcaption class="foot">{footnote}</figcaption>{/if}
</figure>

<style>
  .frame {
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
    padding: var(--space-4);
    min-width: 0;
  }
  .head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: var(--space-4);
  }
  .title {
    font-size: var(--text-sm);
    font-weight: 600;
  }
  .summary {
    margin-top: 2px;
    max-width: 72ch;
    font-size: var(--text-xs);
    color: var(--text-muted);
  }
  .toggle {
    flex: none;
    height: 28px;
    font-size: var(--text-xs);
  }
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1) var(--space-4);
    padding: 0;
    list-style: none;
    font-size: var(--text-xs);
    color: var(--text-muted);
  }
  .legend li {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .key {
    width: 10px;
    height: 10px;
    background: var(--c);
  }
  .key.diamond {
    width: 8px;
    height: 8px;
    transform: rotate(45deg);
  }
  .key.circle {
    border-radius: 50%;
  }
  .key.line {
    width: 14px;
    height: 2px;
  }
  .chart {
    min-height: 240px;
  }
  .chart[hidden] {
    display: none;
  }
  .table-wrap {
    max-height: 320px;
    overflow: auto;
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
  }
  table {
    width: 100%;
    font-size: var(--text-sm);
  }
  th,
  td {
    height: 32px;
    padding: 0 var(--space-3);
    border-bottom: 1px solid var(--border);
    text-align: start;
    white-space: nowrap;
  }
  th {
    position: sticky;
    top: 0;
    background: var(--surface-2);
    font-size: var(--text-xs);
    font-weight: 600;
    letter-spacing: var(--tracking-label);
    text-transform: uppercase;
    color: var(--text-muted);
  }
  .r {
    text-align: end;
  }
  .foot {
    font-size: var(--text-xs);
    color: var(--text-muted);
  }
</style>
