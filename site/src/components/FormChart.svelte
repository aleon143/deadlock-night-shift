<script lang="ts">
  /**
   * Win rate per event with its 95% Wilson interval: a dot and an interval rule per event, on
   * a 0–100% axis with a 50% reference. Events without a rate are left out of the plot and
   * listed with their reason in the table alternative.
   */
  import { onMount } from 'svelte';
  import type { FormPoint } from '../lib/entity-tables';
  import { shortTicks, thinTicks } from '../lib/chart';
  import { formatInt, formatPercent } from '../lib/format';
  import ChartFrame from './ChartFrame.svelte';
  import EmptyState from './EmptyState.svelte';
  import LoadingState from './LoadingState.svelte';

  interface Props {
    points: FormPoint[];
    title?: string;
    footnote?: string;
    height?: number;
    /** What each point is, for the summary and the table header (e.g. "patch"). */
    unit?: string;
    /** Header of the sample-size column (e.g. "Picks"). */
    countLabel?: string;
  }
  let { points, title = 'Form by event', footnote, height = 220, unit = 'event', countLabel = 'Games' }: Props = $props();
  const unitTitle = $derived(unit.charAt(0).toUpperCase() + unit.slice(1));

  let host: HTMLDivElement | undefined = $state();
  let ready = $state(false);

  const plotted = $derived(points.filter((p) => p.winRate !== null));
  const summary = $derived(
    plotted.length === 0
      ? `No ${unit} has a win rate yet.`
      : `Win rate in ${plotted.length} ${plotted.length === 1 ? unit : unit === 'patch' ? 'patches' : `${unit}s`}, from ` +
          `${formatPercent(Math.min(...plotted.map((p) => p.winRate ?? 0)), 0)} to ` +
          `${formatPercent(Math.max(...plotted.map((p) => p.winRate ?? 0)), 0)}.`,
  );
  const table = $derived({
    columns: [
      { key: 'event', label: unitTitle },
      { key: 'games', label: countLabel, align: 'end' as const },
      ...(points.some((p) => p.pick)
        ? [
            { key: 'matches', label: 'Matches', align: 'end' as const },
            { key: 'pick', label: 'Pick rate', align: 'end' as const },
          ]
        : []),
      { key: 'wr', label: 'Win rate', align: 'end' as const },
      { key: 'ci', label: '95% interval', align: 'end' as const },
      { key: 'kda', label: 'KDA', align: 'end' as const },
    ],
    rows: points.map((p) => ({
      event: p.href ? { text: p.label, href: p.href } : p.label,
      games: formatInt(p.games),
      ...(p.pick ? { matches: formatInt(p.pick.matches), pick: p.pick.rate } : {}),
      wr: p.reason ?? formatPercent(p.winRate),
      ci: p.low === null || p.high === null ? '—' : `${formatPercent(p.low, 0)}–${formatPercent(p.high, 0)}`,
      kda: p.kda,
    })),
  });
  const legend = [
    { label: 'Win rate', color: 'var(--accent)', shape: 'circle' as const },
    { label: '95% interval', color: 'var(--text-muted)', shape: 'line' as const },
  ];

  async function draw() {
    if (!host || plotted.length === 0 || (ready && host.clientWidth === 0)) return;
    const Plot = await import('../lib/plot');
    const css = getComputedStyle(document.documentElement);
    const v = (name: string) => css.getPropertyValue(name).trim();
    const data = plotted.map((p) => ({ ...p, wr: (p.winRate ?? 0) * 100, lo: (p.low ?? 0) * 100, hi: (p.high ?? 0) * 100 }));
    const width = host.clientWidth || 640;
    const domain = data.map((d) => d.label);
    const margins = { marginLeft: 40, marginRight: 20 };
    const ticks = thinTicks(domain, width, unit === 'patch' ? 90 : 130, { ...margins, padding: 0.4 });
    const shorts = shortTicks(ticks);
    const svg = Plot.plot({
      width,
      height,
      marginLeft: margins.marginLeft,
      marginRight: margins.marginRight,
      marginBottom: 36,
      style: {
        background: 'transparent',
        color: v('--text-muted'),
        fontFamily: 'Inter, system-ui, sans-serif',
        fontSize: '11px',
        fontVariantNumeric: 'tabular-nums',
      },
      x: { label: null, domain, ticks, tickFormat: (l: string) => (unit === 'patch' ? (shorts.get(l) ?? l) : l), tickSize: 0, type: 'band', padding: 0.4 },
      y: { label: null, domain: [0, 100], ticks: [0, 25, 50, 75, 100], tickFormat: (t: number) => `${t}%`, tickSize: 0 },
      marks: [
        Plot.gridY({ stroke: v('--border'), strokeOpacity: 1, ticks: [0, 25, 50, 75, 100] }),
        Plot.ruleY([50], { stroke: v('--border-strong'), strokeDasharray: '3,3' }),
        Plot.ruleX(data, { x: 'label', y1: 'lo', y2: 'hi', stroke: v('--text-muted'), strokeWidth: 2 }),
        Plot.dot(data, { x: 'label', y: 'wr', r: 5, fill: v('--accent'), stroke: v('--bg'), strokeWidth: 1.5 }),
        Plot.tip(
          data,
          Plot.pointerX({
            x: 'label',
            y: 'wr',
            fill: v('--surface-3'),
            stroke: v('--border-strong'),
            title: (d: (typeof data)[number]) =>
              `${d.label}\n${formatPercent(d.winRate)} (${formatPercent(d.low, 0)}–${formatPercent(d.high, 0)})\n${d.games} ${countLabel.toLowerCase()}`,
          }),
        ),
      ],
    });
    // Plot owns the host's contents; Svelte renders no children there.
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
  {#if plotted.length === 0}
    <EmptyState title="No form to chart" message={`No ${unit} here has a counted game with a win rate.`} />
  {:else}
    <div class="plot" bind:this={host} style:min-height="{height}px"></div>
    {#if !ready}
      <div class="placeholder"><LoadingState variant="chart" label="Drawing chart" /></div>
    {/if}
  {/if}
</ChartFrame>

<style>
  .plot {
    width: 100%;
  }
  .placeholder {
    margin-top: calc(var(--space-4) * -1);
  }
  .plot :global(g[aria-label='tip']) {
    color: var(--text);
  }
</style>
