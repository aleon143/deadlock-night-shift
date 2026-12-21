import { describe, expect, it } from 'vitest';
import { sidedSeries, smoothSeries } from '../src/lib/chart';
import { chartPoints } from '../src/lib/win-probability';

const snaps = [
  { t: 0, lead: 0 },
  { t: 180, lead: 900 },
  { t: 360, lead: 1100 },
  { t: 540, lead: -400 },
  { t: 720, lead: -350 },
  { t: 900, lead: 2600 },
];

describe('smoothSeries', () => {
  it('passes through every snapshot', () => {
    const out = smoothSeries(snaps, 8);
    for (const s of snaps) expect(out).toContainEqual(s);
    expect(out).toHaveLength((snaps.length - 1) * 8 + 1);
  });

  it('never overshoots: each interval stays between its two snapshots', () => {
    const out = smoothSeries(snaps, 16);
    for (const [a, b] of snaps
      .slice(1)
      .map((b, i) => [snaps[i] ?? b, b] as const)) {
      const lo = Math.min(a.lead, b.lead) - 1e-9;
      const hi = Math.max(a.lead, b.lead) + 1e-9;
      const inside = out.filter((p) => p.t >= a.t && p.t <= b.t);
      expect(inside.every((p) => p.lead >= lo && p.lead <= hi)).toBe(true);
      // and moves one way only (monotone), so a flat stretch stays flat
      const d = inside
        .slice(1)
        .map((p, k) => p.lead - (inside[k]?.lead ?? p.lead));
      expect(d.every((x) => x >= -1e-9) || d.every((x) => x <= 1e-9)).toBe(
        true,
      );
    }
  });

  it('leaves short series and steps = 1 as they are', () => {
    expect(smoothSeries(snaps.slice(0, 2))).toEqual(snaps.slice(0, 2));
    expect(smoothSeries(snaps, 1)).toEqual(snaps);
  });
});

describe('sidedSeries', () => {
  it("changes side only on the baseline, at the snapshots' crossings", () => {
    const out = sidedSeries(snaps);
    const changes = out.filter((p, i) => i > 0 && p.side !== out[i - 1]?.side);
    expect(changes.map((p) => p.lead)).toEqual([0, 0]);
    const [first, second] = changes.map((p) => p.t);
    expect(first).toBeGreaterThan(360);
    expect(first).toBeLessThan(540);
    expect(second).toBeGreaterThan(720);
    expect(second).toBeLessThan(900);
  });
});

describe('chartPoints smoothed', () => {
  it('stays within 0-100 % even for sharp swings', () => {
    const pts = chartPoints(
      [
        { t_s: 0, amber: 0.5, lead: 0 },
        { t_s: 120, amber: 0.02, lead: 0 },
        { t_s: 240, amber: 0.99, lead: 0 },
        { t_s: 360, amber: 1, lead: 0 },
      ],
      16,
    );
    expect(pts.every((p) => p.pct >= 0 && p.pct <= 100)).toBe(true);
    expect(pts.length).toBeGreaterThan(40);
  });
});
