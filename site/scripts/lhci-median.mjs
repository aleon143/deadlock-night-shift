// The median LHCI's 'median' aggregation uses: the middle value, or the mean of the two middle
// values for an even number of runs. Shared by lhci-summary.mjs and its test (Codex phase 6 r2).
export function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 1 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}
