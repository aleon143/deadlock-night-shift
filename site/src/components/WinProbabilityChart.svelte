<script lang="ts">
  import { onMount } from 'svelte';
  import { formatDuration } from '../lib/format';
  import {
    chanceOf,
    chartPoints,
    pointText,
    seriesSummary,
    type KeyMoment,
    type TeamNames,
    type WinPoint,
  } from '../lib/win-probability';
  import ChartFrame from './ChartFrame.svelte';
  import LoadingState from './LoadingState.svelte';

  interface Props {
    /** Amber's chance at 0:00 and at each snapshot (page-match `win_probability`). */
    data: WinPoint[];
    /** Key moments: their stretches are shaded and numbered on the chart. */
    moments?: Pick<KeyMoment, 'rank' | 'side' | 'start' | 'end'>[];
    teams: TeamNames;
    title?: string;
    footnote?: string;
    height?: number;
  }
  let { data, moments = [], teams, title = 'Win probability', footnote, height = 240 }: Props = $props();

  let host: HTMLDivElement | undefined = $state();
  let ready = $state(false);

  const summary = $derived(seriesSummary(data, teams));

  const table = $derived({
    columns: [
      { key: 't', label: 'Time' },
      { key: 'amber', label: `${teams.amber} (Amber)`, align: 'end' as const },
      { key: 'sapphire', label: `${teams.sapphire} (Sapphire)`, align: 'end' as const },
      { key: 'moment', label: 'Key moment' },
    ],
    rows: data.map((d) => {
      const ending = moments.find((m) => m.end.t_s === d.t_s);
      return {
        t: formatDuration(d.t_s),
        amber: `${chanceOf(d.amber, 'amber')}%`,
        sapphire: `${chanceOf(d.amber, 'sapphire')}%`,
        moment: ending ? `#${ending.rank}, toward ${teams[ending.side]}` : '',
      };
    }),
  });

  const legend = $derived([
    { label: `${teams.amber} favoured (Amber)`, color: 'var(--amber)', shape: 'square' as const },
    { label: `${teams.sapphire} favoured (Sapphire)`, color: 'var(--sapphire)', shape: 'square' as const },
    ...(moments.length > 0 ? [{ label: 'Key moment', color: 'var(--border-strong)', shape: 'square' as const }] : []),
  ]);

  async function draw() {
    // Hidden behind the table view: redraw when it is shown again (ResizeObserver).
    if (!host || (ready && host.clientWidth === 0)) return;
    const Plot = await import('../lib/plot');
    const css = getComputedStyle(document.documentElement);
    const v = (name: string) => css.getPropertyValue(name).trim();
    const c = {
      amber: v('--amber'),
      sapphire: v('--sapphire'),
      text: v('--text'),
      muted: v('--text-muted'),
      border: v('--border'),
      strong: v('--border-strong'),
      surface: v('--surface-1'),
      s3: v('--surface-3'),
    };
    const pts = chartPoints(data);
    const width = host.clientWidth || 640;
    const mMax = Math.max(0, ...data.map((d) => d.t_s)) / 60;
    const spans = moments.map((m) => ({ x1: m.start.t_s / 60, x2: m.end.t_s / 60, rank: m.rank }));

    const svg = Plot.plot({
      width,
      height,
      marginLeft: 40,
      marginRight: 12,
      marginTop: 18,
      marginBottom: 32,
      style: {
        background: 'transparent',
        color: c.muted,
        fontFamily: 'Inter, system-ui, sans-serif',
        fontSize: '11px',
        fontVariantNumeric: 'tabular-nums',
        overflow: 'visible',
      },
      x: {
        label: null,
        domain: [0, mMax],
        ticks: Array.from({ length: Math.floor(mMax / 5) + 1 }, (_, i) => i * 5),
        tickFormat: (m: number) => `${m}:00`,
        tickSize: 0,
      },
      y: {
        label: null,
        domain: [0, 100],
        ticks: [0, 25, 50, 75, 100],
        // Amber's chance runs up, sapphire's down: label each end with its own side's chance.
        tickFormat: (p: number) => (p === 50 ? '50%' : p > 50 ? `${p}%` : `${100 - p}%`),
        tickSize: 0,
      },
      marks: [
        Plot.rectX(spans, { x1: 'x1', x2: 'x2', y1: 0, y2: 100, fill: c.strong, fillOpacity: 0.18 }),
        Plot.text(spans, {
          x: (s: { x1: number; x2: number }) => (s.x1 + s.x2) / 2,
          y: 100,
          text: (s: { rank: number }) => `#${s.rank}`,
          dy: -8,
          fill: c.muted,
          fontWeight: 600,
        }),
        Plot.gridY([25, 75], { stroke: c.border, strokeOpacity: 1 }),
        Plot.areaY(pts, { x: 'm', y1: 50, y2: (d: { pct: number }) => Math.max(50, d.pct), fill: c.amber, fillOpacity: 0.22 }),
        Plot.areaY(pts, { x: 'm', y1: 50, y2: (d: { pct: number }) => Math.min(50, d.pct), fill: c.sapphire, fillOpacity: 0.22 }),
        Plot.ruleY([50], { stroke: c.strong }),
        Plot.line(pts, {
          x: 'm',
          y: 'pct',
          z: null,
          stroke: (d: { pct: number }) => (d.pct >= 50 ? 'amber' : 'sapphire'),
          strokeWidth: 2,
        }),
        Plot.dot(
          data.map((d) => ({ m: d.t_s / 60, pct: d.amber * 100 })),
          { x: 'm', y: 'pct', r: 3, fill: c.text, stroke: c.surface, strokeWidth: 1.5 },
        ),
        Plot.text(['▲ ' + teams.amber], { frameAnchor: 'top-left', dx: 6, dy: 2, fill: c.muted, fontWeight: 600 }),
        Plot.text(['▼ ' + teams.sapphire], { frameAnchor: 'bottom-left', dx: 6, dy: -2, fill: c.muted, fontWeight: 600 }),
        Plot.tip(
          data.map((d) => ({ m: d.t_s / 60, pct: d.amber * 100, label: pointText(d, teams) })),
          Plot.pointerX({
            x: 'm',
            y: 'pct',
            fill: c.s3,
            stroke: c.strong,
            textPadding: 8,
            title: (d: { m: number; label: string }) => `${formatDuration(d.m * 60)}\n${d.label}`,
          }),
        ),
      ],
      color: { domain: ['amber', 'sapphire'], range: [c.amber, c.sapphire] },
    });
    // The host div has no Svelte-managed children; Plot owns its contents.
    // eslint-disable-next-line svelte/no-dom-manipulating
    host.replaceChildren(svg);
    ready = true;
  }

  onMount(() => {
    void draw();
    let raf = 0;
    const ro = new ResizeObserver(() => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => void draw());
    });
    if (host) ro.observe(host);
    return () => {
      ro.disconnect();
      cancelAnimationFrame(raf);
    };
  });
</script>

<ChartFrame {title} {summary} {legend} {table} {footnote}>
  <div class="plot" bind:this={host} style:min-height="{height}px" data-testid="win-probability-plot"></div>
  {#if !ready}
    <div class="placeholder"><LoadingState variant="chart" label="Drawing chart" /></div>
  {/if}
</ChartFrame>

<style>
  .plot {
    width: 100%;
  }
  .placeholder {
    margin-top: calc(var(--space-4) * -1);
  }
  .plot :global(svg) {
    overflow: visible;
  }
  /* Tip text in ice-white on the surface-3 bubble. */
  .plot :global(g[aria-label='tip']) {
    color: var(--text);
  }
</style>
