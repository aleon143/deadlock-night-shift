import { describe, expect, it } from 'vitest';
import type { PageRatings } from '../src/lib/contracts.gen';
import { eloExpected, eloStep, ratingHistoryRows, ratingPoints, ratingTableRows, teamRating } from '../src/lib/ratings';

type Team = PageRatings['teams'][number];

const step = (won: boolean, before: number, after: number, opponentBefore: number): Team['history'][number] => ({
  match_id: 1,
  start_time: '2026-12-11T10:31:37Z',
  event: { event_id: 'shift06', name: 'Night Shift #06' },
  series_id: null,
  opponent: { team_id: 'auskr', name: 'AUSKR', logo: null },
  won,
  before,
  after,
  opponent_before: opponentBefore,
});

const focus: Team = {
  rank: 1,
  team: { team_id: 'team-focus', name: 'Team Focus', logo: null },
  rating: 1530.53,
  games: 2,
  wins: 2,
  peak: 1530.53,
  last_change: 14.53,
  last_played: '2026-12-11T11:30:00Z',
  history: [step(true, 1500, 1516, 1500), step(true, 1516, 1530.53, 1484)],
};

describe('Elo step (mirror of dlns.export.elo)', () => {
  it('splits evenly between equal ratings', () => {
    expect(eloExpected(1500, 1500)).toBe(0.5);
    expect(eloStep(1500, 1500, true)).toBe(1516);
    expect(eloStep(1500, 1500, false)).toBe(1484);
  });

  it('matches the hand-checked toy history', () => {
    // B 1484 beats C 1500: E_B = 1 / (1 + 10^(16/400)) = 0.4769904, +16.7363.
    expect(eloStep(1484, 1500, true)).toBeCloseTo(1500.7363, 4);
    expect(eloStep(1500, 1484, false)).toBeCloseTo(1483.2637, 4);
    // Favourite 1516 beats 1484: E = 0.5459219, +14.5305.
    expect(eloStep(1516, 1484, true)).toBeCloseTo(1530.5305, 4);
    // 400 points apart: the underdog expects 1/11.
    expect(eloExpected(1500, 1900)).toBeCloseTo(1 / 11, 12);
  });
});

describe('ratings tables', () => {
  it('table rows link the team and keep numbers sortable', () => {
    const [row] = ratingTableRows([focus]);
    expect(row?.id).toBe('team-focus');
    expect(row?.cells.team).toEqual({ text: 'Team Focus', href: '/team/team-focus/' });
    expect(row?.cells.rating).toBe(1530.53);
    expect(row?.cells.trend).toBe(14.53);
    expect(row?.cells.record).toEqual({ text: '2–0', sort: 2 });
    expect(row?.cells.last).toEqual({ text: '11 Dec 2026', sort: '2026-12-11T11:30:00Z' });
  });

  it('history points and the table alternative, oldest first', () => {
    const points = ratingPoints(focus.history);
    expect(points.map((p) => [p.game, p.after])).toEqual([
      [1, 1516],
      [2, 1530.53],
    ]);
    expect(points[1]?.change).toBeCloseTo(14.53, 10);
    expect(ratingHistoryRows(focus.history)[1]).toEqual({
      game: '2',
      date: '11 Dec 2026',
      event: 'Night Shift #06',
      opponent: 'AUSKR',
      result: 'Won',
      before: '1,516.0',
      after: '1,530.5',
      change: '+14.5',
    });
  });

  it('finds a team or returns null', () => {
    const page = { teams: [focus] } as unknown as PageRatings;
    expect(teamRating(page, 'team-focus')).toBe(focus);
    expect(teamRating(page, 'nobody')).toBeNull();
  });
});
