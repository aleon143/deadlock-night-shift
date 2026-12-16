import { describe, expect, it } from 'vitest';
import { cellSortValue, nextSort, pageCount, paginate, sortRows } from '../src/lib/sort';
import type { TableRow } from '../src/lib/table-types';

const row = (id: string, cells: TableRow['cells']): TableRow => ({ id, cells });

const rows: TableRow[] = [
  row('a', { name: { text: 'Vesper', href: '/p/1' }, games: 38, rate: { text: '68.4%', sort: 0.684 } }),
  row('b', { name: { text: 'juniper' }, games: 12, rate: { text: '50.0%', sort: 0.5 } }),
  row('c', { name: { text: 'Kestrel' }, games: null, rate: null }),
  row('d', { name: { text: 'Ashgrove' }, games: 38, rate: { text: '71.0%', sort: 0.71 } }),
  row('e', { name: { text: 'Player 10' }, games: 2, rate: { text: '0.0%', sort: 0 } }),
  row('f', { name: { text: 'Player 9' }, games: 0, rate: { text: '0.0%', sort: 0 } }),
];

const ids = (r: TableRow[]) => r.map((x) => x.id).join('');

describe('sortRows', () => {
  it('returns rows unchanged without a sort', () => {
    expect(ids(sortRows(rows, null))).toBe('abcdef');
  });

  it('sorts numbers descending and keeps ties in original order (stable)', () => {
    expect(ids(sortRows(rows, { key: 'games', direction: 'descending' }))).toBe('adbefc');
  });

  it('sorts numbers ascending with nulls still last', () => {
    expect(ids(sortRows(rows, { key: 'games', direction: 'ascending' }))).toBe('febadc');
  });

  it('uses the rich cell sort value instead of its text', () => {
    expect(ids(sortRows(rows, { key: 'rate', direction: 'descending' }))).toBe('dabefc');
  });

  it('sorts text case-insensitively with natural numbers', () => {
    expect(ids(sortRows(rows, { key: 'name', direction: 'ascending' }))).toBe('dbcfea');
  });

  it('treats zero as a value, not as missing', () => {
    const sorted = sortRows(rows, { key: 'games', direction: 'ascending' });
    expect(sorted[0]?.id).toBe('f');
  });

  it('does not mutate its input', () => {
    const copy = [...rows];
    sortRows(rows, { key: 'games', direction: 'descending' });
    expect(rows).toEqual(copy);
  });

  it('treats NaN and absent cells as missing', () => {
    expect(cellSortValue(Number.NaN)).toBeNull();
    expect(cellSortValue(undefined)).toBeNull();
    const r = sortRows([row('x', { v: Number.NaN }), row('y', { v: 1 }), row('z', {})], { key: 'v', direction: 'descending' });
    expect(ids(r)).toBe('yxz');
  });
});

describe('nextSort', () => {
  it('starts a new column in its preferred direction', () => {
    expect(nextSort(null, 'games')).toEqual({ key: 'games', direction: 'descending' });
    expect(nextSort({ key: 'games', direction: 'ascending' }, 'name', 'ascending')).toEqual({ key: 'name', direction: 'ascending' });
  });

  it('toggles the active column', () => {
    expect(nextSort({ key: 'games', direction: 'descending' }, 'games')).toEqual({ key: 'games', direction: 'ascending' });
    expect(nextSort({ key: 'games', direction: 'ascending' }, 'games')).toEqual({ key: 'games', direction: 'descending' });
  });
});

describe('pagination', () => {
  it('slices pages and counts at least one page', () => {
    const items = Array.from({ length: 22 }, (_, i) => i);
    expect(paginate(items, 1, 10)).toHaveLength(10);
    expect(paginate(items, 3, 10)).toEqual([20, 21]);
    expect(pageCount(22, 10)).toBe(3);
    expect(pageCount(0, 10)).toBe(1);
  });
});
