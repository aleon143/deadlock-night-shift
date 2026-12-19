import { describe, expect, it } from 'vitest';
import type { PageEvent } from '../src/lib/contracts.gen';
import { latestEventPanel } from '../src/lib/latest-event';

const team = (id: string) => ({ team_id: id, name: `Team ${id}` });
const row = (id: string, rank: number, w: number, l: number) => ({
  rank,
  team: team(id),
  series_wins: w,
  series_losses: l,
  game_wins: 0,
  game_losses: 0,
  game_diff: 0,
});
const series = (region: string, stage: string, a: string, b: string, sa: number, sb: number, winner: string | null) => ({
  series_id: `${region}-${stage}-${a}${b}`,
  region,
  stage,
  team_a: team(a),
  team_b: team(b),
  score: { team_a: sa, team_b: sb },
  winner: winner ? team(winner) : null,
  first_start_time: '2026-01-01T00:00:00Z',
});
const pick = (id: number, n: number) => ({ hero: { hero_id: id, name: `Hero ${id}`, portrait: `p${id}.webp` }, pick_rate: { numerator: n } });

const event = (over: Record<string, unknown> = {}) =>
  ({
    event: { event_id: 'ev', name: 'Event' },
    start_date: '2026-01-01',
    end_date: '2026-01-09',
    standings: [
      { region: 'EU', rows: [row('b', 2, 1, 2), row('a', 1, 2, 1)] },
      { region: 'NA', rows: [row('c', 1, 3, 0)] },
    ],
    series: [series('EU', 'finals', 'a', 'b', 1, 3, 'b'), series('NA', 'finals', 'c', 'd', 3, 2, 'c')],
    hero_picks: [pick(5, 4), pick(2, 9), pick(8, 4), pick(1, 4), pick(3, 1)],
    ...over,
  }) as unknown as PageEvent;

describe('latestEventPanel', () => {
  it('lists a leader and final per region', () => {
    const p = latestEventPanel(event());
    expect(p?.event).toEqual({ id: 'ev', name: 'Event', start: '2026-01-01', end: '2026-01-09' });
    expect(p?.regions.map((r) => [r.region, r.leader.team_id])).toEqual([['EU', 'a'], ['NA', 'c']]);
    expect(p?.regions[0]?.leader).toMatchObject({ series_wins: 2, series_losses: 1 });
    expect(p?.regions[0]?.final).toEqual({ winner: 'Team b', loser: 'Team a', score: [3, 1] });
    expect(p?.regions[1]?.final).toEqual({ winner: 'Team c', loser: 'Team d', score: [3, 2] });
  });

  it('has no final without a decided finals series, but keeps the leader', () => {
    const p = latestEventPanel(event({ series: [series('EU', 'other', 'a', 'b', 2, 0, 'a'), series('NA', 'finals', 'c', 'd', 1, 1, null)] }));
    expect(p?.regions.map((r) => r.final)).toEqual([null, null]);
    expect(p?.regions[0]?.leader.name).toBe('Team a');
  });

  it('has no heroes without hero picks', () => {
    expect(latestEventPanel(event({ hero_picks: [] }))?.heroes).toEqual([]);
  });

  it('is null without standings and picks', () => {
    expect(latestEventPanel(event({ standings: [], hero_picks: [] }))).toBeNull();
  });

  it('keeps the top 3 heroes by picks, ties to the lower hero id', () => {
    expect(latestEventPanel(event())?.heroes.map((h) => h.hero_id)).toEqual([2, 1, 5]);
  });
});
