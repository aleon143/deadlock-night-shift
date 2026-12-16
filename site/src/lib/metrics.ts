/**
 * Formula module (§7 "one formula implementation"). Phase 1 seeds it with the
 * Wilson interval used by StatTile; later phases add ratio-of-sums metrics.
 */

/** Wilson score interval for a binomial proportion. Returns null when n = 0. */
export function wilson(successes: number, n: number, z = 1.96): [number, number] | null {
  if (n <= 0) return null;
  const p = successes / n;
  const z2 = z * z;
  const denom = 1 + z2 / n;
  const centre = p + z2 / (2 * n);
  const margin = z * Math.sqrt((p * (1 - p)) / n + z2 / (4 * n * n));
  return [Math.max(0, (centre - margin) / denom), Math.min(1, (centre + margin) / denom)];
}

/** Default minimum games before a rate is shown without a low-sample flag. */
export const LOW_SAMPLE_GAMES = 10;
