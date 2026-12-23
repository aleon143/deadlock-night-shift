/**
 * The team page's "Match history" (owner 2026-12-22: here only, renamed from Recent form): one row
 * per series, newest first. The page shows the latest five and keeps the full list behind a
 * disclosure; there is no second list of the same series.
 */
import type { SeriesSummary } from './contracts.gen';
import { SERIES_STATUS, STAGE_LABEL, eventHref, formatDate, playerHref, seriesOutcome, teamHref } from './entity-tables';
import { href, teamLogoCell } from './nav';
import type { Column, TableRow } from './table-types';

export const RECENT_SERIES = 5;

/** The result (with its score) comes before the names so a phone shows it without scrolling. */
export const TEAM_SERIES_COLUMNS: Column[] = [
  { key: 'date', label: 'Series', kind: 'entity' },
  { key: 'result', label: 'Result', kind: 'text' },
  { key: 'opponent', label: 'Opponent', kind: 'entity' },
  { key: 'event', label: 'Event', kind: 'entity', priority: 'secondary' },
  { key: 'mvp', label: 'MVP', kind: 'entity', priority: 'secondary' },
];

const RESULT_TEXT = { won: 'Won', lost: 'Lost', none: 'No result' } as const;

/** Every series, scored from this team's point of view; series without a start time come last. */
export function teamSeriesRows(series: readonly SeriesSummary[], teamId: string): TableRow[] {
  return [...series]
    .sort((x, y) => (y.first_start_time ?? '').localeCompare(x.first_start_time ?? ''))
    .map((s) => {
      const isA = s.team_a.team_id === teamId;
      const opponent = isA ? s.team_b : s.team_a;
      const { a, b, awarded } = seriesOutcome(s);
      const outcome = isA ? a : b;
      const [own, theirs] = isA ? [s.score.team_a, s.score.team_b] : [s.score.team_b, s.score.team_a];
      return {
        id: s.series_id,
        cells: {
          date: { text: s.first_start_time === null ? 'No date' : formatDate(s.first_start_time), href: href(`series/${s.series_id}/`), sort: s.first_start_time },
          // An awarded series was not decided by its score, which can be 0–0.
          result:
            outcome === 'none' && (s.status === 'scheduled' || s.status === 'in_progress')
              ? { text: SERIES_STATUS[s.status] }
              : { text: RESULT_TEXT[outcome], sub: awarded ? 'awarded' : `${own}–${theirs}`, ...(outcome === 'none' ? {} : { outcome }) },
          opponent: { text: opponent.name, href: teamHref(opponent.team_id), ...teamLogoCell(opponent) },
          event: { text: s.event.name, href: eventHref(s.event.event_id), ...(s.stage === 'other' ? {} : { sub: STAGE_LABEL[s.stage] }) },
          mvp: s.mvp ? { text: s.mvp.player.name, href: playerHref(s.mvp.player.account_id), ...(s.mvp.estimated ? { sub: 'est.' } : {}) } : null,
        },
      };
    });
}
