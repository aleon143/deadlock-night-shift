/**
 * Serializable table model. Island props cross the Astro→browser boundary as
 * JSON, so columns carry a formatting *kind* instead of a formatter function.
 */
import type { Side } from '../fixtures/types';

export type CellKind =
  | 'text'
  | 'int'
  | 'dec1'
  | 'dec2'
  | 'pct'
  | 'duration'
  | 'souls'
  | 'signed'
  | 'entity';

export interface RichCell {
  text: string;
  /** Link target; every entity name is a link (§13 interaction principles). */
  href?: string;
  /** Accessible name of the link when the visible text repeats down a column; starts with that text. */
  linkLabel?: string;
  /** Value used for sorting when it differs from the text. */
  sort?: number | string | null;
  /** Secondary text under or beside the value, e.g. "±6.1" or a team tag. */
  sub?: string;
  /** Portrait for hero chips; text fallback is always rendered. */
  portrait?: string | null;
  side?: Side;
  /** Result of this cell's team or entry: drives the green/red treatment (never text matching). */
  outcome?: 'won' | 'lost';
  /** Team logo URL (`team_ref.logo`); drawn small before the name, absent = text only. */
  logo?: string;
  /** Ring colour for this cell's portrait: a lifted hero colour; the fallback ring when absent. */
  hue?: string;
  /**
   * Several compact entries in one cell, e.g. a roster's hero pool: each is shown as portrait,
   * linked name and `sub` (the count). `text` stays the plain-text form (sorting, fallback).
   */
  items?: RichCell[];
  /** Region chips drawn before the text, e.g. ["EU", "NA"] before an event name. */
  chips?: string[];
  /** Badge drawn in place of the text; `text` stays for sorting and the plain form. 'final' = "★ Final". */
  badge?: 'final';
}

export type Cell = string | number | null | RichCell;

export interface Column {
  key: string;
  label: string;
  /** Full name for screen readers and the header tooltip, e.g. "Souls per minute". */
  title?: string;
  kind?: CellKind;
  align?: 'start' | 'end' | 'center';
  sortable?: boolean;
  /** Links the header label (non-sortable columns only), e.g. a player's name in a comparison. */
  href?: string;
  /** First click direction; numbers usually want "descending" (best first). */
  defaultDirection?: 'ascending' | 'descending';
  /** Hidden on phones until "More columns" is toggled. */
  priority?: 'primary' | 'secondary';
  /**
   * Magnitude bar under the number (supplementary, aria-hidden), scaled to the column maximum
   * over all rows. `mid` draws a tick at that value (e.g. 0.5 for a win rate); `hue: 'row'`
   * colours the bar with the row's hero colour.
   */
  bar?: { mid?: number; hue?: 'accent' | 'row' };
  /** Hero portraits in this column: 'lg' is 40 px (the heroes list); default is 32 px. */
  portraitSize?: 'lg';
}

export interface TableRow {
  id: string;
  cells: Record<string, Cell>;
  side?: Side;
  /** Lifted hero colour of the row, used by bars with `hue: 'row'`. */
  hue?: string;
  /** 'final' = a grand-final game: a gold edge on the row's first cell. */
  highlight?: 'final';
}
