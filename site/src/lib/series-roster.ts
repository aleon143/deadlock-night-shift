/**
 * Series page rosters without a stats window (phase 4 follow-up). A team's first series has no
 * recent form, so the payload's window is empty and every roster value is `no_games`. The page
 * then shows each listed player's numbers over all their counted games instead (any team, the
 * series itself and later games included) and says so in the caption.
 *
 * Same rules as the exporter's roster (`dlns.export.head_to_head`): `summarizePlayerRows` over
 * the player's rows, hero pool most games first, then most wins, then hero id; players most
 * games first, then account id. A parity test reproduces a payload roster from the facts.
 */
import type { HeroRef, PageSeries, PlayerRef } from './contracts.gen';
import { summarizePlayerRows, type PlayerMatchRow } from './metrics';

export type RosterEntry = PageSeries['team_a']['roster'][number];

/** The roster entries of `players` over `rows` (already limited to the games to count). */
export function rosterFromFacts(
  players: readonly PlayerRef[],
  rows: readonly PlayerMatchRow[],
  heroes: ReadonlyMap<number, HeroRef>,
): RosterEntry[] {
  const byAccount = new Map<number, PlayerMatchRow[]>();
  for (const row of rows) {
    const own = byAccount.get(row.account_id);
    if (own) own.push(row);
    else byAccount.set(row.account_id, [row]);
  }
  const entries = players.map((player) => {
    const own = byAccount.get(player.account_id) ?? [];
    const s = summarizePlayerRows(own);
    return {
      player,
      games: s.games,
      wins: s.wins,
      win_rate: s.win_rate,
      kda: s.kda,
      souls_per_min: s.souls_per_min,
      damage_per_min: s.damage_per_min,
      healing_per_min: s.healing_per_min,
      hero_pool: heroPool(own, heroes),
    };
  });
  return entries.sort((a, b) => b.games - a.games || a.player.account_id - b.player.account_id);
}

function heroPool(rows: readonly PlayerMatchRow[], heroes: ReadonlyMap<number, HeroRef>): RosterEntry['hero_pool'] {
  const tally = new Map<number, { games: number; wins: number }>();
  for (const row of rows) {
    const t = tally.get(row.hero_id) ?? { games: 0, wins: 0 };
    t.games += row.games;
    t.wins += row.wins;
    tally.set(row.hero_id, t);
  }
  return [...tally]
    .sort(([ha, a], [hb, b]) => b.games - a.games || b.wins - a.wins || ha - hb)
    .map(([heroId, t]) => ({
      hero: heroes.get(heroId) ?? { hero_id: heroId, name: `Hero ${heroId}`, portrait: null },
      games: t.games,
      wins: t.wins,
    }));
}

/** True when the side's roster has no stats window, so the page falls back to all counted games. */
export function needsAllGames(side: PageSeries['team_a']): boolean {
  return side.window.from === null && side.roster.length > 0;
}

/**
 * The series page's scope sentence. The cutoff covers head-to-head and recent form only; roster
 * stats follow each roster's own window, and a roster on the all-games fallback (`needsAllGames`)
 * includes this series and later games, so the sentence names those teams and points to the
 * roster captions instead of claiming a pre-series window for them.
 */
export function seriesScopeText(going: string, played: boolean, fallbackTeams: readonly string[]): string {
  const base = `Head-to-head and recent form count only what started ${going}${played ? ' (the form these teams brought to it)' : ''}.`;
  if (fallbackTeams.length === 0) return `${base} Roster stats use the window in each roster's caption.`;
  const names = fallbackTeams.join(' and ');
  const verb = fallbackTeams.length === 1 ? 'has' : 'have';
  return (
    `${base} Roster stats use the window in each roster's caption: ${names} ${verb} no earlier series, ` +
    `so ${fallbackTeams.length === 1 ? 'its roster counts' : 'their rosters count'} all counted games, this series included.`
  );
}
