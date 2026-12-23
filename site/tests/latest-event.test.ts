import { describe, expect, it } from 'vitest';
import type { PageEvent } from '../src/lib/contracts.gen';
import { latestEventPanel } from '../src/lib/latest-event';

const mvp = (name: string, over: Record<string, unknown> = {}) => ({
  player: { account_id: 1, name, name_source: 'steam' },
  team: { team_id: 'a', name: 'Team a', logo: null },
  match_mvps: 2,
  games: 3,
  estimated: false,
  heroes: [],
  kills: 20,
  deaths: 11,
  assists: 52,
  ...over,
});
const pick = (id: number, n: number) => ({ hero: { hero_id: id, name: `Hero ${id}`, portrait: `p${id}.webp` }, pick_rate: { numerator: n } });
const event = (regions: unknown[], hero_picks: unknown[] = [pick(5, 4), pick(2, 9), pick(8, 4), pick(1, 4), pick(3, 1)]) =>
  ({
    event: { event_id: 'ev', name: 'Event' },
    start_date: '2026-01-01',
    end_date: '2026-01-09',
    recap: { regions, biggest_comeback: null, best_games: [] },
    hero_picks,
  }) as unknown as PageEvent;

describe('latestEventPanel', () => {
  it('names each region\'s MVP with team, share and K/D/A, and no result', () => {
    const p = latestEventPanel(event([{ region: 'EU', final: null, mvp: mvp('One') }, { region: 'NA', final: null, mvp: mvp('Two', { estimated: true }) }]));
    expect(p?.event).toEqual({ id: 'ev', name: 'Event', start: '2026-01-01', end: '2026-01-09' });
    expect(p?.mvps).toEqual([
      { region: 'EU', name: 'One', team: 'Team a', estimated: false, share: 'Match MVP in 2 of 3 games', kda: '20 / 11 / 52' },
      { region: 'NA', name: 'Two', team: 'Team a', estimated: true, share: 'Match MVP in 2 of 3 games', kda: '20 / 11 / 52' },
    ]);
  });

  it('leaves out a region without an MVP yet and keeps the heroes', () => {
    const p = latestEventPanel(event([{ region: 'EU', final: null, mvp: null }, { region: 'NA', final: null, mvp: mvp('Two') }]));
    expect(p?.mvps.map((m) => m.region)).toEqual(['NA']);
    expect(latestEventPanel(event([{ region: 'EU', final: null, mvp: null }]))?.heroes).toHaveLength(3);
  });

  it('is null with neither an MVP nor hero picks', () => {
    expect(latestEventPanel(event([], []))).toBeNull();
  });

  it('keeps the top 3 heroes by picks, ties to the lower hero id', () => {
    expect(latestEventPanel(event([]))?.heroes.map((h) => h.hero_id)).toEqual([2, 1, 5]);
  });
});
