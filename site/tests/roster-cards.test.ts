import { describe, expect, it } from 'vitest';
import type { PageTeam } from '../src/lib/contracts.gen';
import { summarizePlayerRows, type PlayerMatchRow } from '../src/lib/metrics';
import { rosterCards } from '../src/lib/roster-cards';

const row = (account: number, team: string | null, hero: number, win: 0 | 1, k = 1, d = 1, a = 1) =>
  ({ match_id: 1, account_id: account, hero_id: hero, team_id: team, games: 1, wins: win, kills: k, deaths: d, assists: a }) as unknown as PlayerMatchRow;
const player = (id: number, name: string) => ({ account_id: id, name });
const roster = [
  { player: player(10, 'Ann'), games: 5 },
  { player: player(20, 'Bo'), games: 3 },
  { player: player(30, 'Cy'), games: 0 },
] as unknown as PageTeam['current_roster'];
const heroes = new Map([
  [1, { name: 'One', portrait: 'p1.webp' }],
  [2, { name: 'Two', portrait: null }],
  [3, { name: 'Three', portrait: 'p3.webp' }],
  [4, { name: 'Four', portrait: 'p4.webp' }],
]);

describe('rosterCards', () => {
  const rows = [
    row(10, 't1', 1, 1, 5, 1, 2),
    row(10, 't1', 1, 0, 1, 2, 3),
    row(10, 't2', 2, 1, 9, 0, 9),
    row(20, 't1', 3, 1),
    row(20, 'other', 3, 1),
  ];

  it('counts only rows of the team', () => {
    const [ann, bo] = rosterCards(roster, rows, 't1', heroes);
    expect(ann?.games).toBe(2);
    expect(ann?.win_rate.value).toBe(0.5);
    expect(bo?.games).toBe(1);
  });

  it('KDA equals the summary of the filtered rows', () => {
    const [ann] = rosterCards(roster, rows, 't1', heroes);
    const expected = summarizePlayerRows(rows.filter((r) => r.account_id === 10 && r.team_id === 't1')).kda;
    expect(ann?.kda).toEqual(expected);
  });

  it('keeps roster order and orders heroes by games, ties by lower hero id, top 3', () => {
    const many = [row(10, 't1', 4, 1), row(10, 't1', 3, 1), row(10, 't1', 2, 1), row(10, 't1', 1, 1), row(10, 't1', 4, 1)];
    const cards = rosterCards(roster, many, 't1', heroes);
    expect(cards.map((c) => c.account_id)).toEqual([10, 20, 30]);
    expect(cards[0]?.heroes.map((h) => [h.hero_id, h.games])).toEqual([[4, 2], [1, 1], [2, 1]]);
    expect(cards[0]?.heroes[0]).toMatchObject({ name: 'Four', portrait: 'p4.webp' });
  });

  it('orders cards by games with the team, ties keeping roster order (returning players)', () => {
    // Roster order follows current-stint games; Cy returned and has more games with the team overall.
    const back = [row(10, 't1', 1, 1), row(20, 't1', 1, 1), row(30, 't1', 1, 1), row(30, 't1', 2, 0), row(30, 't1', 3, 1)];
    expect(rosterCards(roster, back, 't1', heroes).map((c) => [c.account_id, c.games])).toEqual([
      [30, 3],
      [10, 1],
      [20, 1],
    ]);
  });

  it('gives a roster player without rows a card with 0 games and no heroes', () => {
    const cy = rosterCards(roster, rows, 't1', heroes)[2];
    expect(cy).toMatchObject({ account_id: 30, name: 'Cy', games: 0, heroes: [] });
    expect(cy?.win_rate.value).toBeNull();
    expect(cy?.kda.value).toBeNull();
  });

  it('falls back to a hero id name when the hero is unknown', () => {
    const [ann] = rosterCards(roster, [row(10, 't1', 99, 1)], 't1', heroes);
    expect(ann?.heroes[0]).toMatchObject({ hero_id: 99, portrait: null });
  });
});
