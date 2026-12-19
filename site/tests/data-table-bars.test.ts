import { render } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import DataTable from '../src/components/DataTable.svelte';
import type { Column, TableRow } from '../src/lib/table-types';

const rows: TableRow[] = [
  { id: 'a', hue: '#ff8800', cells: { name: { text: 'A' }, v: 10, wr: 0.6 } },
  { id: 'b', cells: { name: { text: 'B' }, v: 5, wr: 0.4 } },
  { id: 'c', cells: { name: { text: 'C' }, v: null, wr: null } },
];

function table(columns: Column[], pageSize = 25, data = rows) {
  return render(DataTable, { id: 't', caption: 'Bars', columns, rows: data, pageSize, initialSort: { key: 'v', direction: 'descending' } });
}

describe('DataTable bars', () => {
  const cols: Column[] = [
    { key: 'name', label: 'Name' },
    { key: 'v', label: 'V', kind: 'int', bar: { hue: 'row' } },
  ];

  it('renders one aria-hidden bar per row, number unchanged', () => {
    const { container } = table(cols);
    const bars = [...container.querySelectorAll('.bar')];
    expect(bars).toHaveLength(3);
    expect(bars.every((b) => b.getAttribute('aria-hidden') === 'true')).toBe(true);
    expect(bars.map((b) => (b as HTMLElement).style.getPropertyValue('--w'))).toEqual(['100%', '50%', '0%']);
    expect(container.querySelector('tbody td')?.textContent).toContain('10');
  });

  it('measures against all rows even when paged', () => {
    const { container } = table(cols, 1);
    const bars = [...container.querySelectorAll('.bar')];
    expect(bars).toHaveLength(1);
    // A larger value on a later page sets the scale: the first (descending) page is 20 -> 100%,
    // and the 10 on page 2 would be 50%, so ascending page 1 (5) is 25%.
    const many = [...rows, { id: 'd', cells: { name: { text: 'D' }, v: 20, wr: 0.5 } }];
    const asc = render(DataTable, { id: 'u', caption: 'x', columns: cols, rows: many, pageSize: 1, initialSort: { key: 'v', direction: 'ascending' } });
    expect((asc.container.querySelector('.bar') as HTMLElement).style.getPropertyValue('--w')).toBe('25%');
  });

  it('renders a mid tick and a row hue', () => {
    const { container } = table([
      { key: 'name', label: 'Name' },
      { key: 'wr', label: 'WR', kind: 'pct', bar: { mid: 0.5, hue: 'row' } },
    ]);
    expect(container.querySelectorAll('.bar-mid')).toHaveLength(3);
    const first = container.querySelector('tbody tr') as HTMLElement;
    expect(first.style.getPropertyValue('--row-hue')).toBe('#ff8800');
  });

  it('draws no bar for columns without the option and no NaN for all-zero columns', () => {
    const zero = rows.map((r) => ({ ...r, cells: { ...r.cells, v: 0 } }));
    const { container } = table(cols, 25, zero);
    for (const b of container.querySelectorAll('.bar')) expect((b as HTMLElement).style.getPropertyValue('--w')).toBe('0%');
    const none = table([{ key: 'name', label: 'Name' }, { key: 'v', label: 'V', kind: 'int' }]);
    expect(none.container.querySelectorAll('.bar')).toHaveLength(0);
  });
});
