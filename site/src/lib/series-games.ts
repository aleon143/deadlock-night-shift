/**
 * The series page's game cards: each game with its score line taken from that match's payload.
 * Teams keep the series' order in every game, whichever side they played.
 */
import type { GameSummary, PageMatch, SeriesSummary } from './contracts.gen';
import { gameLinks } from './entity-tables';

type MatchSide = PageMatch['sides'][number];

export interface GameCardTeam {
  name: string;
  logo: string | null;
  won: boolean;
  kills: number | null;
  souls: number | null;
  heroes: { hero_id: number; name: string; portrait: string | null }[];
}

export interface GameCard {
  label: string;
  /** Match page; null for a game that has none (forfeit, pending, unavailable). */
  href: string | null;
  /** Duration of a counted game, or why it does not count. */
  note: string;
  /** Empty when the match has no payload or its sides are not both this series' teams. */
  teams: GameCardTeam[];
  /** "X won", stated when `teams` is empty. */
  winner: string | null;
  mvp: { player: string; hero: string; estimated: boolean } | null;
}

export function gameCards(
  series: Pick<SeriesSummary, 'team_a' | 'team_b'> & { games: readonly GameSummary[] },
  matchOf: (matchId: number) => PageMatch | null,
): GameCard[] {
  const links = gameLinks(series.games);
  return series.games.flatMap((game, i) => {
    const link = links[i];
    if (!link) return [];
    const match = link.href !== null && game.match_id !== null ? matchOf(game.match_id) : null;
    const sides = [series.team_a, series.team_b].map((team) => match?.sides.find((s) => s.team?.team_id === team.team_id));
    const known = sides.filter((s): s is MatchSide => s !== undefined);
    return [
      {
        label: link.label,
        href: link.href,
        note: link.rest,
        teams: known.length === 2 ? known.map(cardTeam) : [],
        winner: link.winner,
        mvp: match ? { player: match.mvp.player.name, hero: match.mvp.hero.name, estimated: match.mvp.source === 'estimated' } : null,
      },
    ];
  });
}

function cardTeam(side: MatchSide): GameCardTeam {
  return {
    name: side.team?.name ?? '',
    logo: side.team?.logo ?? null,
    won: side.won,
    kills: side.totals.kills,
    souls: side.totals.net_worth,
    heroes: side.players.map((p) => ({ hero_id: p.hero.hero_id, name: p.hero.name, portrait: p.hero.portrait })),
  };
}

const EARLIER_SHOWN = 3;

/** A series page's earlier series (newest first): the latest three, or all without a head-to-head page to list them. */
export function earlierSeriesShown<T>(earlier: readonly T[], hasHeadToHeadPage: boolean): readonly T[] {
  return hasHeadToHeadPage ? earlier.slice(0, EARLIER_SHOWN) : earlier;
}
