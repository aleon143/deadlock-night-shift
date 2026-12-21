import { describe, expect, it } from 'vitest';
import {
  chanceOf,
  chartPoints,
  favoured,
  momentChange,
  momentEvents,
  momentWindow,
  pointText,
  seriesSummary,
  type KeyMoment,
} from '../src/lib/win-probability';

const teams = { amber: 'AUSKR', sapphire: 'Team Focus' };

// Match 152324662's first key moment (contracts/examples/page-match.json).
const moment: KeyMoment = {
  rank: 1,
  side: 'sapphire',
  swing_pp: 87,
  start: { t_s: 1800, amber: 0.9452, lead: 16789 },
  end: { t_s: 2100, amber: 0.0787, lead: -17459 },
  kills: { amber: 0, sapphire: 5 },
  objectives: [
    { kind: 'walker', lane: { value: 'right' }, taken_by_side: 'sapphire', t_s: 1953 },
    { kind: 'shrine', lane: { value: null, unavailable_reason: 'not_applicable' }, taken_by_side: 'sapphire', t_s: 2030 },
  ],
  mid_boss: [{ claimed_by_side: 'sapphire', t_s: 2001 }],
};

describe('win probability', () => {
  it('words a chance for each side', () => {
    expect(chanceOf(0.6234, 'amber')).toBe(62);
    expect(chanceOf(0.6234, 'sapphire')).toBe(38);
    expect(favoured(0.5)).toBeNull();
    expect(favoured(0.51)).toBe('amber');
    expect(pointText({ amber: 0.0787 }, teams)).toBe('Team Focus 92%');
    expect(pointText({ amber: 0.5 }, teams)).toBe('Even (50%)');
  });

  it('adds a point where the line crosses 50%', () => {
    const pts = chartPoints([
      { t_s: 0, amber: 0.5, lead: 0 },
      { t_s: 180, amber: 0.7, lead: 100 },
      { t_s: 360, amber: 0.2, lead: -50 },
    ]);
    expect(pts.map((p) => [p.m, Math.round(p.pct * 100) / 100])).toEqual([
      [0, 50],
      [3, 70],
      [4.2, 50], // 180 + 180 * 0.2 / (0.2 + 0.3) = 252 s
      [6, 20],
    ]);
  });

  it('describes a key moment from the favoured side', () => {
    expect(momentWindow(moment)).toBe('30:00 – 35:00');
    expect(momentChange(moment)).toBe('5% → 92%');
    expect(momentEvents(moment, teams)).toEqual([
      'Kills 5–0',
      '32:33 Walker (right) to Team Focus',
      '33:21 Mid boss to Team Focus',
      '33:50 Shrine to Team Focus',
    ]);
  });

  it('summarises the series', () => {
    const points = [
      { t_s: 0, amber: 0.5, lead: 0 },
      { t_s: 1800, amber: 0.9452, lead: 16789 },
      { t_s: 2100, amber: 0.0787, lead: -17459 },
    ];
    expect(seriesSummary(points, teams)).toBe(
      'AUSKR peaked at 95% (30:00); Team Focus peaked at 92% (35:00). Last estimate before the end, at 35:00: Team Focus 92%.',
    );
    expect(seriesSummary([], teams)).toBe('No win probability for this match.');
  });
});
