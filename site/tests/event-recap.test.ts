import { describe, expect, it } from 'vitest';
import type { PageEvent } from '../src/lib/contracts.gen';
import { mvpShare, recapHighlights, recapRegions } from '../src/lib/event-recap';
import week68 from './fixtures/data/pages/event/ns-week-68.json';

const recap = (week68 as unknown as PageEvent).recap;
const [euRegion] = recap.regions as [PageEvent['recap']['regions'][number]];
const [bestGame] = recap.best_games as [PageEvent['recap']['best_games'][number]];

describe('event recap', () => {
  it('names each region\'s winner, score and MVP from the payload', () => {
    const [eu, na] = recapRegions(recap);
    expect([eu?.region, na?.region]).toEqual(['EU', 'NA']);
    expect(eu?.final).toMatchObject({ winner: { name: 'Leviathan' }, loser: { name: 'Buff Enjoyers' }, score: [2, 0] });
    expect(eu?.final?.href).toMatch(/series\/ns-week-68-buff-enjoyers-leviathan\/$/);
    expect(na?.final?.winner.name).toBe('Yfp');
    expect(na?.mvp).toMatchObject({ share: 'Match MVP in 2 of 3 games', kda: '20 / 11 / 52', estimated: false });
  });

  it('keeps a region without a winner, and hides an awarded score', () => {
    expect(recapRegions({ ...recap, regions: [{ ...euRegion, final: null, mvp: null }] })).toEqual([{ region: 'EU', final: null, mvp: null }]);
    const awarded = recapRegions({ ...recap, regions: [{ ...euRegion, final: euRegion.final && { ...euRegion.final, score: null } }] });
    expect(awarded[0]?.final?.score).toBeNull();
  });

  it('words the MVP share', () => {
    expect([mvpShare(1, 1), mvpShare(2, 2), mvpShare(3, 3), mvpShare(1, 4)]).toEqual(['Match MVP in the only game', 'Match MVP in both games', 'Match MVP in all 3 games', 'Match MVP in 1 of 4 games']);
  });

  it('lists the comeback first and says when a best game is shared', () => {
    const all = recapHighlights(recap);
    expect(all.map((h) => h.label)).toEqual(['Biggest comeback', 'Most kills', 'Most hero damage', 'Most healing']);
    expect(all[0]).toMatchObject({ value: '5%', unit: 'win chance', who: { name: 'Yfp' }, detail: 'beat Cloud9' });
    const tied = (n: number) => recapHighlights({ ...recap, biggest_comeback: null, best_games: [{ ...bestGame, tied: n }] });
    expect(tied(0)[0]?.detail).not.toContain('level');
    expect(tied(1)[0]?.detail).toMatch(/ · level with 1 other$/);
    expect(tied(2)[0]?.detail).toMatch(/ · level with 2 others$/);
  });
});
