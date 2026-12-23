/**
 * Model of the home page's "latest event" panel: each region's event MVP and the event's three most
 * picked heroes. Winners and records are left to the results and standings right below it (owner
 * 2026-12-22: no repeats). Pure: the page passes the event payload.
 */
import type { PageEvent } from './contracts.gen';
import { recapRegions } from './event-recap';

export interface LatestEventPanel {
  event: { id: string; name: string; start: string | null; end: string | null };
  /** Regions with an MVP; none until a region's final is decided. */
  mvps: { region: string | null; name: string; team: string; estimated: boolean; share: string; kda: string }[];
  heroes: { hero_id: number; name: string; portrait: string | null; picks: number }[];
}

const HEROES_SHOWN = 3;

export function latestEventPanel(event: PageEvent): LatestEventPanel | null {
  const mvps = recapRegions(event.recap).flatMap(({ region, mvp }) =>
    mvp ? [{ region, name: mvp.name, team: mvp.team, estimated: mvp.estimated, share: mvp.share, kda: mvp.kda }] : [],
  );
  const heroes = event.hero_picks
    .map((p) => ({ hero_id: p.hero.hero_id, name: p.hero.name, portrait: p.hero.portrait, picks: p.pick_rate.numerator }))
    .sort((a, b) => b.picks - a.picks || a.hero_id - b.hero_id)
    .slice(0, HEROES_SHOWN);

  if (mvps.length === 0 && heroes.length === 0) return null;
  return {
    event: { id: event.event.event_id, name: event.event.name, start: event.start_date, end: event.end_date },
    mvps,
    heroes,
  };
}
