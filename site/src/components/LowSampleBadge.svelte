<script lang="ts">
  interface Props {
    /** Sample size behind the value, shown in the accessible label. */
    n?: number;
    compact?: boolean;
  }
  let { n, compact = false }: Props = $props();
  const label = $derived(n === undefined ? 'Low sample' : `Low sample: ${n} games`);
</script>

<span class="badge" class:compact title={label}>
  <svg aria-hidden="true" viewBox="0 0 12 12" width="10" height="10">
    <path d="M6 1 11 10.5H1Z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" />
    <path d="M6 4.5v3M6 8.8v.2" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
  </svg>
  {#if compact}
    <span class="visually-hidden">{label}</span><span aria-hidden="true">Low n</span>
  {:else}
    {label}
  {/if}
</span>

<style>
  .badge {
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
    padding: 0 var(--space-2) 0 6px;
    height: 20px;
    border: 1px solid rgb(233 214 107 / 0.4);
    border-radius: var(--radius-sm);
    background: var(--warning-tint);
    color: var(--warning);
    font-size: var(--text-xs);
    font-weight: 500;
    white-space: nowrap;
    line-height: 1;
  }
  .compact {
    height: 18px;
    padding-inline: 4px 6px;
  }
</style>
