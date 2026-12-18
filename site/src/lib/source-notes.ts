/**
 * Source notes (owner decision 2026-12-18, docs/research/cross-check-full.md): matches where an
 * outside source (dlns-stats) shows other sides or teams than the registry. The registry stands;
 * the match page shows the note under its header and the coverage page lists every note.
 */
import type { MatchId, SourceNotes } from './contracts.gen';
import { eventHref, formatDate, matchHref } from './entity-tables';
import type { Column, TableRow } from './table-types';

export type SourceNote = SourceNotes['notes'][number];

/** Display name of each outside source. */
export const SOURCE_LABEL: Record<SourceNote['source'], string> = {
  'dlns-stats': 'dlns-stats',
};

/** The notes about one match, in file order. */
export function notesForMatch(notes: readonly SourceNote[], matchId: MatchId): SourceNote[] {
  return notes.filter((n) => n.match_id === matchId);
}

/** "Buff Enjoyers vs Abrahams" (amber first), or the game key when a team is not recorded. */
export function noteTitle(note: SourceNote): string {
  return note.amber_team && note.sapphire_team ? `${note.amber_team.name} vs ${note.sapphire_team.name}` : note.game_key;
}

/**
 * The first (sticky) column is the match id alone: a matchup such as "The Baroness Hotel vs
 * Hydra Nation" would fill a phone's whole viewport and hide the notes (Codex phase 5 r1).
 */
export const SOURCE_NOTE_COLUMNS: Column[] = [
  { key: 'match', label: 'Match', kind: 'entity', sortable: true },
  { key: 'matchup', label: 'Teams', title: 'Teams (amber first)', sortable: true },
  { key: 'event', label: 'Event', kind: 'entity', sortable: true },
  { key: 'date', label: 'Date', sortable: true, defaultDirection: 'descending' },
  { key: 'source', label: 'Source', kind: 'entity' },
  { key: 'note', label: 'Note' },
];

/** Coverage-page rows: the match id (linked when its page exists), the teams, event, date, source link and note. */
export function sourceNoteRows(notes: readonly SourceNote[]): TableRow[] {
  return notes.map((n) => ({
    id: `${n.match_id}-${n.source}`,
    cells: {
      match: n.in_stats
        ? { text: `Match ${n.match_id}`, href: matchHref(n.match_id), sort: n.match_id }
        : { text: `Match ${n.match_id}`, sort: n.match_id },
      matchup: noteTitle(n),
      event: {
        text: n.event.name,
        href: eventHref(n.event.event_id),
        ...(n.game_number !== null ? { sub: `Game ${n.game_number}` } : {}),
      },
      date: { text: formatDate(n.start_time), sort: n.start_time },
      source: { text: `Match ${n.match_id} on ${SOURCE_LABEL[n.source]}`, href: n.source_url },
      note: n.note,
    },
  }));
}
