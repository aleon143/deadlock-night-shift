<script lang="ts">
  import type { Cell, CellKind, Column, RichCell, TableRow } from '../lib/table-types';
  import { nextSort, sortRows, type SortState } from '../lib/sort';
  import { pageInfo, pageItems, pagerItems } from '../lib/paginate';
  import {
    DASH,
    formatDecimal,
    formatDuration,
    formatInt,
    formatPercent,
    formatSigned,
    formatSouls,
  } from '../lib/format';
  import { splitVisible } from '../lib/disclosure';
  import { barWidth, cellNumber, columnMaxima } from '../lib/table-bars';
  import EmptyState from './EmptyState.svelte';
  import RegionChip from './RegionChip.svelte';
  import FinalBadge from './FinalBadge.svelte';

  interface Props {
    /** Accessible name of the table; visible unless `hideCaption`. */
    caption: string;
    /** Links the start of the caption (a name) to its page; `caption` must begin with `text`. */
    captionLead?: { text: string; href: string };
    columns: Column[];
    rows: TableRow[];
    initialSort?: SortState | null;
    /** Rows per page; 0 disables pagination. */
    pageSize?: number;
    hideCaption?: boolean;
    /** Caption heading level. 2: the table is the page's one list, so its caption repeats the page
        title; it stays for screen readers and is not drawn. */
    captionLevel?: 2 | 3;
    /** Phones: a first column as narrow as its content and team names that wrap, so two teams fit. */
    tightOnPhone?: boolean;
    emptyTitle?: string;
    emptyMessage?: string;
    /** Scroll container height so the header can stick (CSS length). */
    maxHeight?: string;
    /** The page's main list: no scroll box of its own. It scrolls with the page, and on wide screens
        its column headings stay under the site header. */
    withPage?: boolean;
    /** Extra line under the caption, e.g. sample size and threshold; shown even with `hideCaption`. */
    note?: string;
    id?: string;
    /**
     * When set, the table returns to page 1 only when this value changes, not whenever `rows`
     * is a new array: an explorer that swaps in a larger copy of the same list keeps the page.
     */
    resetKey?: string;
    /**
     * Bar maxima by column key, from the caller's unfiltered rows, so filtering never changes
     * the scale (spec: bars measure against the rows before filtering). Columns left out fall
     * back to the max over `rows`.
     */
    barMax?: Record<string, number>;
  }

  let {
    caption,
    captionLead,
    columns,
    rows,
    initialSort = null,
    pageSize = 25,
    hideCaption = false,
    captionLevel = 3,
    tightOnPhone = false,
    emptyTitle = 'No rows',
    emptyMessage = 'Nothing matches the current filters.',
    maxHeight = '70vh',
    withPage = false,
    note,
    id = 'table',
    resetKey,
    barMax,
  }: Props = $props();

  // Initial values only: later changes come from user interaction.
  // svelte-ignore state_referenced_locally
  let sort = $state<SortState | null>(initialSort);
  let page = $state(1);
  let moreColumns = $state(false);
  let announcement = $state('');
  /** False for a page's main list on wide screens, where it has no scroll box to focus. */
  let scrolls = $state(true);
  $effect(() => {
    if (!withPage) return;
    const wide = window.matchMedia('(min-width: 1280px)');
    const read = () => (scrolls = !wide.matches);
    read();
    wide.addEventListener('change', read);
    return () => wide.removeEventListener('change', read);
  });

  const sorted = $derived(sortRows(rows, sort));
  const info = $derived(pageInfo(sorted.length, page, pageSize));
  const pages = $derived(info.pages);
  const visible = $derived(pageItems(sorted, info));
  const firstIndex = $derived(info.first);
  const lastIndex = $derived(info.last);

  // New rows (e.g. a filter changed) start again on the first page; with a reset key, only a
  // new key does.
  // svelte-ignore state_referenced_locally
  let seenRows: unknown = resetKey ?? rows;
  $effect.pre(() => {
    const key: unknown = resetKey ?? rows;
    if (key !== seenRows) {
      seenRows = key;
      page = 1;
    }
  });
  // Portrait rows are taller (portrait + ring); tables without portraits keep --row-height.
  const hasPortraits = $derived(
    rows.some((row) =>
      columns.some((c) => {
        const cell = row.cells[c.key];
        return cell !== null && typeof cell === 'object' && (cell.portrait !== undefined || (cell.items?.some((i) => i.portrait !== undefined) ?? false));
      }),
    ),
  );
  // A column with any team logo reserves the 24 px slot in every row, so names line up.
  const logoColumns = $derived(
    new Set(
      columns
        .filter((c) =>
          rows.some((row) => {
            const cell = row.cells[c.key];
            return cell !== null && typeof cell === 'object' && !!cell.logo;
          }),
        )
        .map((c) => c.key),
    ),
  );
  const hasLarge = $derived(columns.some((c) => c.portraitSize === 'lg'));
  // Bar maxima come from the full rows (before sorting and paging), so a bar means the same on
  // every page; a caller with filters passes `barMax` from its unfiltered rows.
  const maxima = $derived({ ...columnMaxima(rows, columns), ...barMax });
  const hasSecondary = $derived(columns.some((c) => c.priority === 'secondary'));

  function onSort(col: Column) {
    sort = nextSort(sort, col.key, col.defaultDirection ?? (isNumeric(col.kind) ? 'descending' : 'ascending'));
    page = 1;
    announcement = `Sorted by ${col.title ?? col.label}, ${sort.direction}`;
  }

  function isNumeric(kind: CellKind | undefined): boolean {
    return kind !== undefined && kind !== 'text' && kind !== 'entity';
  }

  function ariaSort(col: Column): 'ascending' | 'descending' | 'none' | undefined {
    if (!col.sortable) return undefined;
    return sort?.key === col.key ? sort.direction : 'none';
  }

  function align(col: Column): string {
    return col.align ?? (isNumeric(col.kind) ? 'end' : 'start');
  }

  function rich(cell: Cell | undefined): RichCell | null {
    return cell !== null && typeof cell === 'object' ? cell : null;
  }

  function formatCell(cell: Cell | undefined, kind: CellKind = 'text'): string {
    if (cell === null || cell === undefined) return DASH;
    if (typeof cell === 'object') return cell.text;
    if (typeof cell === 'string') return cell;
    switch (kind) {
      case 'int':
        return formatInt(cell);
      case 'dec1':
        return formatDecimal(cell, 1);
      case 'dec2':
        return formatDecimal(cell, 2);
      case 'pct':
        return formatPercent(cell);
      case 'duration':
        return formatDuration(cell);
      case 'souls':
        return formatSouls(cell);
      case 'signed':
        return formatSigned(cell);
      default:
        return String(cell);
    }
  }

  function signClass(cell: Cell | undefined, kind: CellKind | undefined): string {
    if (kind !== 'signed' || typeof cell !== 'number') return '';
    return cell > 0 ? 'pos' : cell < 0 ? 'neg' : '';
  }

  function goTo(p: number) {
    page = Math.max(1, Math.min(pages, p));
  }
  /** A hero pool shows this many heroes; the rest sit behind "+N more". */
  const POOL_VISIBLE = 5;
</script>

{#snippet poolItem(item: RichCell)}
  <li class="first">
    {#if item.portrait !== undefined}
      {@render portraitBox(item)}
    {/if}
    {#if item.href}<a class="entity" href={item.href}>{item.text}</a>{:else}<span>{item.text}</span>{/if}
    {#if item.sub}<span class="sub">{item.sub}</span>{/if}
  </li>
{/snippet}

{#snippet portraitBox(c: RichCell, lg = false)}
  <span class="portrait" class:lg style:--ring={c.hue ?? 'var(--hero-fallback)'} aria-hidden="true">
    {#if c.portrait}<img src={c.portrait} alt="" width={lg ? 40 : 32} height={lg ? 40 : 32} loading="lazy" />{:else}{c.text.slice(0, 2)}{/if}
  </span>
{/snippet}

{#snippet logoBox(c: RichCell)}
  {#if c.logo}
    <span class="logo" aria-hidden="true"><img src={c.logo} alt="" width="24" height="24" loading="lazy" /></span>
  {:else}
    <span class="logo-slot" aria-hidden="true"></span>
  {/if}
{/snippet}

<div class="dt" class:more={moreColumns} class:lg-rows={hasLarge} class:has-portraits={hasPortraits} class:tight={tightOnPhone}>
  {#if !hideCaption || note || hasSecondary}
    <div class="dt-top">
      <!-- A hidden caption hides only the title: the note carries thresholds and missing-data
           counts, so it always shows (Codex phase 4 r1). -->
      {#if !hideCaption || note}
        <div>
          {#if !hideCaption}<svelte:element this={`h${captionLevel}`} class={captionLevel === 2 ? 'visually-hidden' : 'dt-caption'} id="{id}-caption">{#if captionLead && caption.startsWith(captionLead.text)}<a class="entity" href={captionLead.href}>{captionLead.text}</a>{caption.slice(captionLead.text.length)}{:else}{caption}{/if}</svelte:element>{/if}
          {#if note}<p class="dt-note" id="{id}-note">{note}</p>{/if}
        </div>
      {/if}
      {#if hasSecondary}
        <button
          type="button"
          class="btn more-toggle"
          aria-pressed={moreColumns}
          aria-controls="{id}-scroll"
          onclick={() => (moreColumns = !moreColumns)}
        >
          {moreColumns ? 'Fewer columns' : 'More columns'}
        </button>
      {/if}
    </div>
  {/if}

  <!-- Focusable so a keyboard can scroll a table that overflows on a phone, even when it has
       no links or sort buttons (axe scrollable-region-focusable, phase 6 QA). -->
  <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
  <div class="scroll" class:with-page={withPage} id="{id}-scroll" style:max-height={withPage ? 'none' : maxHeight} tabindex={scrolls ? 0 : undefined} role={scrolls ? 'region' : undefined} aria-label={scrolls ? `${caption}, scrollable` : undefined}>
    <table aria-labelledby={hideCaption ? undefined : `${id}-caption`} aria-label={hideCaption ? caption : undefined} aria-describedby={note ? `${id}-note` : undefined}>
      <thead>
        <tr>
          {#each columns as col, ci (col.key)}
            <th
              scope="col"
              class="a-{align(col)}"
              class:sticky-col={ci === 0}
              class:secondary={col.priority === 'secondary'}
              class:sorted={sort?.key === col.key}
              aria-sort={ariaSort(col)}
            >
              {#if col.sortable}
                <button type="button" class="sort" onclick={() => onSort(col)} title={col.title}>
                  <span>{col.label}</span>
                  <svg class="sort-icon" aria-hidden="true" viewBox="0 0 8 12" width="8" height="12">
                    <path class="up" d="M4 1 7 5H1Z" />
                    <path class="down" d="M4 11 1 7h6Z" />
                  </svg>
                  {#if col.title && col.title !== col.label}<span class="visually-hidden">({col.title})</span>{/if}
                </button>
              {:else}
                <span class="th-label" title={col.title}>{#if col.href}<a class="entity" href={col.href}>{col.label}</a>{:else}{col.label}{/if}</span>
              {/if}
            </th>
          {/each}
        </tr>
      </thead>
      <tbody>
        {#if visible.length === 0}
          <tr class="empty-row">
            <td colspan={columns.length}>
              <EmptyState title={emptyTitle} message={emptyMessage} />
            </td>
          </tr>
        {:else}
          {#each visible as row (row.id)}
            <tr class="side-{row.side ?? 'none'}" class:hued={!!row.hue} class:final={row.highlight === 'final'} style:--row-hue={row.hue}>
              {#each columns as col, ci (col.key)}
                {@const cell = row.cells[col.key]}
                {@const r = rich(cell)}
                {#if ci === 0}
                  <th scope="row" class="sticky-col a-{align(col)}" class:out-won={r?.outcome === 'won'} class:out-lost={r?.outcome === 'lost'} class:out-team={r?.outcome !== undefined && col.kind === 'entity'}>
                    <span class="first">
                      {#if r?.portrait !== undefined}
                        {@render portraitBox(r, col.portraitSize === 'lg')}
                      {:else if logoColumns.has(col.key)}
                        {@render logoBox(r ?? { text: '' })}
                      {/if}
                      {#if r?.chips?.length}<span class="chips">{#each r.chips as chip (chip)}<RegionChip region={chip} />{/each}</span>{/if}
                      {#if r?.badge === 'final'}
                        <FinalBadge label="Final" />
                      {:else if r?.href}
                        <a class="entity" href={r.href} title={r.text}>{r.text}</a>
                      {:else}
                        <span title={formatCell(cell, col.kind)}>{formatCell(cell, col.kind)}</span>
                      {/if}
                      {#if r?.sub}<span class="sub">{r.sub}</span>{/if}
                      {#if row.highlight === 'final'}<span class="row-final"><FinalBadge label="Final" /></span>{/if}
                    </span>
                  </th>
                {:else}
                  <td
                    class="a-{align(col)} {signClass(cell, col.kind)}"
                    class:secondary={col.priority === 'secondary'}
                    class:out-won={r?.outcome === 'won'}
                    class:out-lost={r?.outcome === 'lost'}
                    class:out-team={r?.outcome !== undefined && col.kind === 'entity'}
                    class:missing={cell === null || cell === undefined}
                  >
                    {#if r?.items}
                      {@const pool = splitVisible(r.items, POOL_VISIBLE)}
                      <ul class="items">
                        {#each pool.shown as item, i (item.href ?? `${i}:${item.text}`)}
                          {@render poolItem(item)}
                        {/each}
                        {#if pool.rest.length > 0}
                          <li class="more">
                            <details class="pool-more">
                              <summary>+{pool.rest.length} more</summary>
                              <ul class="items">
                                {#each pool.rest as item, i (item.href ?? `${i}:${item.text}`)}
                                  {@render poolItem(item)}
                                {/each}
                              </ul>
                            </details>
                          </li>
                        {/if}
                      </ul>
                    {:else if r?.portrait !== undefined}
                      <span class="first">
                        {@render portraitBox(r, col.portraitSize === 'lg')}
                        {#if r.href}<a class="entity" href={r.href}>{r.text}</a>{:else}<span>{r.text}</span>{/if}
                      </span>
                    {:else if logoColumns.has(col.key)}
                      <span class="first">
                        {@render logoBox(r ?? { text: '' })}
                        {#if r?.href}<a class="entity" href={r.href}>{r.text}</a>{:else}<span>{r?.text ?? formatCell(cell, col.kind)}</span>{/if}
                      </span>
                    {:else if r?.badge === 'final'}
                      <FinalBadge label="Final" />
                    {:else if r?.href}
                      {#each r.chips ?? [] as chip (chip)}<RegionChip region={chip} />{/each}<a class="entity" href={r.href} aria-label={r.linkLabel}>{r.text}</a>
                    {:else}
                      {#each r?.chips ?? [] as chip (chip)}<RegionChip region={chip} />{/each}{formatCell(cell, col.kind)}
                    {/if}
                    {#if r?.sub && !r.items}<span class="sub">{r.sub}</span>{/if}
                    {#if col.bar}
                      {@const max = maxima[col.key] ?? 0}
                      <span class="bar" class:row-hue={col.bar.hue === 'row' && row.hue} aria-hidden="true" style="--w:{barWidth(cellNumber(cell), max)}%">
                        {#if col.bar.mid !== undefined && max >= col.bar.mid && cellNumber(cell) !== null}<span class="bar-mid" style="--m:{Math.min(100, (col.bar.mid / max) * 100)}%"></span>{/if}
                      </span>
                    {/if}
                    {#if cell === null || cell === undefined}<span class="visually-hidden">not available</span>{/if}
                  </td>
                {/if}
              {/each}
            </tr>
          {/each}
        {/if}
      </tbody>
    </table>
  </div>

  {#if pageSize > 0 && pages > 1}
    <nav class="pager" aria-label="{caption} pages">
      <p class="range num">
        Rows <strong>{firstIndex}–{lastIndex}</strong> of {sorted.length}
      </p>
      <div class="pager-buttons">
        <button type="button" class="btn" disabled={info.page <= 1} onclick={() => goTo(info.page - 1)}>
          <span aria-hidden="true">‹</span> Previous
        </button>
        {#each pagerItems(info.page, pages) as item (item.kind === 'gap' ? item.key : item.page)}
          {#if item.kind === 'gap'}
            <span class="gap" aria-hidden="true">…</span>
          {:else}
            <button
              type="button"
              class="btn page-btn"
              aria-current={item.page === info.page ? 'page' : undefined}
              aria-label="Page {item.page}"
              onclick={() => goTo(item.page)}>{item.page}</button
            >
          {/if}
        {/each}
        <button type="button" class="btn" disabled={info.page >= pages} onclick={() => goTo(info.page + 1)}>
          Next <span aria-hidden="true">›</span>
        </button>
      </div>
    </nav>
  {/if}
  <p class="visually-hidden" aria-live="polite">{announcement}</p>
</div>

<style>
  .dt {
    display: flex;
    flex-direction: column;
    gap: var(--space-2);
    min-width: 0;
  }
  .dt-top {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: var(--space-4);
  }
  .dt-caption {
    font-size: var(--text-sm);
    font-weight: 600;
    color: var(--text);
  }
  .dt-note {
    font-size: var(--text-xs);
    color: var(--text-muted);
  }
  .more-toggle {
    display: none;
  }

  /* The region is a tab stop; its decorative edge must not stand in for the focus ring. */
  .scroll:focus-visible {
    box-shadow: var(--focus-ring);
  }
  .scroll {
    position: relative;
    overflow: auto;
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
    background: var(--surface-1);
    box-shadow: var(--lit-edge), var(--depth);
    overscroll-behavior-x: contain;
    /* Keyboard focus scrolls a cell into view, not out from under the sticky header row
       (34 px + its 1 px rule); the sticky first column is handled by lib/sticky-focus.ts. */
    scroll-padding-top: 36px;
  }
  /* From 1280 px the main lists fit their container, so nothing needs a scroll box: without one,
     the sticky headings follow the page. Narrower, the list still scrolls sideways in its box. */
  @media (min-width: 1280px) {
    .scroll.with-page {
      overflow: visible;
    }
    .with-page thead th {
      top: var(--header-height);
    }
    /* A long last cell (a patch name on Matches) wraps instead of pushing the list off the page. */
    .with-page tbody td:last-child {
      white-space: normal;
    }
  }
  table {
    width: 100%;
    font-size: var(--text-sm);
  }
  th,
  td {
    height: var(--row-height);
    padding: 0 var(--space-3);
    white-space: nowrap;
    border-bottom: 1px solid var(--border);
    text-align: start;
  }
  .a-end {
    text-align: end;
  }
  .a-center {
    text-align: center;
  }

  /* Header */
  thead th {
    position: sticky;
    top: 0;
    z-index: 2;
    height: 34px;
    background: var(--th-tint), var(--surface-2);
    border-bottom: 1px solid var(--border-strong);
    font-size: var(--text-xs);
    font-weight: 600;
    letter-spacing: var(--tracking-label);
    text-transform: uppercase;
    color: var(--text);
  }
  thead th.sticky-col {
    z-index: 3;
  }
  .th-label {
    cursor: default;
  }
  .sort {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    height: 24px;
    /* A squeezed column must not shrink the button below the 24 px target (axe target-size). */
    min-width: 24px;
    flex-shrink: 0;
    white-space: nowrap;
    margin-inline: -6px;
    padding: 0 6px;
    background: none;
    border: 0;
    border-radius: var(--radius-sm);
    font: inherit;
    letter-spacing: inherit;
    text-transform: inherit;
    color: inherit;
    transition: color var(--duration-fast) var(--ease-out);
  }
  .a-end .sort {
    flex-direction: row-reverse;
  }
  .sort:hover {
    color: var(--text);
  }
  .sort-icon path {
    fill: currentColor;
    opacity: 0.35;
    transition: opacity var(--duration-fast) var(--ease-out);
  }
  th[aria-sort='ascending'] .sort,
  th[aria-sort='descending'] .sort {
    color: var(--accent);
  }
  th[aria-sort='ascending'] .up,
  th[aria-sort='descending'] .down {
    opacity: 1;
  }
  th[aria-sort='ascending'] .down,
  th[aria-sort='descending'] .up {
    opacity: 0.15;
  }
  /* Active sort column: accent underline on the header (interaction state). */
  thead th.sorted {
    box-shadow: inset 0 -2px 0 var(--accent);
  }

  /* Body */
  tbody tr {
    transition: background-color var(--duration-fast) var(--ease-out);
  }
  /* Subtle zebra and a clear hover tint. */
  tbody tr:nth-child(even) > td {
    background-color: color-mix(in srgb, var(--text) 2.5%, transparent);
  }
  tbody tr:hover > * {
    /* Base --surface-1 under the 12% accent tint keeps --loss and negative values at 4.5:1+
       (tokens.test.ts checks the composite; --surface-2 under it measured 4.30:1). */
    background-color: var(--surface-1);
    background-image: linear-gradient(var(--accent-tint), var(--accent-tint));
  }
  tbody tr:last-child > * {
    border-bottom: 0;
  }
  tbody th {
    font-weight: 500;
    color: var(--text);
  }
  td {
    color: var(--text);
  }
  td.missing {
    color: var(--text-muted);
  }
  td.pos {
    color: var(--positive);
  }
  td.neg {
    color: var(--negative);
  }
  .sub {
    margin-left: 6px;
    font-size: var(--text-xs);
    color: var(--text-muted);
  }
  .first {
    display: inline-flex;
    align-items: center;
    /* Centre on the row's text, not on its baseline, so portrait cells line up with plain ones. */
    vertical-align: middle;
    gap: var(--space-2);
  }
  /* Region chips before a name: the flex gap spaces them. */
  .chips {
    display: inline-flex;
    gap: var(--space-1);
  }
  .first :global(.region-chip) {
    margin-right: 0;
  }
  /* The grand-final badge in the first cell is for phones only, where the Stage column is hidden
     (Codex finals r1): elsewhere, and once "More columns" shows Stage, the Stage cell carries it. */
  .row-final {
    display: none;
  }
  .first .sub {
    margin-left: 0;
  }
  /* Several entries in one cell (a hero pool): a wrapping row of portrait, name and count. */
  .items {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-3);
    margin: var(--space-2) 0;
    padding: 0;
    list-style: none;
  }
  .pool-more summary {
    display: inline-flex;
    align-items: center;
    min-height: 24px;
    color: var(--accent);
    font-size: var(--text-sm);
    font-weight: 600;
    cursor: pointer;
    list-style: none;
  }
  .pool-more summary::-webkit-details-marker {
    display: none;
  }
  .pool-more[open] > summary {
    margin-bottom: var(--space-1);
  }
  .portrait {
    display: grid;
    place-items: center;
    width: var(--portrait-size);
    height: var(--portrait-size);
    flex: none;
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    /* Hero-colour ring (2 px, outside the box); the fallback is a neutral border colour. */
    box-shadow: 0 0 0 2px var(--ring, var(--hero-fallback));
    background: var(--surface-3);
    font-size: 9px;
    font-weight: 600;
    color: var(--text-muted);
    overflow: hidden;
  }
  /* Room for the 32 px portrait and its 2 px ring (+ 2 px air), only where a portrait is shown. */
  .has-portraits tbody tr:not(.empty-row) > * {
    height: max(var(--row-height), calc(var(--portrait-size) + 8px));
  }
  .lg-rows tbody tr:not(.empty-row) > * {
    height: calc(var(--portrait-lg) + 8px);
  }
  /* Team logo: 24 px on --surface-2 so white and grey marks stay visible on the dark theme. */
  .logo {
    display: grid;
    place-items: center;
    flex: none;
    width: 24px;
    height: 24px;
    padding: 2px;
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    background: var(--surface-2);
    overflow: hidden;
  }
  .logo-slot {
    flex: none;
    width: 24px;
    height: 24px;
  }
  .logo img {
    max-width: 100%;
    max-height: 100%;
    object-fit: contain;
  }
  .portrait.lg {
    width: var(--portrait-lg);
    height: var(--portrait-lg);
  }
  .portrait img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }

  /* Magnitude bar under the number: supplementary, the value stays as text. */
  td:has(.bar) {
    position: relative;
  }
  .bar {
    position: absolute;
    inset-inline: var(--space-3);
    bottom: 3px;
    height: var(--bar-height);
    border-radius: var(--bar-height);
    background: var(--border);
    overflow: visible;
  }
  .bar::before {
    content: '';
    position: absolute;
    inset-block: 0;
    inset-inline-start: 0;
    width: var(--w);
    border-radius: inherit;
    background: var(--accent);
    opacity: var(--bar-opacity);
  }
  .bar.row-hue::before {
    background: var(--row-hue);
  }
  .bar-mid {
    position: absolute;
    top: -2px;
    bottom: -2px;
    left: var(--m);
    width: 1px;
    background: var(--text-muted);
  }

  /* Sticky first column with a hairline rib. */
  .sticky-col {
    position: sticky;
    left: 0;
    z-index: 1;
    background: var(--surface-1);
    box-shadow: inset -1px 0 0 var(--border);
  }
  thead .sticky-col {
    background: var(--th-tint), var(--surface-2);
  }
  thead th.sticky-col.sorted {
    box-shadow:
      inset -1px 0 0 var(--border),
      inset 0 -2px 0 var(--accent);
  }

  /* Results: a cell with an outcome is green (won) or red (lost) text; a team cell (entity column)
     also gets a tint gradient, a 3px inset edge and a green/red-tinted link. The cell text
     ("Win", the team name) and the winner column carry the result without colour. */
  td.out-won,
  th.out-won {
    color: var(--win);
    font-weight: 600;
  }
  td.out-lost,
  th.out-lost {
    color: var(--loss);
    font-weight: 600;
  }
  td.out-team.out-won,
  th.out-team.out-won {
    background: linear-gradient(90deg, var(--win-tint), transparent);
    box-shadow: inset 3px 0 0 var(--win);
  }
  td.out-team.out-lost,
  th.out-team.out-lost {
    background: linear-gradient(90deg, var(--loss-tint), transparent);
    box-shadow: inset 3px 0 0 var(--loss);
  }
  .out-won a.entity {
    color: color-mix(in srgb, var(--win) 65%, var(--text));
  }
  .out-lost a.entity {
    color: color-mix(in srgb, var(--loss) 55%, var(--text));
  }

  /* Side rows (scoreboards): a 2 px side rule on the first cell. */
  tr.side-amber > .sticky-col {
    box-shadow:
      inset 2px 0 0 var(--amber),
      inset -1px 0 0 var(--border);
  }
  tr.side-sapphire > .sticky-col {
    box-shadow:
      inset 2px 0 0 var(--sapphire),
      inset -1px 0 0 var(--border);
  }

  /* Grand-final game (owner 2026-12-20): a gold edge replaces the side edge of the first cell. */
  tr.final > .sticky-col {
    box-shadow:
      inset 3px 0 0 var(--warning),
      inset -1px 0 0 var(--border);
  }

  /* Hero rows: a 3 px hero-colour edge and a faint wash on the first cell (fill only, never text). */
  tr.hued > .sticky-col {
    background-image: linear-gradient(90deg, color-mix(in srgb, var(--row-hue) 22%, transparent), transparent 70%);
    box-shadow:
      inset 3px 0 0 var(--row-hue),
      inset -1px 0 0 var(--border);
  }

  .empty-row td {
    height: auto;
    white-space: normal;
  }

  /* Pager */
  .pager {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-2);
  }
  .range {
    font-size: var(--text-xs);
    color: var(--text-muted);
  }
  .range strong {
    color: var(--text);
    font-weight: 600;
  }
  .pager-buttons {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1);
  }
  .pager .btn {
    height: 28px;
    padding-inline: var(--space-2);
    font-size: var(--text-xs);
  }
  .gap {
    padding: 0 var(--space-1);
    color: var(--text-muted);
  }
  .page-btn {
    min-width: 28px;
    justify-content: center;
  }
  .page-btn[aria-current='page'] {
    background: var(--accent);
    border-color: var(--accent);
    color: var(--bg);
    font-weight: 700;
  }

  @media (max-width: 640px) {
    /* A hero pool stays on one line: squeezed, it made every roster row five lines tall. */
    .items {
      flex-wrap: nowrap;
    }
    /* The opened "+N more" list wraps: on one line it was thousands of pixels wide. */
    .pool-more .items {
      flex-wrap: wrap;
      width: max-content;
      max-width: 280px;
    }
    /* Phones: the sticky first column takes at most 45 % of the screen, so the stats stay
       reachable (Codex visual refresh r1). The name keeps one line and ends in an ellipsis
       (its link text and title stay whole; a label without a link wraps instead); an alias stacks under it. */
    /* max-content capped at 45vw: the table cannot squeeze a name that fits below its width. */
    tbody .sticky-col .first {
      flex-wrap: wrap;
      row-gap: 0;
      width: max-content;
      max-width: 45vw;
    }
    tbody .sticky-col .first > :is(a, span):not(.portrait, .logo, .logo-slot) {
      min-width: 0;
      max-width: 100%;
    }
    tbody .sticky-col .first > a {
      overflow: hidden;
      text-overflow: ellipsis;
    }
    /* A label without a link (a patch) has no title to reveal a cut: it wraps instead. */
    tbody .sticky-col .first > span:not(.portrait, .logo, .logo-slot, .sub) {
      white-space: normal;
    }
    /* Beside a logo or portrait the name gets the rest of the line, so it ends in an ellipsis
       instead of wrapping under the image. */
    tbody .sticky-col .first > :is(.logo, .logo-slot) + :is(a, span) {
      max-width: calc(100% - 24px - var(--space-2));
    }
    tbody .sticky-col .first > .portrait + :is(a, span) {
      max-width: calc(100% - var(--portrait-size) - var(--space-2));
    }
    tbody .sticky-col .first > .portrait.lg + :is(a, span) {
      max-width: calc(100% - var(--portrait-lg) - var(--space-2));
    }
    tbody .sticky-col .first > .sub {
      flex-basis: 100%;
    }
    /* Chips sit on their own line above the name, which keeps the whole column width. */
    tbody .sticky-col .first > .chips {
      flex-basis: 100%;
    }
    .tight :is(th, td) {
      padding-inline: var(--space-2) var(--space-1);
    }
    .tight td .first :is(.logo, .logo-slot) {
      margin-right: calc(var(--space-1) * -1);
    }
    .tight tbody .sticky-col .first {
      width: min-content;
    }
    .tight tbody td .first > :is(a, span):not(.logo, .logo-slot) {
      white-space: normal;
    }
    tbody .sticky-col .first > .row-final {
      display: inline-flex;
      flex-basis: 100%;
    }
    .more tbody .sticky-col .first > .row-final {
      display: none;
    }
    .more-toggle {
      display: inline-flex;
      flex: none;
      white-space: nowrap;
    }
    .secondary {
      display: none;
    }
    .more .secondary {
      display: table-cell;
    }
  }
</style>
