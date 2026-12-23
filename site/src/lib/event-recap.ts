/**
 * The recap that opens an event page (owner 2026-12-22): per region its winner and MVP, then the
 * night's biggest comeback and best single games. Pure: turns `page-event.recap` into text and links.
 */
import type { PageEvent } from './contracts.gen';
import { matchHref, playerHref, teamHref } from './entity-tables';
import { formatInt } from './format';
import { href } from './nav';

type Recap = PageEvent['recap'];

export interface RecapRegion {
  region: string | null;
  /** null: no winner recorded (yet). */
  final: {
    winner: { name: string; href: string; logo: string | null };
    loser: { name: string; href: string };
    /** Winner first; null for an awarded series. */
    score: [number, number] | null;
    href: string;
  } | null;
  mvp: {
    name: string;
    href: string;
    /** Their team: the region's winner. */
    team: string;
    estimated: boolean;
    heroes: { name: string; portrait: string | null }[];
    /** Kills / deaths / assists over the team's series games. */
    kda: string;
    share: string;
  } | null;
}

export interface RecapHighlight {
  id: string;
  label: string;
  value: string;
  /** Set small after the value. */
  unit?: string;
  /** The player or team, linked, then the rest of the line. */
  who: { name: string; href: string };
  detail: string;
  matchHref: string;
}

/** Labels as on the Records page. */
const BEST_LABEL: Record<Recap['best_games'][number]['record_id'], string> = {
  kills: 'Most kills',
  damage: 'Most hero damage',
  healing: 'Most healing',
};

/** "Match MVP in 2 of 3 games", "in both games", "in all 3 games", "in the only game". */
export function mvpShare(mvps: number, games: number): string {
  if (games === 1) return 'Match MVP in the only game';
  if (mvps === games) return games === 2 ? 'Match MVP in both games' : `Match MVP in all ${games} games`;
  return `Match MVP in ${mvps} of ${games} games`;
}

export function recapRegions(recap: Recap): RecapRegion[] {
  return recap.regions.map(({ region, final, mvp }) => ({
    region,
    final: final && {
      winner: { name: final.winner.name, href: teamHref(final.winner.team_id), logo: final.winner.logo },
      loser: { name: final.loser.name, href: teamHref(final.loser.team_id) },
      score: final.score && [final.score.winner, final.score.loser],
      href: href(`series/${final.series_id}/`),
    },
    mvp: mvp && {
      name: mvp.player.name,
      href: playerHref(mvp.player.account_id),
      team: mvp.team.name,
      estimated: mvp.estimated,
      heroes: mvp.heroes.map((h) => ({ name: h.name, portrait: h.portrait })),
      kda: `${mvp.kills} / ${mvp.deaths} / ${mvp.assists}`,
      share: mvpShare(mvp.match_mvps, mvp.games),
    },
  }));
}

export function recapHighlights(recap: Recap): RecapHighlight[] {
  const out: RecapHighlight[] = [];
  const c = recap.biggest_comeback;
  if (c) {
    out.push({
      id: 'comeback',
      label: 'Biggest comeback',
      value: `${c.chance}%`,
      unit: 'win chance',
      who: { name: c.team.name, href: teamHref(c.team.team_id) },
      detail: `beat ${c.opponent.name}`,
      matchHref: matchHref(c.match_id),
    });
  }
  for (const g of recap.best_games) {
    const others = g.tied === 0 ? '' : ` · level with ${g.tied} other${g.tied === 1 ? '' : 's'}`;
    out.push({
      id: g.record_id,
      label: BEST_LABEL[g.record_id],
      value: formatInt(g.value),
      who: { name: g.player.name, href: playerHref(g.player.account_id) },
      detail: `on ${g.hero.name}${others}`,
      matchHref: matchHref(g.match_id),
    });
  }
  return out;
}
