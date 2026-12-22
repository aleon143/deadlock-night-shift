/** A team's recent form (owner 2026-12-22: on the team page only): its latest series, newest first. */
import type { SeriesSummary } from './contracts.gen';
import { STAGE_LABEL, eventHref, formatDate, seriesOutcome, teamHref } from './entity-tables';
import { href, teamLogoCell } from './nav';
import type { Column, TableRow } from './table-types';

export const RECENT_FORM_SERIES = 5;

/** Result and score come before the names so a phone shows them without scrolling. */
export const FORM_COLUMNS: Column[] = [
  { key: 'date', label: 'Series', kind: 'entity' },
  { key: 'result', label: 'Result', kind: 'text' },
  { key: 'score', label: 'Score', kind: 'text' },
  { key: 'opponent', label: 'Opponent', kind: 'entity' },
  { key: 'event', label: 'Event', kind: 'entity', priority: 'secondary' },
];

const RESULT_TEXT = { won: 'Won', lost: 'Lost', none: 'No result' } as const;

/** One row per series that has started, scored from this team's point of view. */
export function recentFormRows(series: readonly SeriesSummary[], teamId: string): TableRow[] {
  return series
    .flatMap((s) => (s.first_start_time === null ? [] : [{ s, start: s.first_start_time }]))
    .sort((x, y) => y.start.localeCompare(x.start))
    .slice(0, RECENT_FORM_SERIES)
    .map(({ s, start }) => {
      const isA = s.team_a.team_id === teamId;
      const opponent = isA ? s.team_b : s.team_a;
      const outcome = seriesOutcome(s)[isA ? 'a' : 'b'];
      const [own, theirs] = isA ? [s.score.team_a, s.score.team_b] : [s.score.team_b, s.score.team_a];
      return {
        id: s.series_id,
        cells: {
          date: { text: formatDate(start), href: href(`series/${s.series_id}/`), sort: start },
          event: { text: s.event.name, href: eventHref(s.event.event_id), ...(s.stage === 'other' ? {} : { sub: STAGE_LABEL[s.stage] }) },
          opponent: { text: opponent.name, href: teamHref(opponent.team_id), ...teamLogoCell(opponent) },
          score: `${own}–${theirs}`,
          result: { text: RESULT_TEXT[outcome], ...(outcome === 'none' ? {} : { outcome }) },
        },
      };
    });
}
