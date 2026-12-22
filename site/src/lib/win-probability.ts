/**
 * Display logic for the match page's win-probability chart and key moments (plan F18).
 * The numbers come ready from the export (`win_probability`, `key_moments` in page-match);
 * this module only words and shapes them. Definitions: glossary `win_probability` and
 * `win_probability_swing`.
 */
import type { Lane, ObjectiveKind, PageMatch, Side } from './contracts.gen';
import { sidedSeries } from './chart';
import { formatDuration, formatInt } from './format';

export type WinPoint = { t_s: number; amber: number; lead: number };
export type KeyMoment = PageMatch['key_moments'][number];
export type TeamNames = Record<Side, string>;

export const OBJECTIVE_LABELS: Record<ObjectiveKind, string> = {
  guardian: 'Guardian',
  walker: 'Walker',
  base_guardian: 'Base guardian',
  shrine: 'Shrine',
  patron_phase: 'Patron (first phase)',
  patron: 'Patron',
};
export const LANE_LABELS: Record<Lane, string> = { left: 'Left', center: 'Center', right: 'Right' };

/**
 * A side's chance as a whole percentage: chanceOf(0.6234, 'amber') = 62. Amber's is rounded once
 * and Sapphire's is 100 minus it, so the two always add up to 100 (Codex F6: 0.865 gave 87 + 14).
 */
export function chanceOf(amber: number, side: Side): number {
  const pct = Math.round(amber * 100);
  return side === 'amber' ? pct : 100 - pct;
}

/** A Mid Boss claim counts this long after the kill (page-match `key_moments[].mid_boss[].t_s`). */
export const MID_BOSS_CLAIM_DELAY_S = 10;

/** The side favoured at a point; null when it is exactly even. */
export function favoured(amber: number): Side | null {
  return amber > 0.5 ? 'amber' : amber < 0.5 ? 'sapphire' : null;
}

/** "Team Focus 71%", or "Even (50%)". */
export function pointText(p: Pick<WinPoint, 'amber'>, teams: TeamNames): string {
  const side = favoured(p.amber);
  return side === null ? 'Even (50%)' : `${teams[side]} ${chanceOf(p.amber, side)}%`;
}

/**
 * Chart points in minutes with amber's chance in percent, plus a point where the line crosses
 * 50 %, so the area above and below the midline can be filled in each side's colour. `side` is
 * the colour of the segment that starts at the point (Plot strokes a segment with its first
 * point's value), taken from the segment's midpoint: a crossing point starts the next side's
 * segment (Codex F1). The last point keeps its own side. With `steps` > 1 the line is smoothed
 * first (`smoothSeries`: it never overshoots, so it stays in 0–100 % and crosses 50 % only where
 * the snapshots do).
 */
export function chartPoints(points: readonly WinPoint[], steps = 1): { m: number; pct: number; side: Side }[] {
  return sidedSeries(
    points.map((p) => ({ t: p.t_s, lead: p.amber - 0.5 })),
    steps,
  ).map((p) => ({ m: p.t / 60, pct: (p.lead + 0.5) * 100, side: p.side }));
}

/**
 * Minute ticks every 5, 10, 15 … minutes: the smallest stride whose labels ("40:00", about
 * 31 px at 11 px Inter) keep `minGapPx` apart across `plotWidthPx` (Codex F8).
 */
export function minuteTicks(maxMinutes: number, plotWidthPx: number, minGapPx = 44): number[] {
  const perMinute = plotWidthPx / Math.max(maxMinutes, 1);
  let stride = 5;
  while (stride * perMinute < minGapPx && stride < maxMinutes) stride += 5;
  return Array.from({ length: Math.floor(maxMinutes / stride) + 1 }, (_, i) => i * stride);
}

/** "30:00 – 35:00". */
export function momentWindow(m: Pick<KeyMoment, 'start' | 'end'>): string {
  return `${formatDuration(m.start.t_s)} – ${formatDuration(m.end.t_s)}`;
}

/** "5% → 92%": the favoured side's chance before and after the stretch. */
export function momentChange(m: KeyMoment): string {
  return `${chanceOf(m.start.amber, m.side)}% → ${chanceOf(m.end.amber, m.side)}%`;
}

/**
 * What happened in the stretch, in time order: the kill count first (the favoured side's
 * first), then each destroyed structure and Mid Boss claim with its time and side.
 */
export function momentEvents(m: KeyMoment, teams: TeamNames): string[] {
  const other: Side = m.side === 'amber' ? 'sapphire' : 'amber';
  // Kills by players: non-hero units' kills are left out (export, Codex F2).
  const kills = `Kills ${m.kills[m.side]}–${m.kills[other]}`;
  const timed = [
    ...m.objectives.map((o) => ({
      t: o.t_s,
      text: `${OBJECTIVE_LABELS[o.kind]}${o.lane.value !== null ? ` (${LANE_LABELS[o.lane.value].toLowerCase()})` : ''} to ${teams[o.taken_by_side]}`,
    })),
    // Shown when the claim counts, which is what places it in the stretch (Codex F5).
    ...m.mid_boss.map((b) => ({ t: b.t_s + MID_BOSS_CLAIM_DELAY_S, text: `Mid boss to ${teams[b.claimed_by_side]}` })),
  ].sort((a, b) => a.t - b.t);
  return [kills, ...timed.map((e) => `${formatDuration(e.t)} ${e.text}`)];
}

type MomentPlayer = KeyMoment['top_players'][number];

const count = (n: number, one: string): string => `${n} ${n === 1 ? one : `${one}s`}`;

/** "2 kills · 1 assist" */
export function playerTakedowns(p: Pick<MomentPlayer, 'kills' | 'assists'>): string {
  return `${count(p.kills, 'kill')} · ${count(p.assists, 'assist')}`;
}

/** "+10,836 souls" */
export function playerSouls(p: Pick<MomentPlayer, 'souls'>): string {
  return `${p.souls < 0 ? '−' : '+'}${formatInt(Math.abs(p.souls))} souls`;
}

/** One-sentence summary for the chart's accessible description. */
export function seriesSummary(points: readonly WinPoint[], teams: TeamNames): string {
  const first = points[0];
  const last = points[points.length - 1];
  if (first === undefined || last === undefined) return 'No win probability for this match.';
  // Compared on the exported probabilities, not rounded percentages (Codex F7).
  const peak = (side: Side) =>
    points.reduce((best, p) => ((side === 'amber' ? p.amber > best.amber : p.amber < best.amber) ? p : best), first);
  const parts = (['amber', 'sapphire'] as const).map((side) => {
    const p = peak(side);
    return `${teams[side]} peaked at ${chanceOf(p.amber, side)}% (${formatDuration(p.t_s)})`;
  });
  return `${parts.join('; ')}. Last estimate before the end, at ${formatDuration(last.t_s)}: ${pointText(last, teams)}.`;
}
