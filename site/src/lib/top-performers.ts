/** Home top performers: one group per stat, the leaders first (the export already ranks). */
import type { TopPerformer } from './contracts.gen';

export interface PerformerGroup {
  metricId: string;
  rows: TopPerformer[];
}

/** Groups by `metric_id` in first-seen order, keeps input order, caps each group. */
export function groupTopPerformers(rows: TopPerformer[], perMetric = 3): PerformerGroup[] {
  const groups = new Map<string, PerformerGroup>();
  for (const row of rows) {
    let g = groups.get(row.metric_id);
    if (!g) {
      g = { metricId: row.metric_id, rows: [] };
      groups.set(row.metric_id, g);
    }
    if (g.rows.length < perMetric) g.rows.push(row);
  }
  return [...groups.values()];
}

