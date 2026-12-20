import type { SoulLeadPoint } from '../fixtures/types';

/**
 * Insert a zero-lead point wherever the series changes sign, so the amber
 * (positive) and sapphire (negative) areas meet exactly on the baseline.
 */
export function splitAtZero(points: readonly SoulLeadPoint[]): SoulLeadPoint[] {
  const out: SoulLeadPoint[] = [];
  let prev: SoulLeadPoint | undefined;
  for (const p of points) {
    if (prev && prev.lead !== 0 && p.lead !== 0 && Math.sign(prev.lead) !== Math.sign(p.lead)) {
      const t = prev.t + ((p.t - prev.t) * Math.abs(prev.lead)) / (Math.abs(prev.lead) + Math.abs(p.lead));
      out.push({ t, lead: 0 });
    }
    out.push(p);
    prev = p;
  }
  return out;
}

/**
 * Pick which band labels to print on a categorical x axis so they do not
 * overlap: at most one label per `minGap` pixels, evenly spaced, always
 * starting with the first. Every point keeps its mark and tooltip; only the
 * printed tick labels thin out.
 */
export function thinTicks<T>(labels: readonly T[], width: number, minGap = 110): T[] {
  const fit = Math.max(1, Math.floor(width / minGap));
  if (labels.length <= fit) return [...labels];
  const step = Math.ceil(labels.length / fit);
  return labels.filter((_, i) => i % step === 0);
}

/** Short form of a band label for the axis: drops a trailing "Update" and
 * cuts anything longer than `max` characters with an ellipsis. */
export function shortTick(label: string, max = 12): string {
  const s = label.replace(/\s+update$/i, '').trim();
  return s.length > max ? `${s.slice(0, max - 1).trimEnd()}…` : s;
}
