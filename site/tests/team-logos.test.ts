import { render } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import DataTable from '../src/components/DataTable.svelte';
import EntityChip from '../src/components/EntityChip.svelte';
import { headToHeadRows, standingsRows, teamTableRows } from '../src/lib/entity-tables';
import { href, teamLogoCell } from '../src/lib/nav';
import type { PageTeams } from '../src/lib/contracts.gen';
import type { Column, TableRow } from '../src/lib/table-types';
import teamsExample from '../../contracts/examples/page-teams.json';

const LOGO = 'data/teams/cloud9/logo.webp';

describe('EntityChip team logo (contract 1.3.0, docs/schema.md "Team logos")', () => {
  it('renders a decorative 24 px image on the surface backing and no text badge', () => {
    const { container } = render(EntityChip, { kind: 'team', name: 'Cloud9', logo: href(LOGO), href: '/team/cloud9/' });
    const img = container.querySelector('.team-logo img');
    expect(img).not.toBeNull();
    expect(img?.getAttribute('src')).toBe(href(LOGO));
    expect(img?.getAttribute('alt')).toBe('');
    expect(img?.getAttribute('width')).toBe('24');
    expect(img?.getAttribute('height')).toBe('24');
    expect(img?.getAttribute('loading')).toBe('lazy');
    expect(container.querySelector('.team-badge')).toBeNull();
    expect(container.querySelector('a.name')?.textContent).toBe('Cloud9');
  });

  it('keeps the text badge without a logo', () => {
    for (const logo of [null, undefined]) {
      const { container, unmount } = render(EntityChip, { kind: 'team', name: 'Team Focus', logo });
      expect(container.querySelector('img')).toBeNull();
      expect(container.querySelector('.team-badge')?.textContent).toBe('TF');
      unmount();
    }
  });

  it('falls back to the text badge when the logo fails to load', async () => {
    const { container } = render(EntityChip, { kind: 'team', name: 'Cloud9', logo: href(LOGO) });
    container.querySelector('img')?.dispatchEvent(new Event('error'));
    await Promise.resolve();
    expect(container.querySelector('img')).toBeNull();
    expect(container.querySelector('.team-badge')?.textContent).toBe('C');
  });
});

describe('team cells', () => {
  it('teamLogoCell resolves the path under the site base and is empty without a logo', () => {
    expect(teamLogoCell({ logo: LOGO })).toEqual({ logo: href(LOGO) });
    expect(teamLogoCell({ logo: null })).toEqual({});
    expect(teamLogoCell({})).toEqual({});
  });

  it('table builders carry the logo of a team and leave the cell text-only without one', () => {
    const withLogo = { team_id: 'cloud9', name: 'Cloud9', logo: LOGO };
    const without = { team_id: 'pkp', name: 'PKP', logo: null };
    const opponents = headToHeadRows([
      { opponent: withLogo, series_wins: 1, series_losses: 0, game_wins: 2, game_losses: 0 },
      { opponent: without, series_wins: 0, series_losses: 1, game_wins: 0, game_losses: 2 },
    ] as never);
    expect(opponents[0]?.cells.opponent).toMatchObject({ text: 'Cloud9', logo: href(LOGO) });
    expect(opponents[1]?.cells.opponent).not.toHaveProperty('logo');
    const [row] = (teamsExample as PageTeams).rows;
    if (!row) throw new Error('example needs a team row');
    const listed = teamTableRows([{ ...row, team: withLogo }, row]);
    expect(listed[0]?.cells.team).toMatchObject({ logo: href(LOGO) });
    expect(listed[1]?.cells.team).not.toHaveProperty('logo');
    const ranked = standingsRows({ rows: [{ team: withLogo, rank: 1, series_wins: 1, series_losses: 0 }] } as never);
    expect(ranked[0]?.cells.team).toMatchObject({ logo: href(LOGO) });
  });
});

describe('teams list aliases (Codex visual refresh r1, finding 1)', () => {
  it('drops an alias equal to the name, so "aka" lists only other names', () => {
    const [row] = (teamsExample as PageTeams).rows;
    if (!row) throw new Error('example needs a team row');
    const wip = { ...row, team: { ...row.team, name: 'WORK IN PROGRESS' }, aliases: ['WORK IN PROGRESS', 'work in progress '] };
    const c9 = { ...row, team: { ...row.team, name: 'Cloud9' }, aliases: ['Cloud9', 'Melee Creeps'] };
    const [a, b] = teamTableRows([wip, c9]);
    expect(a?.cells.team).not.toHaveProperty('sub');
    expect(b?.cells.team).toMatchObject({ sub: 'aka Melee Creeps' });
  });
});

describe('DataTable team logo', () => {
  const columns: Column[] = [{ key: 'team', label: 'Team' }, { key: 'v', label: 'V', kind: 'int' }];
  const rows: TableRow[] = [
    { id: 'a', cells: { team: { text: 'Cloud9', href: '/team/cloud9/', logo: href(LOGO) }, v: 3 } },
    { id: 'b', cells: { team: { text: 'PKP', href: '/team/pkp/' }, v: 1 } },
  ];

  it('draws the logo before the linked name in the first column, none for a text-only cell', () => {
    const { container } = render(DataTable, { id: 't', caption: 'Teams', columns, rows, pageSize: 25 });
    const [first, second] = [...container.querySelectorAll('tbody tr')];
    const img = first?.querySelector('.logo img');
    expect(img?.getAttribute('src')).toBe(href(LOGO));
    expect(img?.getAttribute('alt')).toBe('');
    expect(first?.querySelector('.logo')?.getAttribute('aria-hidden')).toBe('true');
    expect(first?.querySelector('a.entity')?.textContent).toBe('Cloud9');
    expect(second?.querySelector('.logo')).toBeNull();
    expect(second?.querySelector('a.entity')?.textContent).toBe('PKP');
  });

  it('also draws it in a later column', () => {
    const cols: Column[] = [{ key: 'v', label: 'V', kind: 'int' }, { key: 'team', label: 'Team' }];
    const { container } = render(DataTable, { id: 't2', caption: 'Teams', columns: cols, rows, pageSize: 25 });
    expect(container.querySelectorAll('tbody td .logo img')).toHaveLength(1);
  });
});
