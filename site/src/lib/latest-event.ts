/**
 * Model of the home page's "latest event" panel: per standings group the leader and, when a
 * `finals` series is decided, its final score; plus the event's three most picked heroes.
 * Pure: the page passes the event payload.
 */
import type { PageEvent } from './contracts.gen';

export interface LatestEventPanel {
  event: { id: string; name: string; start: string | null; end: string | null };
  regions: {
    region: string | null;
    leader: { team_id: string; name: string; series_wins: number; series_losses: number };
    final: { winner: string; loser: string; score: [number, number] } | null;
  }[];
  heroes: { hero_id: number; name: string; portrait: string | null; picks: number }[];
}

const HEROES_SHOWN = 3;

export function latestEventPanel(event: PageEvent): LatestEventPanel | null {
  const regions: LatestEventPanel['regions'] = [];
  for (const group of event.standings) {
    const leader = group.rows.find((r) => r.rank === 1) ?? group.rows[0];
    if (!leader) continue;
    const finals = event.series
      .filter((s) => s.stage === 'finals' && s.region === group.region && s.winner !== null)
      .sort((a, b) => (b.first_start_time ?? '').localeCompare(a.first_start_time ?? ''))[0];
    let final: LatestEventPanel['regions'][number]['final'] = null;
    if (finals?.winner) {
      const aWon = finals.winner.team_id === finals.team_a.team_id;
      final = {
        winner: finals.winner.name,
        loser: (aWon ? finals.team_b : finals.team_a).name,
        score: aWon ? [finals.score.team_a, finals.score.team_b] : [finals.score.team_b, finals.score.team_a],
      };
    }
    regions.push({
      region: group.region,
      leader: {
        team_id: leader.team.team_id,
        name: leader.team.name,
        series_wins: leader.series_wins,
        series_losses: leader.series_losses,
      },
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
