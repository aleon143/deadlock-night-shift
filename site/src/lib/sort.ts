/** Sorting helpers for DataTable. Pure functions so they can be unit-tested. */
import type { Cell, TableRow } from './table-types';

export type SortDirection = 'ascending' | 'descending';

export interface SortState {
  key: string;
  direction: SortDirection;
}

/** The comparable value of a cell: numbers stay numbers, everything else is text. */
export function cellSortValue(cell: Cell | undefined): number | string | null {
  if (cell === null || cell === undefined) return null;
  if (typeof cell === 'number') return Number.isFinite(cell) ? cell : null;
  if (typeof cell === 'string') return cell;
  if (cell.sort !== undefined) return cell.sort;
  return cell.text;
}

const collator = new Intl.Collator('en', { numeric: true, sensitivity: 'base' });

export function compareValues(a: number | string | null, b: number | string | null): number {
  if (typeof a === 'number' && typeof b === 'number') return a - b;
  return collator.compare(String(a), String(b));
}

/**
 * Stable sort by one column. Missing values (null, NaN, absent) always sort
 * last, whatever the direction, so "unavailable" never masquerades as a top
 * or bottom value.
 */
export function sortRows(rows: readonly TableRow[], sort: SortState | null): TableRow[] {
  const indexed = rows.map((row, index) => ({ row, index }));
  if (!sort) return indexed.map((r) => r.row);
  const sign = sort.direction === 'ascending' ? 1 : -1;
  indexed.sort((x, y) => {
    const a = cellSortValue(x.row.cells[sort.key]);
    const b = cellSortValue(y.row.cells[sort.key]);
    if (a === null && b === null) return x.index - y.index;
    if (a === null) return 1;
    if (b === null) return -1;
    const c = compareValues(a, b) * sign;
    return c !== 0 ? c : x.index - y.index;
  });
  return indexed.map((r) => r.row);
}

/** Header click cycle: first click uses the column's preferred direction, then toggles. */
export function nextSort(
  current: SortState | null,
  key: string,
  preferred: SortDirection = 'descending',
): SortState {
  if (current?.key !== key) return { key, direction: preferred };
  return { key, direction: current.direction === 'ascending' ? 'descending' : 'ascending' };
}

export function paginate<T>(items: readonly T[], page: number, pageSize: number): T[] {
  const start = (page - 1) * pageSize;
  return items.slice(start, start + pageSize);
}

export function pageCount(total: number, pageSize: number): number {
  return Math.max(1, Math.ceil(total / pageSize));
}
