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
