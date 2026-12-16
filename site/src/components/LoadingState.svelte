<script lang="ts">
  import RuneRing from './RuneRing.svelte';

  interface Props {
    /** Skeleton shape: table rows, stat tiles, or a chart area. */
    variant?: 'table' | 'tiles' | 'chart';
    rows?: number;
    label?: string;
  }
  let { variant = 'table', rows = 6, label = 'Loading data' }: Props = $props();
</script>

<div class="loading {variant}" aria-busy="true">
  <div class="status"><RuneRing size={28} {label} showLabel /></div>
  {#if variant === 'table'}
    <div class="sk-table" aria-hidden="true">
      <div class="sk-row head">
        {#each [40, 14, 12, 12, 14] as w, i (i)}<span class="bar" style:width="{w}%"></span>{/each}
      </div>
      {#each Array.from({ length: rows }, (_, i) => i) as r (r)}
        <div class="sk-row">
          {#each [34 - (r % 3) * 4, 10, 12, 9, 13] as w, i (i)}<span class="bar" style:width="{w}%"></span>{/each}
        </div>
      {/each}
    </div>
  {:else if variant === 'tiles'}
    <div class="sk-tiles" aria-hidden="true">
      {#each [0, 1, 2, 3] as t (t)}
        <div class="sk-tile"><span class="bar" style:width="40%"></span><span class="bar big" style:width="60%"></span></div>
      {/each}
    </div>
  {:else}
    <div class="sk-chart" aria-hidden="true"></div>
  {/if}
</div>

<style>
  .loading {
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
  }
  .bar {
    display: block;
    height: 10px;
    border-radius: var(--radius-sm);
    /* Static skeleton: §13 allows only the rune ring to loop. */
    background: var(--surface-2);
  }
  .bar.big {
    height: 22px;
    margin-top: var(--space-2);
  }
  .sk-row {
    display: flex;
    align-items: center;
    gap: var(--space-6);
    height: var(--row-height);
    padding-inline: var(--space-3);
    border-bottom: 1px solid var(--border);
  }
  .sk-row.head {
    background: var(--surface-2);
  }
  .sk-row.head .bar {
    height: 8px;
    opacity: 0.6;
  }
  .sk-tiles {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
    gap: var(--space-3);
  }
  .sk-tile {
    padding: var(--space-4);
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
    background: var(--surface-1);
  }
  .sk-chart {
    height: 180px;
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
    background:
      repeating-linear-gradient(180deg, transparent 0 44px, var(--border) 44px 45px),
      var(--surface-1);
  }
</style>
