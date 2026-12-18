// @vitest-environment node
/**
 * Series rosters without a stats window fall back to all counted games (phase 4 follow-up).
 * Parity: `rosterFromFacts` over the rows of a payload's window reproduces the exported roster
 * (`dlns.export.head_to_head`) exactly, so the fallback uses the exporter's rules.
 */
import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import type { FactsPlayerMatch, PageHeroes, PageMatches, PageSeries } from '../src/lib/contracts.gen';
import { summarizePlayerRows, type PlayerMatchRow } from '../src/lib/metrics';
import { needsAllGames, rosterFromFacts, seriesScopeText } from '../src/lib/series-roster';

const DATA = fileURLToPath(new URL('./fixtures/data/', import.meta.url));
const read = <T>(path: string): T => JSON.parse(readFileSync(DATA + path, 'utf-8')) as T;

const facts = read<FactsPlayerMatch>('facts/player_match.json');
const heroes = new Map(read<PageHeroes>('pages/heroes.json').rows.map((r) => [r.hero.hero_id, r.hero]));
const start = new Map(read<PageMatches>('pages/matches.json').rows.map((r) => [r.match_id, r.start_time]));
const seriesPages = readdirSync(`${DATA}pages/series`).map((f) => read<PageSeries>(`pages/series/${f}`));
const sides = seriesPages.flatMap((p) => [p.team_a, p.team_b]);

const row = (over: Partial<PlayerMatchRow>): PlayerMatchRow => ({
  ...must(facts.rows[0]),
  account_id: 1,
  hero_id: 1,
  games: 1,
  wins: 0,
  ...over,
});

function must<T>(value: T | undefined): T {
  if (value === undefined) throw new Error('missing fixture value');
  return value;
}

describe('rosterFromFacts', () => {
  it('reproduces every exported roster that has a stats window', () => {
    const windowed = sides.filter((s) => s.window.from !== null);
    expect(windowed.length).toBeGreaterThan(0);
    for (const side of windowed) {
      const from = side.window.from as string;
      const to = side.window.to;
      const rows = facts.rows.filter((r) => {
        const t = start.get(r.match_id) as string;
        return from <= t && (to === null || t < to);
      });
      expect(rosterFromFacts(side.roster.map((p) => p.player), rows, heroes)).toEqual(side.roster);
    }
  });

  it('falls back to all counted games for a first series', () => {
    const first = sides.filter(needsAllGames);
    expect(first.length).toBeGreaterThan(0);
    for (const side of first) {
      expect(side.roster.every((p) => p.games === 0)).toBe(true);
      const roster = rosterFromFacts(side.roster.map((p) => p.player), facts.rows, heroes);
      expect(roster.every((p) => p.games > 0)).toBe(true);
      for (const entry of roster) {
        const own = facts.rows.filter((r) => r.account_id === entry.player.account_id);
        const s = summarizePlayerRows(own);
        expect(entry.games).toBe(s.games);
        expect(entry.kda).toEqual(s.kda);
        expect(entry.hero_pool.reduce((n, h) => n + h.games, 0)).toBe(s.games);
      }
    }
  });

  it('orders heroes by games, wins, id and players by games, account id', () => {
    const players = [
      { account_id: 7, name: 'B', name_source: 'curated' as const },
      { account_id: 3, name: 'A', name_source: 'curated' as const },
      { account_id: 9, name: 'C', name_source: 'curated' as const },
    ];
    const rows = [
      row({ account_id: 7, hero_id: 20, wins: 0 }),
      row({ account_id: 7, hero_id: 10, wins: 1 }),
      row({ account_id: 7, hero_id: 30, wins: 1 }),
      row({ account_id: 3, hero_id: 10 }),
      row({ account_id: 3, hero_id: 10 }),
      row({ account_id: 3, hero_id: 20 }),
    ];
    const roster = rosterFromFacts(players, rows, new Map());
    expect(roster.map((p) => p.player.account_id)).toEqual([3, 7, 9]);
    const [, b, c] = roster;
    expect(must(b).hero_pool.map((h) => h.hero.hero_id)).toEqual([10, 30, 20]);
    expect(must(must(b).hero_pool[0]).hero).toEqual({ hero_id: 10, name: 'Hero 10', portrait: null });
    expect(must(c).games).toBe(0);
    expect(must(c).win_rate.unavailable_reason).toBe('no_games');
  });

  it('needsAllGames only for an empty window with players', () => {
    const side = sides.find((s) => s.window.from === null && s.roster.length > 0) as PageSeries['team_a'];
    expect(needsAllGames(side)).toBe(true);
    expect(needsAllGames({ ...side, roster: [] })).toBe(false);
    expect(needsAllGames({ ...side, window: { ...side.window, from: '2025-01-01T00:00:00Z' } })).toBe(false);
  });
});

describe('seriesScopeText (the intro agrees with the roster captions)', () => {
  it('limits the cutoff to head-to-head and recent form and names fallback rosters', () => {
    const text = seriesScopeText('before Dec 11, 2026', true, ['AUSKR', 'Team Focus']);
    expect(text).toBe(
      'Head-to-head and recent form count only what started before Dec 11, 2026 (the form these teams brought to it). ' +
        "Roster stats use the window in each roster's caption: AUSKR and Team Focus have no earlier series, " +
        'so their rosters count all counted games, this series included.',
    );
    expect(text).not.toMatch(/roster stats count only/i);
  });

  it('one fallback team, and none', () => {
    expect(seriesScopeText('to date', false, ['AUSKR'])).toContain('AUSKR has no earlier series, so its roster counts');
    expect(seriesScopeText('to date', false, [])).toBe(
      "Head-to-head and recent form count only what started to date. Roster stats use the window in each roster's caption.",
    );
  });
});
