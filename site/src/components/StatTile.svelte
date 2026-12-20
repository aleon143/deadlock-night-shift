<script lang="ts">
  import { DASH } from '../lib/format';

  interface Props {
    label: string;
    /** null = unavailable. 0 is a real value and is rendered as such. */
    value: number | null;
    /** Display string for the value; defaults to the number with `digits`. */
    display?: string;
    unit?: string;
    digits?: number;
    /** Sample size, e.g. games. */
    n?: number;
    nLabel?: string;
    /** Wilson 95% interval as proportions; rendered as percentages. */
    interval?: [number, number] | null;
    /** Why the value is unavailable, e.g. "Not recorded before patch 11-14". */
    unavailableReason?: string;
    lowSample?: boolean;
    /** Signed change vs. comparison scope; shown with arrow and sign. */
    delta?: number | null;
    deltaLabel?: string;
  }
  let {
    label,
    value,
    display,
    unit,
    digits = 0,
    n,
    nLabel = 'games',
    interval = null,
    unavailableReason = 'Not available for this scope',
    lowSample = false,
    delta = null,
    deltaLabel = 'vs. scope average',
  }: Props = $props();

  const unavailable = $derived(value === null || !Number.isFinite(value));
  const shown = $derived(
    unavailable
      ? DASH
      : (display ??
          (value as number).toLocaleString('en-US', {
            minimumFractionDigits: digits,
            maximumFractionDigits: digits,
          })),
  );
  const pct = (x: number) => `${(x * 100).toFixed(1)}%`;
</script>

<div class="tile card" class:unavailable data-state={unavailable ? 'unavailable' : 'value'}>
  <div class="label eyebrow">{label}</div>
  <div class="value-row">
    {#if unavailable}
      <span class="value num" aria-hidden="true">{shown}</span>
      <span class="visually-hidden">Unavailable</span>
    {:else}
      <data class="value num" value={String(value)}>{shown}</data>
      {#if unit}<span class="unit">{unit}</span>{/if}
    {/if}
  </div>
  {#if unavailable}
    <p class="note">{unavailableReason}</p>
  {:else}
    {#if interval}
      <p class="interval num">
        95% CI {pct(interval[0])} – {pct(interval[1])}
      </p>
    {/if}
    {#if delta !== null && delta !== undefined && Number.isFinite(delta)}
      <p class="delta num" class:up={delta > 0} class:down={delta < 0}>
        <span aria-hidden="true">{delta > 0 ? '▲' : delta < 0 ? '▼' : '■'}</span>
        {delta > 0 ? '+' : delta < 0 ? '−' : ''}{Math.abs(delta).toLocaleString('en-US', {
          maximumFractionDigits: 1,
        })}
        <span class="muted">{deltaLabel}</span>
      </p>
    {/if}
  {/if}
  <div class="foot">
    {#if n !== undefined}
      <span class="n num">n = {n.toLocaleString('en-US')} {nLabel}</span>
    {/if}
    {#if lowSample && !unavailable}
      <span class="low">
        <svg aria-hidden="true" viewBox="0 0 12 12" width="10" height="10">
          <path d="M6 1 11 10.5H1Z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" />
        </svg>
        Low sample
      </span>
    {/if}
  </div>
</div>

<style>
  .tile {
    display: flex;
    flex-direction: column;
    gap: var(--space-1);
    padding: var(--space-3) var(--space-4);
    min-width: 0;
    /* Optional hero tint from the container: --tile-hue. Unset keeps the plain card look. */
    border-top: 3px solid var(--tile-hue, var(--border));
    background: color-mix(in srgb, var(--tile-hue, var(--surface-1)) 16%, var(--surface-1));
  }
  .value-row {
    display: flex;
    align-items: baseline;
    gap: var(--space-1);
    margin-top: 2px;
  }
  .value {
    font-size: var(--text-xl);
    font-weight: 600;
    line-height: 1.1;
    letter-spacing: -0.01em;
    color: var(--text);
  }
  .unit {
    font-size: var(--text-sm);
    color: var(--text-muted);
  }
  .unavailable .value {
    color: var(--text-muted);
    font-weight: 400;
  }
  .unavailable {
    background-image: repeating-linear-gradient(
      135deg,
      transparent 0 6px,
      rgb(255 255 255 / 0.015) 6px 7px
    );
  }
  .note,
  .interval,
  .delta {
    font-size: var(--text-xs);
    color: var(--text-muted);
  }
  .note {
    font-style: italic;
  }
  .delta.up {
    color: var(--positive);
  }
  .delta.down {
    color: var(--negative);
  }
  .foot {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2);
    margin-top: auto;
    padding-top: var(--space-2);
    font-size: var(--text-xs);
    color: var(--text-muted);
  }
  .foot:empty {
    display: none;
  }
  .low {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    color: var(--warning);
  }
</style>
