// @vitest-environment node
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import type { SourceNotes } from '../src/lib/contracts.gen';
import type { RichCell } from '../src/lib/table-types';
import { noteTitle, notesForMatch, sourceNoteRows, type SourceNote } from '../src/lib/source-notes';

const DATA = fileURLToPath(new URL('./fixtures/data/', import.meta.url));
const notes = (JSON.parse(readFileSync(`${DATA}pages/source_notes.json`, 'utf-8')) as SourceNotes).notes;

function must<T>(value: T | undefined): T {
  if (value === undefined) throw new Error('missing fixture value');
  return value;
}

describe('source notes', () => {
  it('fixture holds the two disputed matches of weeks 3 and 4', () => {
    expect(notes.map((n) => n.match_id).sort()).toEqual([39943414, 40948993]);
  });

  it('finds the notes of one match', () => {
    expect(notesForMatch(notes, 40948993).map((n) => n.note)).toEqual([
      'dlns-stats shows these sides reversed; the six accounts on each side play for the teams shown here.',
    ]);
    expect(notesForMatch(notes, 1)).toEqual([]);
  });

  it('titles a note amber first, or by game key without teams', () => {
    const note = must(notesForMatch(notes, 40948993)[0]);
    expect(noteTitle(note)).toBe('Buff Enjoyers vs Abrahams');
    expect(noteTitle({ ...note, amber_team: null })).toBe(note.game_key);
  });

  it('coverage rows link the match page only when it exists, and the source page', () => {
    const note = must(notesForMatch(notes, 40948993)[0]);
    const missing: SourceNote = { ...note, match_id: 5, in_stats: false, start_time: null, game_number: null };
    const [row, other] = sourceNoteRows([note, missing]);
    if (!row || !other) throw new Error('rows missing');
    const match = row.cells.match as RichCell;
    expect(match.href).toMatch(/match\/40948993\/$/);
    expect(match.sub).toBe('Match 40948993');
    expect((row.cells.source as RichCell).href).toBe('https://dlns-stats.co.uk/matches/40948993');
    expect((row.cells.source as RichCell).text).toBe('Match 40948993 on dlns-stats');
    expect((row.cells.event as RichCell).sub).toBe('Game 2');
    expect(row.cells.note).toBe(note.note);
    expect((other.cells.match as RichCell).href).toBeUndefined();
    expect((other.cells.date as RichCell).sort).toBeNull();
    expect((other.cells.event as RichCell).sub).toBeUndefined();
  });
});
