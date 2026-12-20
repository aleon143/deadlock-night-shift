/** The home "week strip": the last n dated events as moons, oldest first, the newest marked. */
import { moonPhase, type MoonInfo } from './moon';

export interface WeekStripItem {
  eventId: string;
  /** Short event name: "#68", "#06 APAC". */
  label: string;
  /** The event's start date, the date its moon is computed for. */
  date: string;
  moon: MoonInfo;
  /** The event page, or null when no page is built for it. */
  href: string | null;
  latest: boolean;
}

/** `Night Shift #68` → `#68`, `Night Shift #06 APAC` → `#06 APAC`, anything else as is. */
export function shortEventLabel(name: string): string {
  const m = /^Night Shift (#.+)$/.exec(name);
  return m?.[1] ?? name;
}

export function weekStripItems(
  events: readonly { event_id: string; name: string; start_date: string | null; order: number }[],
  hasPage: (id: string) => boolean,
  n = 8,
  hrefOf: (id: string) => string = (id) => id,
): WeekStripItem[] {
  const dated = events
    .flatMap((e) => {
      const moon = e.start_date ? moonPhase(e.start_date) : null;
      return e.start_date && moon ? [{ e, date: e.start_date, moon }] : [];
    })
    .sort((a, b) => a.e.order - b.e.order)
    .slice(-n);
  return dated.map(({ e, date, moon }, i) => ({
    eventId: e.event_id,
    label: shortEventLabel(e.name),
    date,
    moon,
    href: hasPage(e.event_id) ? hrefOf(e.event_id) : null,
    latest: i === dated.length - 1,
  }));
}
