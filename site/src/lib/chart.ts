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

export interface TickLayout {
  marginLeft?: number;
  marginRight?: number;
  /** Band padding (Plot's `padding`, applied to inner and outer gaps). */
  padding?: number;
}

/**
 * Pick which band labels to print on a categorical x axis so they do not
 * overlap. Band centres sit one `step` apart, where
 * step = usable / (n + padding) (d3 band scale with equal inner and outer
 * padding) and usable = width - marginLeft - marginRight. Print every k-th
 * label, starting with the first, where k is the smallest stride with
 * k * step >= minGap. Every point keeps its mark and tooltip; only the printed
 * tick labels thin out.
 */
export function thinTicks<T>(labels: readonly T[], width: number, minGap = 110, layout: TickLayout = {}): T[] {
  const { marginLeft = 40, marginRight = 20, padding = 0.4 } = layout;
  const n = labels.length;
  if (n === 0) return [];
  const usable = Math.max(1, width - marginLeft - marginRight);
  const step = usable / (n + padding);
  const k = Math.max(1, Math.ceil(minGap / step - 1e-9));
  return labels.filter((_, i) => i % k === 0);
}

const DATE_IN_LABEL = /\b\d{2}-\d{2}-\d{4}\b/;

/** Short form of a band label for the axis: a label containing an
 * MM-DD-YYYY date becomes that date; otherwise a trailing "Update" is dropped
 * and anything longer than `max` characters is cut with an ellipsis. */
export function shortTick(label: string, max = 12): string {
  const date = DATE_IN_LABEL.exec(label);
  if (date) return date[0];
  const s = label.replace(/\s+update$/i, '').trim();
  return s.length > max ? `${s.slice(0, max - 1).trimEnd()}…` : s;
}

/** Short forms for every label on one axis. A short form shared by two or more
 * distinct labels falls back to the full label, so tick text stays unique. */
export function shortTicks(labels: readonly string[], max = 12): Map<string, string> {
  const unique = [...new Set(labels)];
  const counts = new Map<string, number>();
  for (const l of unique) {
    const sh = shortTick(l, max);
    counts.set(sh, (counts.get(sh) ?? 0) + 1);
  }
  return new Map(unique.map((l) => {
    const sh = shortTick(l, max);
    return [l, (counts.get(sh) ?? 0) > 1 ? l : sh];
  }));
}
