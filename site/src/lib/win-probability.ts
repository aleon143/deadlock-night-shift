/**
 * Display logic for the match page's win-probability chart and key moments (plan F18).
 * The numbers come ready from the export (`win_probability`, `key_moments` in page-match);
 * this module only words and shapes them. Definitions: glossary `win_probability` and
 * `win_probability_swing`.
 */
import type { Lane, ObjectiveKind, PageMatch, Side } from './contracts.gen';
import { splitAtZero } from './chart';
import { formatDuration } from './format';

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

/** A side's chance as a whole percentage: chanceOf(0.6234, 'amber') = 62. */
export function chanceOf(amber: number, side: Side): number {
  return Math.round((side === 'amber' ? amber : 1 - amber) * 100);
}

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
 * 50 %, so the area above and below the midline can be filled in each side's colour.
 */
export function chartPoints(points: readonly WinPoint[]): { m: number; pct: number }[] {
  return splitAtZero(points.map((p) => ({ t: p.t_s, lead: p.amber - 0.5 }))).map((p) => ({
    m: p.t / 60,
    pct: (p.lead + 0.5) * 100,
  }));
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
  const kills = `Kills ${m.kills[m.side]}–${m.kills[other]}`;
  const timed = [
    ...m.objectives.map((o) => ({
      t: o.t_s,
      text: `${OBJECTIVE_LABELS[o.kind]}${o.lane.value !== null ? ` (${LANE_LABELS[o.lane.value].toLowerCase()})` : ''} to ${teams[o.taken_by_side]}`,
    })),
    ...m.mid_boss.map((b) => ({ t: b.t_s, text: `Mid boss to ${teams[b.claimed_by_side]}` })),
  ].sort((a, b) => a.t - b.t);
  return [kills, ...timed.map((e) => `${formatDuration(e.t)} ${e.text}`)];
}

/** One-sentence summary for the chart's accessible description. */
export function seriesSummary(points: readonly WinPoint[], teams: TeamNames): string {
  const first = points[0];
  const last = points[points.length - 1];
  if (first === undefined || last === undefined) return 'No win probability for this match.';
  const peak = (side: Side) =>
    points.reduce((best, p) => (chanceOf(p.amber, side) > chanceOf(best.amber, side) ? p : best), first);
  const parts = (['amber', 'sapphire'] as const).map((side) => {
    const p = peak(side);
    return `${teams[side]} peaked at ${chanceOf(p.amber, side)}% (${formatDuration(p.t_s)})`;
  });
  return `${parts.join('; ')}. Last estimate before the end, at ${formatDuration(last.t_s)}: ${pointText(last, teams)}.`;
}
