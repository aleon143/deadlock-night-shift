<script lang="ts">
  interface Props {
    size?: number;
    /** Announced to screen readers; also shown when `showLabel`. */
    label?: string;
    showLabel?: boolean;
    /** Decorative frame (home counters): no spin, no status role. */
    decorative?: boolean;
  }
  let { size = 48, label = 'Loading', showLabel = false, decorative = false }: Props = $props();
</script>

<span
  class="wrap"
  role={decorative ? undefined : 'status'}
  aria-live={decorative ? undefined : 'polite'}
  aria-hidden={decorative ? 'true' : undefined}
>
  <span class="ring" class:spin={!decorative} style:--size="{size}px">
    <span class="ticks"></span>
    <span class="arc"></span>
    <span class="core"></span>
  </span>
  {#if !decorative}
    {#if showLabel}
      <span class="label">{label}</span>
    {:else}
      <span class="visually-hidden">{label}</span>
    {/if}
  {/if}
</span>

<style>
  .wrap {
    display: inline-flex;
    align-items: center;
    gap: var(--space-3);
  }
  .ring {
    position: relative;
    display: inline-block;
    width: var(--size);
    height: var(--size);
    flex: none;
  }
  .ring > span {
    position: absolute;
    inset: 0;
    border-radius: 50%;
  }
  /* 24 rune ticks: a repeating conic gradient masked to a thin band. */
  .ticks {
    background: repeating-conic-gradient(var(--text-muted) 0deg 2deg, transparent 2deg 15deg);
    -webkit-mask: radial-gradient(farthest-side, transparent calc(100% - 6px), #000 calc(100% - 5px));
    mask: radial-gradient(farthest-side, transparent calc(100% - 6px), #000 calc(100% - 5px));
    opacity: 0.55;
  }
  /* The lit arc: a quarter of accent on a hairline circle. */
  .arc {
    border: 1px solid var(--border);
    background: conic-gradient(from 0deg, var(--arc, var(--accent)) 0deg 70deg, transparent 70deg 360deg);
    -webkit-mask: radial-gradient(farthest-side, transparent calc(100% - 2.5px), #000 calc(100% - 2px));
    mask: radial-gradient(farthest-side, transparent calc(100% - 2.5px), #000 calc(100% - 2px));
  }
  .core {
    inset: 28% !important;
    border: 1px solid var(--border-strong);
    transform: rotate(45deg);
    border-radius: 1px !important;
  }
  /* Static frames carry no spectral light: accent marks interaction only. */
  .ring:not(.spin) {
    --arc: var(--text-muted);
  }
  .spin .arc,
  .spin .ticks {
    animation: rune-spin var(--ring-spin) linear infinite;
  }
  .spin .ticks {
    animation-duration: calc(var(--ring-spin) * 4);
    animation-direction: reverse;
  }
  .label {
    font-size: var(--text-sm);
    color: var(--text-muted);
  }
  @keyframes rune-spin {
    to {
      transform: rotate(360deg);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .spin .arc,
    .spin .ticks {
      animation: none;
    }
  }
</style>
