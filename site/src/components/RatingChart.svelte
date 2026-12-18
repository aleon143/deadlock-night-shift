<script lang="ts">
  /**
   * A team's Elo rating after each of its eligible games: a line with a dot per game (filled for
   * a win, hollow for a loss) and a dashed reference at the 1500 start. The table alternative
   * lists every game with the rating before and after.
   */
  import { onMount } from 'svelte';
  import { formatDecimal, formatSigned } from '../lib/format';
  import { INITIAL_RATING, ratingHistoryRows, ratingPoints, type RatingStep } from '../lib/ratings';
  import ChartFrame from './ChartFrame.svelte';
  import EmptyState from './EmptyState.svelte';
  import LoadingState from './LoadingState.svelte';

  interface Props {
    history: RatingStep[];
    title?: string;
    footnote?: string;
    height?: number;
  }
  let { history, title = 'Rating history', footnote, height = 240 }: Props = $props();

  let host: HTMLDivElement | undefined = $state();
  let ready = $state(false);

  const points = $derived(ratingPoints(history));
  const summary = $derived.by(() => {
    if (points.length === 0) return 'No rated game yet.';
    const afters = points.map((p) => p.after);
    const last = points[points.length - 1] as (typeof points)[number];
    return (
      `Rating after each of ${points.length} game${points.length === 1 ? '' : 's'}, from a start of ${INITIAL_RATING}: ` +
      `now ${formatDecimal(last.after, 0)}, lowest ${formatDecimal(Math.min(...afters), 0)}, highest ${formatDecimal(Math.max(...afters), 0)}.`
    );
  });
  const table = $derived({
    columns: [
      { key: 'game', label: 'Game', align: 'end' as const },
      { key: 'date', label: 'Date' },
      { key: 'event', label: 'Event' },
      { key: 'opponent', label: 'Opponent' },
      { key: 'result', label: 'Result' },
      { key: 'before', label: 'Before', align: 'end' as const },
      { key: 'after', label: 'After', align: 'end' as const },
      { key: 'change', label: 'Change', align: 'end' as const },
    ],
    rows: ratingHistoryRows(history),
  });
  const legend = [
    { label: 'Rating after the game', color: 'var(--accent)', shape: 'line' as const },
    { label: 'Win (filled) / loss (hollow)', color: 'var(--accent)', shape: 'circle' as const },
    { label: `Start (${INITIAL_RATING})`, color: 'var(--border-strong)', shape: 'line' as const },
  ];

  async function draw() {
    if (!host || points.length === 0 || (ready && host.clientWidth === 0)) return;
    const Plot = await import('../lib/plot');
    const css = getComputedStyle(document.documentElement);
    const v = (name: string) => css.getPropertyValue(name).trim();
    const values = [INITIAL_RATING, ...points.map((p) => p.after)];
    const pad = 10;
    const data = [{ game: 0, after: INITIAL_RATING }, ...points];
    const svg = Plot.plot({
      width: host.clientWidth || 640,
      height,
      marginLeft: 48,
      marginBottom: 36,
      style: {
        background: 'transparent',
        color: v('--text-muted'),
        fontFamily: 'Inter, system-ui, sans-serif',
        fontSize: '11px',
        fontVariantNumeric: 'tabular-nums',
      },
      x: { label: 'Game', domain: [0, points.length], tickSize: 0, ticks: Math.min(points.length, 8), tickFormat: 'd' },
      y: {
        label: null,
        domain: [Math.min(...values) - pad, Math.max(...values) + pad],
        tickSize: 0,
        nice: true,
      },
      marks: [
        Plot.gridY({ stroke: v('--border'), strokeOpacity: 1 }),
        Plot.ruleY([INITIAL_RATING], { stroke: v('--border-strong'), strokeDasharray: '3,3' }),
        Plot.line(data, { x: 'game', y: 'after', stroke: v('--accent'), strokeWidth: 2 }),
        Plot.dot(points, {
          x: 'game',
          y: 'after',
          r: 4,
          stroke: v('--accent'),
          strokeWidth: 1.5,
          fill: (d: (typeof points)[number]) => (d.won ? v('--accent') : v('--bg')),
        }),
        Plot.tip(
          points,
          Plot.pointerX({
            x: 'game',
            y: 'after',
            fill: v('--surface-3'),
            stroke: v('--border-strong'),
            title: (d: (typeof points)[number]) =>
              `Game ${d.game} · ${d.date}\n${d.won ? 'Won' : 'Lost'} vs ${d.opponent}\n` +
              `${formatDecimal(d.before, 1)} → ${formatDecimal(d.after, 1)} (${formatSigned(d.change, 1)})`,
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
  {#if points.length === 0}
    <EmptyState title="No rating yet" message="This team has no eligible game, so it has no rating." />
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
