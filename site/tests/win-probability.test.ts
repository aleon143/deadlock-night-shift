import { describe, expect, it } from 'vitest';
import {
  chanceOf,
  chartPoints,
  minuteTicks,
  favoured,
  momentChange,
  momentEvents,
  momentWindow,
  pointText,
  seriesSummary,
  playerSouls,
  playerTakedowns,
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
  top_players: [
    {
      player: { account_id: 1, name: 'broky', name_source: 'steam' },
      hero: { hero_id: 2, name: 'Venator', portrait: null },
      kills: 2,
      assists: 1,
      souls: 9379,
    },
  ],
};

describe('win probability', () => {
  it('words a chance for each side', () => {
    expect(chanceOf(0.6234, 'amber')).toBe(62);
    expect(chanceOf(0.6234, 'sapphire')).toBe(38);
    expect(favoured(0.5)).toBeNull();
    expect(favoured(0.51)).toBe('amber');
    expect(pointText({ amber: 0.0787 }, teams)).toBe('Team Focus 92%');
    expect(pointText({ amber: 0.5 }, teams)).toBe('Even (50%)');
    // Codex F6: the two sides always add up to 100.
    expect(chanceOf(0.865, 'amber') + chanceOf(0.865, 'sapphire')).toBe(100);
    expect(chanceOf(0.135, 'amber') + chanceOf(0.135, 'sapphire')).toBe(100);
  });

  it('adds a point where the line crosses 50%', () => {
    const pts = chartPoints([
      { t_s: 0, amber: 0.5, lead: 0 },
      { t_s: 180, amber: 0.7, lead: 100 },
      { t_s: 360, amber: 0.2, lead: -50 },
    ]);
    expect(pts.map((p) => [p.m, Math.round(p.pct * 100) / 100, p.side])).toEqual([
      [0, 50, 'amber'],
      [3, 70, 'amber'],
      [4.2, 50, 'sapphire'], // 180 + 180 * 0.2 / (0.2 + 0.3) = 252 s; starts the falling segment
      [6, 20, 'sapphire'],
    ]);
  });

  it('colours each segment by the side it favours, in both crossing directions (Codex F1)', () => {
    const down = chartPoints([
      { t_s: 0, amber: 0.5, lead: 0 },
      { t_s: 180, amber: 0.4, lead: 0 },
      { t_s: 360, amber: 0.6, lead: 0 },
    ]);
    // 0.5 -> 0.4 is sapphire's; the crossing at 270 s starts amber's rising segment.
    expect(down.map((p) => [p.m * 60, p.side])).toEqual([
      [0, 'sapphire'],
      [180, 'sapphire'],
      [270, 'amber'],
      [360, 'amber'],
    ]);
  });

  it('thins minute ticks so labels do not overlap (Codex F8)', () => {
    expect(minuteTicks(40, 1000)).toEqual([0, 5, 10, 15, 20, 25, 30, 35, 40]);
    // 50 minutes in 257 px (375 px phone): every 10 minutes leaves 51 px.
    expect(minuteTicks(50, 257)).toEqual([0, 10, 20, 30, 40, 50]);
    expect(minuteTicks(40, 150)).toEqual([0, 15, 30]);
  });

  it('describes a key moment from the favoured side', () => {
    expect(momentWindow(moment)).toBe('30:00 – 35:00');
    expect(momentChange(moment)).toBe('5% → 92%');
    expect(momentEvents(moment, teams)).toEqual([
      'Kills 5–0',
      '32:33 Walker (right) to Team Focus',
      '33:31 Mid boss to Team Focus', // kill at 33:21, counts at 33:31 (Codex F5)
      '33:50 Shrine to Team Focus',
    ]);
  });

  it('words what a player did', () => {
    expect(moment.top_players.map(playerTakedowns)).toEqual(['2 kills · 1 assist']);
    expect(playerTakedowns({ kills: 1, assists: 0 })).toBe('1 kill · 0 assists');
    expect(playerSouls({ souls: 9379 })).toBe('+9,379 souls');
    expect(playerSouls({ souls: -120 })).toBe('−120 souls');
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
    // Codex F7: the peak is the highest probability, not the first that rounds to the same %.
    const close = [
      { t_s: 0, amber: 0.5, lead: 0 },
      { t_s: 540, amber: 0.4951, lead: 0 },
    ];
    expect(seriesSummary(close, teams)).toContain('Team Focus peaked at 50% (9:00)');
  });
});
