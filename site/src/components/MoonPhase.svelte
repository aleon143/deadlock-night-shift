<script lang="ts">
  import { litPath, type MoonInfo } from '../lib/moon';

  interface Props {
    phase: MoonInfo;
    /** Pixel width and height. */
    size?: number;
  }
  let { phase, size = 16 }: Props = $props();

  // Unit disc centred on 0,0.
  const lit = $derived(litPath(phase.fraction, 1, 0, 0));
</script>

<span class="moon" data-phase={phase.index} title={phase.name}>
  <svg viewBox="-1 -1 2 2" width={size} height={size} aria-hidden="true" focusable="false">
    <circle class="disc" r="0.96" fill="var(--surface-3)" stroke="var(--border-strong)" stroke-width="0.08" />
    <path d={lit} fill="var(--text)" />
  </svg>
  <span class="visually-hidden">{phase.name}, </span>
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
