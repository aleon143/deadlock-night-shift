/**
 * DORMANT since 2026-12-19 (owner decision): no page uses this module until a better rating
 * system exists. Kept, with its tests and the `page-ratings` export, for that return.
 *
 * Team Elo ratings (plan §11, F16): the ratings table, a team's history for the chart, and the
 * Elo step itself. The exporter (`dlns.export.elo`) replays every eligible game; the site only
 * shows `pages/ratings.json`. `eloStep` mirrors the Python update so `payload-parity.test.ts` can
 * recompute every exported step. Illustrative, not predictive.
 */
import type { PageRatings } from './contracts.gen';
import { formatDecimal, formatSigned } from './format';
import { formatDate, teamHref } from './entity-tables';
import type { Column, TableRow } from './table-types';

export type TeamRating = PageRatings['teams'][number];
export type RatingStep = TeamRating['history'][number];

export const INITIAL_RATING = 1500;
export const K_FACTOR = 32;

/** Expected score of a team rated `rating` against one rated `opponent`. */
export function eloExpected(rating: number, opponent: number): number {
  return 1 / (1 + 10 ** ((opponent - rating) / 400));
}

/** Rating after one game (both ratings taken before it); no margin of victory. */
export function eloStep(rating: number, opponent: number, won: boolean, k: number = K_FACTOR): number {
  return rating + k * ((won ? 1 : 0) - eloExpected(rating, opponent));
}

// ── Ratings table ───────────────────────────────────────────────────────────

export const RATING_COLUMNS: Column[] = [
  { key: 'rank', label: 'Rank', kind: 'int', sortable: true, defaultDirection: 'ascending' },
  { key: 'team', label: 'Team', kind: 'entity', sortable: true },
  { key: 'rating', label: 'Rating', title: 'Current Elo rating', kind: 'int', sortable: true, align: 'end' },
  { key: 'games', label: 'Games', title: 'Eligible games rated', kind: 'int', sortable: true },
  { key: 'record', label: 'W–L', title: 'Games won and lost', kind: 'text', align: 'end', priority: 'secondary' },
  { key: 'peak', label: 'Peak', title: 'Highest rating held (1500 start included)', kind: 'int', sortable: true, align: 'end' },
  { key: 'trend', label: 'Trend', title: 'Rating change in the latest game', kind: 'signed', sortable: true, align: 'end' },
  { key: 'last', label: 'Last played', kind: 'text', sortable: true, defaultDirection: 'descending', priority: 'secondary' },
];

export function ratingTableRows(teams: readonly TeamRating[]): TableRow[] {
  return teams.map((t) => ({
    id: t.team.team_id,
    cells: {
      rank: t.rank,
      team: { text: t.team.name, href: teamHref(t.team.team_id) },
      rating: t.rating,
      games: t.games,
      record: { text: `${t.wins}–${t.games - t.wins}`, sort: t.wins },
      peak: t.peak,
      trend: t.last_change,
      last: { text: formatDate(t.last_played), sort: t.last_played },
    },
  }));
}

// ── A team's history ────────────────────────────────────────────────────────

/** One point of the rating chart: the rating after the team's `game`-th rated game. */
export interface RatingPoint {
  game: number;
  date: string;
  opponent: string;
  won: boolean;
  before: number;
  after: number;
  change: number;
}

export function ratingPoints(history: readonly RatingStep[]): RatingPoint[] {
  return history.map((s, i) => ({
    game: i + 1,
    date: formatDate(s.start_time),
    opponent: s.opponent.name,
    won: s.won,
    before: s.before,
    after: s.after,
    change: s.after - s.before,
  }));
}

/** The history as text rows: the chart's table alternative, oldest first. */
export function ratingHistoryRows(history: readonly RatingStep[]): Record<string, string>[] {
  return ratingPoints(history).map((p, i) => ({
    game: String(p.game),
    date: p.date,
    event: history[i]?.event.name ?? '',
    opponent: p.opponent,
    result: p.won ? 'Won' : 'Lost',
    before: formatDecimal(p.before, 1),
    after: formatDecimal(p.after, 1),
    change: formatSigned(p.change, 1),
  }));
}

/** The team's entry of the ratings payload, or null when it has no eligible game. */
export function teamRating(page: PageRatings, teamId: string): TeamRating | null {
  return page.teams.find((t) => t.team.team_id === teamId) ?? null;
}
