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
 * Smooth a series for drawing: a monotone cubic (Steffen 1990, the curve d3
 * calls monotoneX) sampled `steps` times per interval. It passes through every
 * snapshot and never overshoots them: each interval stays between its two end
 * values, so the line keeps to the data's range and only crosses zero where
 * the snapshots do. Only the drawn line changes; tips and tables keep the
 * snapshots.
 */
export function smoothSeries(
  points: readonly SoulLeadPoint[],
  steps = 16,
): SoulLeadPoint[] {
  const n = points.length;
  if (n < 3 || steps <= 1) return points.map((p) => ({ t: p.t, lead: p.lead }));
  const x = points.map((p) => p.t);
  const y = points.map((p) => p.lead);
  const at = (arr: number[], i: number) => arr[i] ?? 0;
  const h = x.slice(1).map((xi, i) => xi - at(x, i));
  const s = h.map((hi, i) => (hi === 0 ? 0 : (at(y, i + 1) - at(y, i)) / hi));
  // Tangents: end tangents are the end secants; inside, Steffen's limiter.
  const m = y.map((_, i) => {
    if (i === 0) return at(s, 0);
    if (i === n - 1) return at(s, n - 2);
    const [s0, s1, h0, h1] = [at(s, i - 1), at(s, i), at(h, i - 1), at(h, i)];
    const p = h0 + h1 === 0 ? 0 : (s0 * h1 + s1 * h0) / (h0 + h1);
    return (
      (Math.sign(s0) + Math.sign(s1)) *
      Math.min(Math.abs(s0), Math.abs(s1), 0.5 * Math.abs(p))
    );
  });
  const out: SoulLeadPoint[] = [];
  for (let i = 0; i < n - 1; i++) {
    const [x0, y0, y1, hi, m0, m1] = [
      at(x, i),
      at(y, i),
      at(y, i + 1),
      at(h, i),
      at(m, i),
      at(m, i + 1),
    ];
    out.push({ t: x0, lead: y0 });
    for (let k = 1; k < steps; k++) {
      const u = k / steps;
      const u2 = u * u;
      const u3 = u2 * u;
      const lead =
        (2 * u3 - 3 * u2 + 1) * y0 +
        (u3 - 2 * u2 + u) * hi * m0 +
        (-2 * u3 + 3 * u2) * y1 +
        (u3 - u2) * hi * m1;
      out.push({ t: x0 + u * hi, lead });
    }
  }
  out.push({ t: at(x, n - 1), lead: at(y, n - 1) });
  return out;
}

/**
 * Smooth, split at zero, and give each point the side of the segment it
 * starts (by the segment's midpoint), so a line coloured by `side` changes
 * colour exactly on the baseline.
 */
export function sidedSeries(
  points: readonly SoulLeadPoint[],
  steps = 16,
): (SoulLeadPoint & { side: 'amber' | 'sapphire' })[] {
  const split = splitAtZero(smoothSeries(points, steps));
  return split.map((p, i) => {
    const next = split[i + 1];
    const mid = next === undefined ? p.lead : (p.lead + next.lead) / 2;
    return { t: p.t, lead: p.lead, side: mid >= 0 ? 'amber' : 'sapphire' };
  });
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
