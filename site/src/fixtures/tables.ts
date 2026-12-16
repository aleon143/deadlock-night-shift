/** Turns sample fixtures into serializable DataTable rows for the gallery. */
import type { Column, TableRow } from '../lib/table-types';
import { LOW_SAMPLE_GAMES, wilson } from '../lib/metrics';
import { href } from '../lib/nav';
import type { PlayerSummary } from './types';

export const playerColumns: Column[] = [
  { key: 'player', label: 'Player', kind: 'entity', sortable: true, defaultDirection: 'ascending' },
  { key: 'team', label: 'Team', kind: 'entity', sortable: true, defaultDirection: 'ascending', priority: 'secondary' },
  { key: 'hero', label: 'Main hero', kind: 'entity', sortable: true, defaultDirection: 'ascending', priority: 'secondary' },
  { key: 'games', label: 'Games', kind: 'int', sortable: true },
  { key: 'winRate', label: 'Win %', title: 'Win rate with 95% Wilson interval', kind: 'pct', sortable: true },
  { key: 'kda', label: 'KDA', title: '(Kills + Assists) / Deaths', kind: 'dec2', sortable: true },
  { key: 'spm', label: 'Souls/min', title: 'Souls per minute', kind: 'dec1', sortable: true },
  { key: 'dpm', label: 'Dmg/min', title: 'Player damage per minute', kind: 'dec1', sortable: true, priority: 'secondary' },
];

export function playerRows(summaries: readonly PlayerSummary[]): TableRow[] {
  return summaries.map((s) => {
    const ci = wilson(s.wins, s.games);
    const rate = s.games > 0 ? s.wins / s.games : null;
    const kda = s.deaths > 0 ? (s.kills + s.assists) / s.deaths : null;
    const half = ci ? ((ci[1] - ci[0]) / 2) * 100 : null;
    return {
      id: String(s.player.accountId),
      lowSample: s.games < LOW_SAMPLE_GAMES,
      cells: {
        player: { text: s.player.handle, href: href(`players/${s.player.accountId}/`) },
        team: s.team ? { text: s.team.name, href: href(`teams/${s.team.id}/`), sub: s.team.tag } : null,
        hero: { text: s.mainHero.name, href: href(`heroes/${s.mainHero.id}/`) },
        games: s.games,
        winRate:
          rate === null
            ? null
            : { text: `${(rate * 100).toFixed(1)}%`, sort: rate, sub: half === null ? undefined : `±${half.toFixed(1)}` },
        kda,
        spm: s.soulsPerMin,
        dpm: s.damagePerMin,
      },
    };
  });
}
