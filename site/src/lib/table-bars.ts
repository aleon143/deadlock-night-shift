/** Magnitude bars under table numbers: pure helpers (the number itself is always shown). */
import type { Cell, Column, TableRow } from './table-types';

/** The number behind a cell: a plain number, or a rich cell's numeric `sort`; else null. */
export function cellNumber(cell: Cell | undefined): number | null {
  if (typeof cell === 'number') return Number.isFinite(cell) ? cell : null;
  if (cell !== null && typeof cell === 'object' && typeof cell.sort === 'number') {
    return Number.isFinite(cell.sort) ? cell.sort : null;
  }
  return null;
}

/** Largest numeric value of a column over all given rows; 0 when there is none. */
export function columnMax(rows: TableRow[], key: string): number {
  let max = 0;
  for (const row of rows) {
    const v = cellNumber(row.cells[key]);
    if (v !== null && v > max) max = v;
  }
  return max;
}

/** Max of every bar column over the given rows, by column key. */
export function columnMaxima(rows: TableRow[], columns: readonly Column[]): Record<string, number> {
  return Object.fromEntries(columns.filter((c) => c.bar).map((c) => [c.key, columnMax(rows, c.key)]));
}

/** Bar width as a percentage 0-100; 0 for a missing, non-positive value or a non-positive max. */
export function barWidth(value: number | null, max: number): number {
  if (value === null || !(value > 0) || !(max > 0)) return 0;
  return Math.min(100, (value / max) * 100);
}
