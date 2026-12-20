/**
 * Home "Standings" (owner decision 2026-12-20): one block per event of the newest week, in
 * export order (newest first), each with its region tables. Ids carry the event id so two
 * events never share a heading or table id.
 */
import type { PageHome } from './contracts.gen';

type WeekEvent = PageHome['current_events'][number];
type Group = WeekEvent['standings'][number];

export interface WeekStandingsTable {
  id: string;
  caption: string;
  rows: Group['rows'];
}

export interface WeekStandingsBlock {
  eventId: string;
  name: string;
  /** Site-relative path of the event page. */
  path: string;
  headingId: string;
  /** Empty when the event has no standings yet (the block still shows, with its link). */
  tables: WeekStandingsTable[];
}

export function weekStandingsBlocks(events: readonly WeekEvent[]): WeekStandingsBlock[] {
  return events.map(({ event, standings }) => ({
    eventId: event.event_id,
    name: event.name,
    path: `event/${event.event_id}/`,
    headingId: `standings-${event.event_id}`,
    tables: standings.map((g) => ({
      id: `standings-${event.event_id}-${g.region ?? 'all'}`,
      caption: g.region ? `${g.region} standings` : 'Standings',
      rows: g.rows,
    })),
  }));
}
