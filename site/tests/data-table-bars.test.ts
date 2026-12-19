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

  it('takes the caller maxima when given, so a filtered subset keeps the scale', () => {
    // The unfiltered max is 20: the filtered rows (max 10) must not stretch to 100%.
    const { container } = render(DataTable, { id: 'bm', caption: 'x', columns: cols, rows, barMax: { v: 20 }, initialSort: { key: 'v', direction: 'descending' } });
    const widths = [...container.querySelectorAll('.bar')].map((b) => (b as HTMLElement).style.getPropertyValue('--w'));
    expect(widths).toEqual(['50%', '25%', '0%']);
  });

  it('renders a mid tick and a row hue', () => {
    const { container } = table([
      { key: 'name', label: 'Name' },
      { key: 'wr', label: 'WR', kind: 'pct', bar: { mid: 0.5, hue: 'row' } },
    ]);
    // One tick per row with a value; the row with a null value has none.
    const ticks = [...container.querySelectorAll('.bar-mid')] as HTMLElement[];
    expect(ticks).toHaveLength(2);
    // Column max 0.6: a mid of 0.5 sits at 5/6 of the bar.
    for (const tick of ticks) expect(parseFloat(tick.style.getPropertyValue('--m'))).toBeCloseTo((0.5 / 0.6) * 100, 5);
    const first = container.querySelector('tbody tr') as HTMLElement;
    expect(first.style.getPropertyValue('--row-hue')).toBe('#ff8800');
  });

  it('draws no mid tick when the column max is below mid', () => {
    const low = rows.map((r) => ({ ...r, cells: { ...r.cells, wr: 0.3 } }));
    const { container } = table([{ key: 'name', label: 'Name' }, { key: 'wr', label: 'WR', kind: 'pct', bar: { mid: 0.5 } }], 25, low);
    expect(container.querySelectorAll('.bar')).toHaveLength(3);
    expect(container.querySelectorAll('.bar-mid')).toHaveLength(0);
  });

  it('uses 40 px portraits in a column with portraitSize lg', () => {
    const withPortrait = rows.map((r) => ({ ...r, cells: { ...r.cells, name: { text: 'A', portrait: '/p.webp' } } }));
    const lg = table([{ key: 'name', label: 'Name', kind: 'entity', portraitSize: 'lg' }], 25, withPortrait);
    expect(lg.container.querySelector('.portrait.lg img')?.getAttribute('width')).toBe('40');
    const std = table([{ key: 'name', label: 'Name', kind: 'entity' }], 25, withPortrait);
    expect(std.container.querySelector('.portrait.lg')).toBeNull();
  });

  it('draws no bar for columns without the option and no NaN for all-zero columns', () => {
    const zero = rows.map((r) => ({ ...r, cells: { ...r.cells, v: 0 } }));
    const { container } = table(cols, 25, zero);
    for (const b of container.querySelectorAll('.bar')) expect((b as HTMLElement).style.getPropertyValue('--w')).toBe('0%');
    const none = table([{ key: 'name', label: 'Name' }, { key: 'v', label: 'V', kind: 'int' }]);
    expect(none.container.querySelectorAll('.bar')).toHaveLength(0);
  });
});

describe('DataTable row height and logo slot', () => {
  const heightOf = (container: HTMLElement) => container.querySelector('.dt');

  it('only tables with portraits get the tall-row class', () => {
    const plain = render(DataTable, { id: 'p1', caption: 'x', columns: [{ key: 'name', label: 'Name' }], rows: [{ id: 'a', cells: { name: { text: 'A' } } }] });
    expect(heightOf(plain.container)?.classList.contains('has-portraits')).toBe(false);
    const withPortrait = render(DataTable, { id: 'p2', caption: 'x', columns: [{ key: 'name', label: 'Name' }], rows: [{ id: 'a', cells: { name: { text: 'A', portrait: null } } }] });
    expect(heightOf(withPortrait.container)?.classList.contains('has-portraits')).toBe(true);
  });

  it('reserves the logo slot for team cells without a logo when others have one', () => {
    const { container } = render(DataTable, {
      id: 'l',
      caption: 'x',
      columns: [{ key: 'name', label: 'Team' }],
      rows: [
        { id: 'a', cells: { name: { text: 'A', logo: '/l.png' } } },
        { id: 'b', cells: { name: { text: 'B' } } },
      ],
    });
    expect(container.querySelectorAll('tbody .logo')).toHaveLength(1);
    expect(container.querySelectorAll('tbody .logo-slot')).toHaveLength(1);
  });

  it('adds no slot when no team has a logo', () => {
    const { container } = render(DataTable, { id: 'n', caption: 'x', columns: [{ key: 'name', label: 'Team' }], rows: [{ id: 'b', cells: { name: { text: 'B' } } }] });
    expect(container.querySelectorAll('.logo-slot')).toHaveLength(0);
  });
});

describe('DataTable logo column with a missing cell', () => {
  it('keeps the slot and the dash for a null cell in a column that has logos', () => {
    const { container } = render(DataTable, {
      id: 'm',
      caption: 'x',
      columns: [{ key: 'n', label: 'N' }, { key: 'team', label: 'Team', kind: 'entity' }],
      rows: [
        { id: 'a', cells: { n: { text: 'A' }, team: { text: 'T', logo: '/l.png' } } },
        { id: 'b', cells: { n: { text: 'B' }, team: null } },
      ],
    });
    const cells = [...container.querySelectorAll('tbody tr')].map((tr) => tr.querySelectorAll('td')[0]);
    expect(cells[1]?.querySelector('.logo-slot')).not.toBeNull();
    expect(cells[1]?.textContent).toContain('—');
  });
});
