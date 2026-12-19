/**
 * Player cards for the team page: each current-roster player's record "with this team", from the
 * player facts rows of that team (plan §11 formulas via `summarizePlayerRows`).
 */
import type { PageTeam, Rate, Stat } from './contracts.gen';
import { summarizePlayerRows, type PlayerMatchRow } from './metrics';

export interface RosterCardHero {
  hero_id: number;
  name: string;
  portrait: string | null;
  games: number;
}

export interface RosterCard {
  account_id: number;
  name: string;
  games: number;
  win_rate: Rate;
  kda: Stat;
  heroes: RosterCardHero[];
}

const TOP_HEROES = 3;

/**
 * One card per roster entry, by games with the team (most first; ties keep roster order, which
 * follows current-stint games). A player without rows for the team gets 0 games.
 */
export function rosterCards(
  roster: PageTeam['current_roster'],
  rows: readonly PlayerMatchRow[],
  teamId: string,
  heroes: ReadonlyMap<number, { name: string; portrait: string | null }>,
): RosterCard[] {
  const teamRows = rows.filter((r) => r.team_id === teamId);
  const cards = roster.map(({ player }) => {
    const mine = teamRows.filter((r) => r.account_id === player.account_id);
    const summary = summarizePlayerRows(mine);
    const picks = new Map<number, number>();
    for (const r of mine) picks.set(r.hero_id, (picks.get(r.hero_id) ?? 0) + r.games);
    const top = [...picks.entries()].sort((a, b) => b[1] - a[1] || a[0] - b[0]).slice(0, TOP_HEROES);
    return {
      account_id: player.account_id,
      name: player.name,
      games: summary.games,
      win_rate: summary.win_rate,
      kda: summary.kda,
      heroes: top.map(([hero_id, games]) => {
        const ref = heroes.get(hero_id);
        return { hero_id, name: ref?.name ?? `Hero ${hero_id}`, portrait: ref?.portrait ?? null, games };
      }),
    };
  });
  // Array.prototype.sort is stable, so ties keep roster order.
  return cards.sort((a, b) => b.games - a.games);
}
