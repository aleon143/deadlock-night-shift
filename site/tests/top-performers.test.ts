import { describe, expect, it } from 'vitest';
import type { TopPerformer } from '../src/lib/contracts.gen';
import { allLowSample, groupTopPerformers } from '../src/lib/top-performers';

const row = (metric: string, i: number, n = 2): TopPerformer =>
  ({
    metric_id: metric,
    player: { account_id: i, name: `p${i}` },
    team: null,
    stat: { value: 1, n, unavailable_reason: null },
  }) as unknown as TopPerformer;

describe('groupTopPerformers', () => {
  it('groups by metric in first-seen order and caps at 3', () => {
    const metrics = ['kda', 'souls_per_min', 'damage_per_min', 'healing_per_min'];
    const rows = metrics.flatMap((m, mi) => [0, 1, 2].map((k) => row(m, mi * 10 + k)));
    rows.push(row('kda', 99));
    const groups = groupTopPerformers(rows);
    expect(groups.map((g) => g.metricId)).toEqual(metrics);
    expect(groups.every((g) => g.rows.length === 3)).toBe(true);
    expect(groups[0]?.rows.map((r) => r.player.account_id)).toEqual([0, 1, 2]);
  });
  it('keeps a short group', () => {
    const groups = groupTopPerformers([row('kda', 1)]);
    expect(groups).toHaveLength(1);
    expect(groups[0]?.rows).toHaveLength(1);
  });
});

describe('allLowSample', () => {
  it('is true only when every row is low', () => {
    expect(allLowSample([row('kda', 1), row('kda', 2)])).toBe(true);
    expect(allLowSample([row('kda', 1), row('kda', 2, 12)])).toBe(false);
    expect(allLowSample([])).toBe(false);
  });
});
