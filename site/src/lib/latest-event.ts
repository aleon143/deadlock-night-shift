/**
 * Model of the home page's "latest event" panel: per standings group the leaders (every team
 * at rank 1; ranks can be shared) and, when a `finals` series is decided, its result; plus the
 * event's three most picked heroes. Pure: the page passes the event payload.
 */
import type { PageEvent } from './contracts.gen';

export interface LatestEventPanel {
  event: { id: string; name: string; start: string | null; end: string | null };
  regions: {
    region: string | null;
    leaders: { team_id: string; name: string; series_wins: number; series_losses: number }[];
    /**
     * `awarded`: the official awarded winner (result_source "awarded"). `score` (winner first) is
     * eligible game wins and is kept only when it establishes the winner: never for an awarded
     * final, where the recorded games can be 0–0 or favour the loser.
     */
    final: { winner: string; loser: string; score: [number, number] | null; awarded: boolean } | null;
  }[];
  heroes: { hero_id: number; name: string; portrait: string | null; picks: number }[];
}

const HEROES_SHOWN = 3;

export function latestEventPanel(event: PageEvent): LatestEventPanel | null {
  const regions: LatestEventPanel['regions'] = [];
  for (const group of event.standings) {
    const top = group.rows.filter((r) => r.rank === 1);
    const leaders = top.length > 0 ? top : group.rows.slice(0, 1);
    if (leaders.length === 0) continue;
    const finals = event.series
      .filter((s) => s.stage === 'finals' && s.region === group.region && s.winner !== null)
      .sort((a, b) => (b.first_start_time ?? '').localeCompare(a.first_start_time ?? ''))[0];
    let final: LatestEventPanel['regions'][number]['final'] = null;
    if (finals?.winner) {
      const aWon = finals.winner.team_id === finals.team_a.team_id;
      const [won, lost] = aWon ? [finals.score.team_a, finals.score.team_b] : [finals.score.team_b, finals.score.team_a];
      const awarded = finals.result_source === 'awarded';
      final = {
        winner: finals.winner.name,
        loser: (aWon ? finals.team_b : finals.team_a).name,
        score: !awarded && won > lost ? [won, lost] : null,
        awarded,
      };
    }
    regions.push({
      region: group.region,
      leaders: leaders.map((l) => ({
        team_id: l.team.team_id,
        name: l.team.name,
        series_wins: l.series_wins,
        series_losses: l.series_losses,
      })),
      final,
    });
  }

  const heroes = event.hero_picks
    .map((p) => ({ hero_id: p.hero.hero_id, name: p.hero.name, portrait: p.hero.portrait, picks: p.pick_rate.numerator }))
    .sort((a, b) => b.picks - a.picks || a.hero_id - b.hero_id)
    .slice(0, HEROES_SHOWN);

  if (regions.length === 0 && heroes.length === 0) return null;
  return {
    event: { id: event.event.event_id, name: event.event.name, start: event.start_date, end: event.end_date },
    regions,
    heroes,
  };
}
