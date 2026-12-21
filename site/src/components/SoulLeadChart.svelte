<script lang="ts">
  import { onMount } from 'svelte';
  import type { ObjectiveEvent, SoulLeadPoint } from '../fixtures/types';
  import { formatDuration, formatSigned } from '../lib/format';
  import { sidedSeries } from '../lib/chart';
  import ChartFrame from './ChartFrame.svelte';
  import LoadingState from './LoadingState.svelte';

  /** What a marker needs: time, the side that took the objective, and its label. */
  type Marker = Pick<ObjectiveEvent, 't' | 'side' | 'label'>;

  interface Props {
    data: SoulLeadPoint[];
    objectives: Marker[];
    teams: { amber: { name: string }; sapphire: { name: string } };
    title?: string;
    footnote?: string;
    height?: number;
  }
  let { data, objectives, teams, title = 'Souls lead', footnote, height = 260 }: Props = $props();

  let host: HTMLDivElement | undefined = $state();
  let ready = $state(false);

  const peakAmber = $derived(data.reduce((m, d) => (d.lead > m.lead ? d : m), { t: 0, lead: 0 }));
  const peakSapphire = $derived(data.reduce((m, d) => (d.lead < m.lead ? d : m), { t: 0, lead: 0 }));
  const summary = $derived(
    `${teams.amber.name} (Amber) led by up to ${formatSigned(peakAmber.lead).replace('+', '')} souls at ` +
      `${formatDuration(peakAmber.t)}; ${teams.sapphire.name} (Sapphire) led by up to ` +
      `${formatSigned(-peakSapphire.lead).replace('+', '')} souls at ${formatDuration(peakSapphire.t)}.`,
  );

  const table = $derived({
    columns: [
      { key: 't', label: 'Time' },
      { key: 'lead', label: 'Souls lead', align: 'end' as const },
      { key: 'ahead', label: 'Ahead' },
      { key: 'event', label: 'Objective' },
    ],
    rows: [
      ...data.map((d) => ({ t: d.t, kind: 'lead' as const, d })),
      ...objectives.map((o) => ({ t: o.t, kind: 'obj' as const, o })),
    ]
      .sort((a, b) => a.t - b.t)
      .map((r) =>
        r.kind === 'lead'
          ? {
              t: formatDuration(r.t),
              lead: formatSigned(Math.abs(r.d.lead)).replace('+', ''),
              ahead: r.d.lead > 0 ? teams.amber.name : r.d.lead < 0 ? teams.sapphire.name : 'Even',
              event: '',
            }
          : {
              t: formatDuration(r.t),
              lead: '',
              ahead: '',
              event: `${r.o.label}: taken by ${r.o.side === 'amber' ? teams.amber.name : teams.sapphire.name}`,
            },
      ),
  });

  const legend = $derived([
    { label: `${teams.amber.name} ahead (Amber)`, color: 'var(--amber)', shape: 'square' as const },
    { label: `${teams.sapphire.name} ahead (Sapphire)`, color: 'var(--sapphire)', shape: 'square' as const },
    { label: `Taken by ${teams.amber.name}`, color: 'var(--amber)', shape: 'diamond' as const },
    { label: `Taken by ${teams.sapphire.name}`, color: 'var(--sapphire)', shape: 'circle' as const },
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
    const pts = sidedSeries(data).map((d) => ({ m: d.t / 60, lead: d.lead, side: d.side }));
    const snaps = data.map((d) => ({ m: d.t / 60, lead: d.lead }));
    const width = host.clientWidth || 640;
    const tMax = Math.max(0, ...data.map((d) => d.t));
    const maxAbs = Math.max(...data.map((d) => Math.abs(d.lead)), 1000);
    const yDomain: [number, number] = [-maxAbs * 1.12, maxAbs * 1.12];
    const objs = objectives.map((o) => ({ ...o, m: o.t / 60 }));
    const k = (n: number) => (n === 0 ? '0' : `${n > 0 ? '+' : '−'}${Math.abs(n / 1000)}k`);

    const svg = Plot.plot({
      width,
      height,
      marginLeft: 48,
      marginRight: 12,
      marginTop: 16,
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
        domain: [0, tMax / 60],
        ticks: Array.from({ length: Math.floor(tMax / 300) + 1 }, (_, i) => i * 5),
        tickFormat: (m: number) => `${m}:00`,
        tickSize: 0,
      },
      y: {
        label: null,
        domain: yDomain,
        grid: true,
        tickFormat: k,
        tickSize: 0,
        ticks: 5,
      },
      marks: [
        Plot.gridY({ stroke: c.border, strokeOpacity: 1, ticks: 5 }),
        Plot.areaY(pts, { x: 'm', y: (d: { lead: number }) => Math.max(0, d.lead), fill: c.amber, fillOpacity: 0.22 }),
        Plot.areaY(pts, { x: 'm', y: (d: { lead: number }) => Math.min(0, d.lead), fill: c.sapphire, fillOpacity: 0.22 }),
        Plot.ruleY([0], { stroke: c.strong }),
        Plot.line(pts, {
          x: 'm',
          y: 'lead',
          z: null,
          stroke: 'side',
          strokeWidth: 2,
        }),
        Plot.text(['▲ ' + teams.amber.name + ' ahead'], {
          frameAnchor: 'top-left',
          dx: 6,
          dy: 2,
          fill: c.muted,
          fontWeight: 600,
        }),
        Plot.text(['▼ ' + teams.sapphire.name + ' ahead'], {
          frameAnchor: 'bottom-left',
          dx: 6,
          dy: -2,
          fill: c.muted,
          fontWeight: 600,
        }),
        Plot.ruleX(objs, { x: 'm', y1: yDomain[0], y2: yDomain[1], stroke: c.border, strokeDasharray: '2,3' }),
        Plot.dot(objs, {
          x: 'm',
          y: 0,
          r: 5,
          symbol: (o: Marker) => (o.side === 'amber' ? 'diamond2' : 'circle'),
          fill: (o: Marker) => (o.side === 'amber' ? c.amber : c.sapphire),
          stroke: c.surface,
          strokeWidth: 2,
        }),
        Plot.ruleX(snaps, Plot.pointerX({ x: 'm', stroke: c.muted, strokeOpacity: 0.6 })),
        Plot.dot(snaps, Plot.pointerX({ x: 'm', y: 'lead', r: 4, fill: c.text, stroke: c.surface, strokeWidth: 2 })),
        Plot.tip(
          [...data.map((d) => ({ m: d.t / 60, lead: d.lead, label: '' })), ...objs.map((o) => ({ m: o.m, lead: 0, label: `${o.label} · taken by ${o.side === 'amber' ? teams.amber.name : teams.sapphire.name}` }))],
          Plot.pointerX({
            x: 'm',
            y: 'lead',
            fill: c.s3,
            stroke: c.strong,
            textPadding: 8,
            title: (d: { m: number; lead: number; label: string }) =>
              d.label
                ? `${formatDuration(d.m * 60)}  ${d.label}`
                : `${formatDuration(d.m * 60)}\n${d.lead === 0 ? 'Even' : `${d.lead > 0 ? teams.amber.name : teams.sapphire.name} +${Math.abs(d.lead).toLocaleString('en-US')} souls`}`,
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
  <div class="plot" bind:this={host} style:min-height="{height}px"></div>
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
