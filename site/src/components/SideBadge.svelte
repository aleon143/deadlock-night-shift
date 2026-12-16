<script lang="ts">
  import type { Side } from '../fixtures/types';

  interface Props {
    side: Side;
    /** Override the default "Amber" / "Sapphire" label. */
    label?: string;
    won?: boolean;
    size?: 'sm' | 'md';
  }
  let { side, label, won = false, size = 'md' }: Props = $props();
  const text = $derived(label ?? (side === 'amber' ? 'Amber' : 'Sapphire'));
</script>

<span class="side {side} {size}">
  <span class="pip" aria-hidden="true"></span>
  <span class="label">{text}</span>
  {#if won}<span class="won">Won</span>{/if}
</span>

<style>
  .side {
    --c: var(--amber);
    --tint: var(--amber-tint);
    display: inline-flex;
    align-items: center;
    gap: 6px;
    height: 22px;
    padding: 0 var(--space-2);
    border: 1px solid color-mix(in srgb, var(--c) 45%, transparent);
    border-radius: var(--radius-sm);
    background: var(--tint);
    color: var(--c);
    font-size: var(--text-xs);
    font-weight: 600;
    letter-spacing: var(--tracking-label);
    text-transform: uppercase;
    white-space: nowrap;
  }
  .sapphire {
    --c: var(--sapphire);
    --tint: var(--sapphire-tint);
  }
  .sm {
    height: 18px;
    padding: 0 6px;
  }
  /* Shape differs as well as hue: amber is a diamond, sapphire a circle. */
  .pip {
    width: 7px;
    height: 7px;
    background: var(--c);
  }
  .amber .pip {
    transform: rotate(45deg);
  }
  .sapphire .pip {
    border-radius: 50%;
  }
  .won {
    margin-left: 2px;
    padding-left: 6px;
    border-left: 1px solid color-mix(in srgb, var(--c) 45%, transparent);
    color: var(--text);
  }
</style>
