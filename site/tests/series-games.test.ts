import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import type { PageMatch, PageSeries } from '../src/lib/contracts.gen';
import { earlierSeriesShown, gameCards } from '../src/lib/series-games';

const load = <T>(path: string): T =>
  JSON.parse(readFileSync(resolve(process.cwd(), 'tests/fixtures/data/pages', path), 'utf-8')) as T;
const { series } = load<PageSeries>('series/ns-week-04-eu-finals.json');
const matchOf = (id: number) => load<PageMatch>(`match/${id}.json`);
const [first] = series.games;
if (!first || first.match_id === null) throw new Error('fixture series has no game');
const match = matchOf(first.match_id);

describe('gameCards', () => {
  it('keeps the series order of the teams in every game, whichever side they played', () => {
    for (const s of [series, { ...series, team_a: series.team_b, team_b: series.team_a }]) {
      const cards = gameCards(s, matchOf);
      expect(cards).toHaveLength(series.games.length);
      for (const card of cards) expect(card.teams.map((t) => t.name)).toEqual([s.team_a.name, s.team_b.name]);
    }
  });

  it('takes totals, heroes, winner and MVP from the match', () => {
    const [card] = gameCards(series, matchOf);
    const side = match.sides.find((s) => s.team?.team_id === series.team_a.team_id);
    expect(card?.teams[0]).toMatchObject({ kills: side?.totals.kills, souls: side?.totals.net_worth, won: side?.won });
    expect(card?.teams[0]?.heroes.map((h) => h.hero_id)).toEqual(side?.players.map((p) => p.hero.hero_id));
    expect(card?.teams.filter((t) => t.won).map((t) => t.name)).toEqual([first.winner?.name]);
    expect(card?.mvp).toEqual({ player: match.mvp.player.name, hero: match.mvp.hero.name, estimated: match.mvp.source === 'estimated' });
    expect(card?.href).toContain(`match/${first.match_id}/`);
  });

  it('a game that is not counted has its status, no link and no score line', () => {
    const [card] = gameCards({ ...series, games: [{ ...first, match_id: null, status: 'forfeit', duration_s: null, winner: null, winning_side: null }] }, matchOf);
    expect(card).toEqual({ label: 'Game 1', href: null, note: 'Forfeit', teams: [], winner: null, mvp: null });
  });

  it('without both teams known it names the winner instead of guessing sides', () => {
    const unnamed = (id: number): PageMatch => ({ ...matchOf(id), sides: matchOf(id).sides.map((s) => ({ ...s, team: null })) });
    const [card] = gameCards(series, unnamed);
    expect(card?.teams).toEqual([]);
    expect(card?.winner).toBe(`${first.winner?.name} won`);
  });
});

describe('earlierSeriesShown', () => {
  it('keeps the latest three when a head-to-head page lists them all', () => {
    expect(earlierSeriesShown([], true)).toEqual([]);
    expect(earlierSeriesShown([1, 2, 3], true)).toEqual([1, 2, 3]);
    expect(earlierSeriesShown([1, 2, 3, 4, 5], true)).toEqual([1, 2, 3]);
  });

  it('keeps all of them when there is no such page', () => {
    expect(earlierSeriesShown([1, 2, 3, 4, 5], false)).toEqual([1, 2, 3, 4, 5]);
  });
});
