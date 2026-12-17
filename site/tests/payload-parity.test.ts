// @vitest-environment node
/**
 * Page payloads carry display-ready rates computed in Python (`dlns.export.metrics`, a mirror of
 * `metrics.ts`). This test keeps the two implementations from drifting: it recomputes the
 * players list and every team's side split of the committed fixture from the facts files with
 * `metrics.ts`, and requires exact equality with the exported payloads.
 */
import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import type { FactsPlayerMatch, FactsTeamMatch, PageHeadToHead, PagePlayers, PageTeam } from '../src/lib/contracts.gen';
import { groupRows, sideWinRates, summarizePlayerRows, summarizeTeamRows } from '../src/lib/metrics';

const DATA = fileURLToPath(new URL('./fixtures/data/', import.meta.url));
const read = <T>(path: string): T => JSON.parse(readFileSync(DATA + path, 'utf-8')) as T;

const playerFacts = read<FactsPlayerMatch>('facts/player_match.json');
const teamFacts = read<FactsTeamMatch>('facts/team_match.json');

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
});
