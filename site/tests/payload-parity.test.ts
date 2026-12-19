// @vitest-environment node
/**
 * Page payloads carry display-ready rates computed in Python (`dlns.export.metrics`, a mirror of
 * `metrics.ts`). This test keeps the two implementations from drifting: it recomputes the
 * players list, the heroes list, every hero page and every team's side split of the committed fixture from the facts files with
 * `metrics.ts`, and requires exact equality with the exported payloads.
 */
import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import type { FactsHeroMatch, FactsPlayerMatch, FactsTeamMatch, PageHeadToHead, PageHero, PageHeroes, PageMatches, PagePlayers, PageRatings, PageTeam } from '../src/lib/contracts.gen';
import { groupRows, percentile, sideWinRates, summarizeHeroes, summarizePlayerRows, summarizeTeamRows, type PercentileSubject } from '../src/lib/metrics';
import { INITIAL_RATING, eloStep } from '../src/lib/ratings';

const DATA = fileURLToPath(new URL('./fixtures/data/', import.meta.url));
const read = <T>(path: string): T => JSON.parse(readFileSync(DATA + path, 'utf-8')) as T;

const playerFacts = read<FactsPlayerMatch>('facts/player_match.json');
const teamFacts = read<FactsTeamMatch>('facts/team_match.json');
const heroFacts = read<FactsHeroMatch>('facts/hero_match.json');

describe('payload parity with metrics.ts', () => {
  it('players list: record, win rate, KDA, souls/min, damage/min', () => {
    const page = read<PagePlayers>('pages/players.json');
    const byPlayer = groupRows(playerFacts.rows, (row) => row.account_id);
    expect(page.rows.length).toBe(byPlayer.size);
    for (const row of page.rows) {
      const summary = summarizePlayerRows(byPlayer.get(row.player.account_id) ?? []);
      expect({
        games: row.games,
        wins: row.wins,
        win_rate: row.win_rate,
        kda: row.kda,
        souls_per_min: row.souls_per_min,
        damage_per_min: row.damage_per_min,
        low_sample: row.low_sample,
      }).toEqual({
        games: summary.games,
        wins: summary.wins,
        win_rate: summary.win_rate,
        kda: summary.kda,
        souls_per_min: summary.souls_per_min,
        damage_per_min: summary.damage_per_min,
        low_sample: summary.low_sample,
      });
    }
  });

  it('team pages: win rate and side split', () => {
    const teams = readdirSync(`${DATA}pages/team`).filter((name) => name.endsWith('.json'));
    expect(teams.length).toBeGreaterThan(0);
    const byTeam = groupRows(teamFacts.rows, (row) => row.team_id);
    for (const file of teams) {
      const page = read<PageTeam>(`pages/team/${file}`);
      const rows = byTeam.get(page.team.team_id) ?? [];
      expect(page.side_split, page.team.team_id).toEqual(sideWinRates(rows));
      expect(page.record.win_rate, page.team.team_id).toEqual(summarizeTeamRows(rows).win_rate);
    }
  });

  it('head-to-head pages: stat comparison over the pair\'s eligible games', () => {
    const pairs = readdirSync(`${DATA}pages/h2h`).filter((name) => name.endsWith('.json'));
    expect(pairs.length).toBeGreaterThan(0);
    for (const file of pairs) {
      const page = read<PageHeadToHead>(`pages/h2h/${file}`);
      for (const [team, opponent, side] of [
        [page.team_a, page.team_b, page.comparison.team_a],
        [page.team_b, page.team_a, page.comparison.team_b],
      ] as const) {
        const rows = teamFacts.rows.filter((r) => r.team_id === team.team_id && r.opponent_team_id === opponent.team_id);
        const summary = summarizeTeamRows(rows);
        const expected = Object.fromEntries(Object.keys(side).map((key) => [key, summary[key as keyof typeof summary]]));
        expect(side, `${file} ${team.team_id}`).toEqual(expected);
      }
    }
  });

  it('heroes list: picks, pick rate, win rate, KDA, souls/min, damage/min', () => {
    const page = read<PageHeroes>('pages/heroes.json');
    const summaries = summarizeHeroes(heroFacts, {});
    expect(page.rows.length).toBe(summaries.length);
    expect(page.drafted_matches).toBe(heroFacts.scope_matches.filter((m) => m.drafted === 1).length);
    expect(page.scope_matches).toBe(heroFacts.scope_matches.length);
    const byHero = new Map(summaries.map((s) => [s.hero_id, s]));
    for (const row of page.rows) {
      const s = byHero.get(row.hero.hero_id);
      expect(s, String(row.hero.hero_id)).toBeDefined();
      expect({
        picks: row.picks,
        wins: row.wins,
        bans: row.bans,
        pick_rate: row.pick_rate,
        ban_rate: row.ban_rate,
        win_rate: row.win_rate,
        kda: row.kda,
        souls_per_min: row.souls_per_min,
        damage_per_min: row.damage_per_min,
        low_sample: row.low_sample,
      }).toEqual({
        picks: s?.picks,
        wins: s?.wins,
        bans: s?.bans,
        pick_rate: s?.pick_rate,
        ban_rate: s?.ban_rate,
        win_rate: s?.win_rate,
        kda: s?.kda,
        souls_per_min: s?.souls_per_min,
        damage_per_min: s?.damage_per_min,
        low_sample: s?.low_sample,
      });
    }
  });

  it('hero pages: record, averages, trend by event and by known patch', () => {
    const files = readdirSync(`${DATA}pages/hero`).filter((name) => name.endsWith('.json'));
    expect(files.length).toBeGreaterThan(0);
    const all = new Map(summarizeHeroes(heroFacts, {}).map((s) => [s.hero_id, s]));
    for (const file of files) {
      const page = read<PageHero>(`pages/hero/${file}`);
      const id = page.hero.hero_id;
      const s = all.get(id);
      expect(page.record.pick_rate, file).toEqual(s?.pick_rate);
      expect(page.record.win_rate, file).toEqual(s?.win_rate);
      expect(page.record.bans, file).toBe(s?.bans);
      expect(page.record.ban_rate, file).toEqual(s?.ban_rate);
      expect(page.record.drafted_matches, file).toBe(heroFacts.scope_matches.filter((m) => m.drafted === 1).length);
      expect(page.averages, file).toEqual({
        kda: s?.kda,
        souls_per_min: s?.souls_per_min,
        damage_per_min: s?.damage_per_min,
        healing_per_min: s?.healing_per_min,
      });
      for (const row of page.by_event) {
        const scoped = summarizeHeroes(heroFacts, { event_id: row.event.event_id }).find((x) => x.hero_id === id);
        expect([row.pick_rate, row.win_rate, row.kda], `${file} ${row.event.event_id}`).toEqual([scoped?.pick_rate, scoped?.win_rate, scoped?.kda]);
      }
      for (const row of page.by_patch) {
        if (row.patch.value === null) continue; // the unknown patch is not a scope filter value
        const scoped = summarizeHeroes(heroFacts, { patch_id: row.patch.value.patch_id }).find((x) => x.hero_id === id);
        expect([row.pick_rate, row.win_rate, row.kda], `${file} ${row.patch.value.patch_id}`).toEqual([scoped?.pick_rate, scoped?.win_rate, scoped?.kda]);
      }
    }
  });

  it('ratings: an independent Elo replay of the team facts reproduces every exported step', () => {
    const page = read<PageRatings>('pages/ratings.json');
    const start = new Map(read<PageMatches>('pages/matches.json').rows.map((m) => [m.match_id, m.start_time]));
    const byMatch = groupRows(teamFacts.rows, (row) => row.match_id);
    const games = [...byMatch.entries()]
      .map(([matchId, rows]) => ({
        matchId,
        start: start.get(matchId) ?? '',
        winner: rows.find((r) => r.wins === 1)?.team_id ?? '',
        loser: rows.find((r) => r.wins === 0)?.team_id ?? '',
      }))
      .sort((a, b) => (a.start < b.start ? -1 : a.start > b.start ? 1 : a.matchId - b.matchId));
    expect(page.method.games).toBe(games.length);
    const rating = new Map<string, number>();
    const steps = new Map<string, { matchId: number; before: number; after: number; opponentBefore: number; won: boolean }[]>();
    const push = (team: string, step: { matchId: number; before: number; after: number; opponentBefore: number; won: boolean }) =>
      steps.set(team, [...(steps.get(team) ?? []), step]);
    for (const g of games) {
      expect(g.start, `start of ${g.matchId}`).not.toBe('');
      const w = rating.get(g.winner) ?? INITIAL_RATING;
      const l = rating.get(g.loser) ?? INITIAL_RATING;
      rating.set(g.winner, eloStep(w, l, true));
      rating.set(g.loser, eloStep(l, w, false));
      push(g.winner, { matchId: g.matchId, before: w, after: rating.get(g.winner) ?? 0, opponentBefore: l, won: true });
      push(g.loser, { matchId: g.matchId, before: l, after: rating.get(g.loser) ?? 0, opponentBefore: w, won: false });
    }
    expect(page.teams.map((t) => t.team.team_id).sort()).toEqual([...steps.keys()].sort());
    for (const team of page.teams) {
      const mine = steps.get(team.team.team_id) ?? [];
      const id = team.team.team_id;
      expect(team.history.map((h) => h.match_id), id).toEqual(mine.map((s) => s.matchId));
      expect(team.history.map((h) => h.won), id).toEqual(mine.map((s) => s.won));
      team.history.forEach((h, i) => {
        const s = mine[i];
        expect(h.before, `${id} ${h.match_id}`).toBeCloseTo(s?.before ?? NaN, 2);
        expect(h.after, `${id} ${h.match_id}`).toBeCloseTo(s?.after ?? NaN, 2);
        expect(h.opponent_before, `${id} ${h.match_id}`).toBeCloseTo(s?.opponentBefore ?? NaN, 2);
        // The exported step recomputes from its own rounded inputs.
        expect(eloStep(h.before, h.opponent_before, h.won)).toBeCloseTo(h.after, 1);
        if (i > 0) expect(h.before, `${id} chain`).toBe(team.history[i - 1]?.after);
      });
      const last = team.history[team.history.length - 1];
      expect(team.rating).toBe(last?.after);
      expect(team.games).toBe(team.history.length);
      expect(team.wins).toBe(team.history.filter((h) => h.won).length);
      expect(team.peak).toBe(Math.max(INITIAL_RATING, ...team.history.map((h) => h.after)));
      expect(team.last_change).toBeCloseTo((last?.after ?? NaN) - (last?.before ?? NaN), 2);
    }
    // Ranked by rating; equal ratings share a rank.
    page.teams.forEach((t, i) => {
      expect(t.rank).toBe(1 + page.teams.filter((o) => o.rating > t.rating).length);
      if (i > 0) expect(t.rating).toBeLessThanOrEqual(page.teams[i - 1]?.rating ?? Infinity);
    });
  });

  it('percentile: the shared cases give the same numbers as dlns.export.metrics', () => {
    // tests/export/test_percentile_parity.py checks the Python mirror against the same file.
    const shared = JSON.parse(readFileSync(fileURLToPath(new URL('./fixtures/percentile-parity.json', import.meta.url)), 'utf-8')) as {
      cases: { name: string; min_games: number; population: PercentileSubject[]; expected: (number | null)[] }[];
    };
    expect(shared.cases.length).toBeGreaterThanOrEqual(5);
    for (const c of shared.cases) {
      expect(c.population.map((member) => percentile(member, c.population, c.min_games)), c.name).toEqual(c.expected);
    }
  });
});
