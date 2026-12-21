/**
 * Wording for comebacks and throws (docs/winprob.md). "Comeback" and "throw" are used only past
 * the glossary's lines (won from 25 % or less, lost from 75 % or more); other results get neutral
 * words, so a page never names a comeback it does not count.
 */
import type { PageTeam } from './contracts.gen';

/** The loser's highest chance from which a match is a comeback and a throw (exporter's THROW_MIN_CHANCE). */
export const THROW_MIN_CHANCE = 75;

/** What each team did, from a `biggest_comeback` record value (the loser's highest chance). */
export function comebackLabels(value: number): { winner: string; loser: string } {
  return value >= THROW_MIN_CHANCE ? { winner: 'came back', loser: 'threw' } : { winner: 'won', loser: 'lost' };
}

export interface ExtremeLine {
  id: 'comeback' | 'throw';
  label: string;
  text: string;
  /** Set when the line names a match. */
  result: { match_id: number; opponent: { team_id: string; name: string } } | null;
}

/** The team page's two lines: its lowest chance in a win and its highest in a loss. */
export function extremeLines(ct: PageTeam['comebacks_and_throws']): [ExtremeLine, ExtremeLine] {
  const win = ct.biggest_comeback;
  const loss = ct.biggest_throw;
  return [
    {
      id: 'comeback',
      label: ct.comebacks > 0 ? 'Biggest comeback' : 'Lowest chance in a win',
      text: win === null ? 'No win with a win probability' : win.chance < 50 ? `Won from ${win.chance}% vs` : 'Never below 50%',
      result: win !== null && win.chance < 50 ? win : null,
    },
    {
      id: 'throw',
      label: ct.throws > 0 ? 'Biggest throw' : 'Highest chance in a loss',
      text: loss === null ? 'No loss with a win probability' : loss.chance > 50 ? `Lost from ${loss.chance}% vs` : 'Never above 50%',
      result: loss !== null && loss.chance > 50 ? loss : null,
    },
  ];
}
