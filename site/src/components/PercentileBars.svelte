<script lang="ts">
  /**
   * Percentile bars for one metric: one bar per player, 0-100. The text always carries the
   * number ("75th percentile · rank 2 of 8"); the fill only repeats it, and the two players are
   * told apart by name and by a marker shape, not by colour alone. An unranked player shows the
   * reason ("Under 10 games") and no bar.
   */
  import type { PercentileView } from '../lib/compare';

  interface Entry {
    name: string;
    /** Which player of the comparison: sets the marker and fill. */
    slot: 'a' | 'b';
    view: PercentileView;
  }

  interface Props {
    /** Metric name, e.g. "Souls per minute". */
    label: string;
    entries: Entry[];
    /** Short note under the label, e.g. "fewer is better". */
    hint?: string;
  }
  let { label, entries, hint }: Props = $props();
</script>

<div class="metric">
  <p class="label">{label}{#if hint}<span class="hint"> · {hint}</span>{/if}</p>
  <ul class="bars" aria-label="{label} percentiles">
    {#each entries as e (e.slot)}
      <li class="row" data-slot={e.slot} data-ranked={e.view.fill !== null}>
        <span class="who"><span class="marker" aria-hidden="true"></span>{e.name}</span>
        <span class="track" aria-hidden="true">
          {#if e.view.fill !== null}<span class="fill" style:width="{e.view.fill}%"></span>{/if}
          <span class="mid"></span>
        </span>
        <span class="value"><b>{e.view.text}</b> <span class="detail">{e.view.detail}</span></span>
      </li>
    {/each}
  </ul>
</div>

<style>
  .metric {
    display: flex;
    flex-direction: column;
    gap: var(--space-2);
    padding: var(--space-3);
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
    background: var(--surface-1);
    box-shadow: var(--lit-edge);
  }
  .label {
    margin: 0;
    font-size: var(--text-xs);
    font-weight: 600;
    letter-spacing: var(--tracking-label);
    text-transform: uppercase;
    color: var(--text-muted);
  }
  .hint {
    font-weight: 500;
    text-transform: none;
    letter-spacing: normal;
  }
  .bars {
    display: flex;
    flex-direction: column;
    gap: var(--space-2);
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .row {
    display: grid;
    grid-template-columns: minmax(0, 9rem) minmax(4rem, 1fr);
    grid-template-areas: 'who track' 'value value';
    align-items: center;
    gap: var(--space-1) var(--space-3);
  }
  .who {
    grid-area: who;
    display: flex;
    align-items: center;
    gap: var(--space-2);
    min-width: 0;
    font-size: var(--text-sm);
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .marker {
    flex: none;
    width: 10px;
    height: 10px;
    background: var(--accent);
    border-radius: var(--radius-full);
  }
  [data-slot='b'] .marker {
    background: var(--text);
    border-radius: var(--radius-sm);
    transform: rotate(45deg);
  }
  .track {
    grid-area: track;
    position: relative;
    height: 10px;
    background: var(--surface-3);
    border-radius: var(--radius-sm);
    overflow: hidden;
  }
  .fill {
    position: absolute;
    inset: 0 auto 0 0;
    background: var(--accent);
    transition: width var(--duration-base) var(--ease-out);
  }
  [data-slot='b'] .fill {
    background: var(--text);
  }
  .mid {
    position: absolute;
    top: 0;
    bottom: 0;
    left: 50%;
    width: 1px;
    background: var(--bg);
  }
  .value {
    grid-area: value;
    font-size: var(--text-sm);
    font-variant-numeric: tabular-nums;
  }
  [data-ranked='false'] .value b {
    font-weight: 500;
    color: var(--text-muted);
  }
  .detail {
    font-size: var(--text-xs);
    color: var(--text-muted);
  }
</style>
