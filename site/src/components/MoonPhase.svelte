<script lang="ts">
  import type { MoonInfo } from '../lib/moon';

  interface Props {
    phase: MoonInfo;
    /** Pixel width and height. */
    size?: number;
  }
  let { phase, size = 16 }: Props = $props();

  // Unit disc centred on 0,0. The lit part is the outer limb (right half while waxing, left while
  // waning) closed by the terminator, an elliptical arc with x-radius |cos(2*pi*fraction)|.
  const lit = $derived.by(() => {
    const f = phase.fraction;
    const rx = Math.abs(Math.cos(2 * Math.PI * f));
    const waxing = f < 0.5;
    const crescent = Math.cos(2 * Math.PI * f) >= 0;
    // Limb runs top to bottom, then the terminator returns bottom to top.
    // Waxing: limb clockwise (sweep 1). The terminator bulges right for a crescent (counter-clockwise,
    // sweep 0) and left for a gibbous (clockwise, sweep 1). Waning mirrors both.
    const limbSweep = waxing ? 1 : 0;
    const termSweep = waxing === crescent ? 0 : 1;
    const r = (n: number) => n.toFixed(4);
    return `M0 -1A1 1 0 0 ${limbSweep} 0 1A${r(rx)} 1 0 0 ${termSweep} 0 -1Z`;
  });
</script>

<span class="moon" data-phase={phase.index} title={phase.name}>
  <svg viewBox="-1 -1 2 2" width={size} height={size} aria-hidden="true" focusable="false">
    <circle r="1" fill="var(--surface-3)" />
    <path d={lit} fill="var(--text)" />
  </svg>
  <span class="visually-hidden">{phase.name}</span>
</span>

<style>
  .moon {
    display: inline-flex;
    align-items: center;
    vertical-align: middle;
    line-height: 0;
  }
  svg {
    display: block;
    flex: none;
  }
</style>
