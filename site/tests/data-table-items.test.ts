import { render } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import DataTable from '../src/components/DataTable.svelte';
import type { Column, TableRow } from '../src/lib/table-types';

// Codex hero-art r2: a cell's list of entries (a roster's hero pool) must not be keyed by its
// display text: two different heroes may share a name.

const columns: Column[] = [
  { key: 'player', label: 'Player' },
  { key: 'pool', label: 'Hero pool' },
];

function row(items: { text: string; href?: string }[]): TableRow {
  return { id: 'p1', cells: { player: { text: 'Player 1' }, pool: { text: '', items: items.map((i) => ({ ...i, portrait: null })) } } };
}

describe('DataTable cell items', () => {
  it('renders two entries that share a display name', () => {
    const { container } = render(DataTable, {
      id: 't',
      caption: 'Roster',
      columns,
      rows: [row([{ text: 'Twin', href: '/hero/1/' }, { text: 'Twin', href: '/hero/2/' }])],
    });
    const links = [...container.querySelectorAll('ul.items a')].map((a) => a.getAttribute('href'));
    expect(links).toEqual(['/hero/1/', '/hero/2/']);
  });

  it('renders entries without links that share a display name', () => {
    const { container } = render(DataTable, { id: 't', caption: 'Roster', columns, rows: [row([{ text: 'Twin' }, { text: 'Twin' }])] });
    expect(container.querySelectorAll('ul.items li')).toHaveLength(2);
  });
});
