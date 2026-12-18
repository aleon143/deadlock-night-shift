import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import MatchesExplorer from '../src/components/MatchesExplorer.svelte';
import PlayersExplorer from '../src/components/PlayersExplorer.svelte';
import type { PageMatches, PagePlayers } from '../src/lib/contracts.gen';
import { headRows, INITIAL_ROWS } from '../src/lib/initial-rows';
import { matchFilterDefs } from '../src/lib/matches-list';

// Codex phase 6 r2: with more rows than the page embeds, a failed full-list request must not
// pass the newest 100 off as the whole list (no sorting, a visible error), and a successful one
// must not send the reader back to page 1.

const fixture = JSON.parse(
  readFileSync(resolve(__dirname, 'fixtures/data/pages/matches.json'), 'utf-8'),
) as PageMatches;

// 120 distinct matches, one a day, built from the fixture's rows.
const all: PageMatches['rows'] = Array.from({ length: 120 }, (_, i) => {
  const base = fixture.rows[i % fixture.rows.length];
  if (!base) throw new Error('empty fixture');
  const day = new Date(Date.UTC(2026, 0, 1) + i * 86_400_000).toISOString();
  return { ...base, match_id: 900_000 + i, start_time: day };
});
const first = headRows(all, INITIAL_ROWS, (row) => row.start_time);
const filters = matchFilterDefs(fixture, { players: [], heroes: [] });

function mount(fetcher: typeof fetch) {
  vi.stubGlobal('fetch', fetcher);
  return render(MatchesExplorer, {
    payload: { rows: first, dimensions: fixture.dimensions },
    filters,
    rowsUrl: '/data/pages/matches.json',
    totalRows: all.length,
  });
}

const sortButtons = () => screen.getByRole('table', { name: 'Matches' }).querySelectorAll('th button');
const currentPage = () => document.querySelector('[aria-current="page"]')?.getAttribute('aria-label');

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('MatchesExplorer with deferred rows', () => {
  it('names the subset, turns sorting off and shows an error when the full list fails', async () => {
    mount((async () => new Response('', { status: 503 })) as typeof fetch);
    await screen.findByText('Could not load all matches');
    expect(screen.getByTestId('sample-size').textContent).toContain('Newest 100 of 120 matches');
    expect(sortButtons()).toHaveLength(0);
  });

  it('keeps the selected page when the full list arrives, then sorts all of it', async () => {
    let release: (r: Response) => void = () => {};
    mount((() => new Promise<Response>((resolve) => (release = resolve))) as typeof fetch);
    expect(sortButtons()).toHaveLength(0);
    await fireEvent.click(screen.getByRole('button', { name: 'Page 2' }));
    expect(currentPage()).toBe('Page 2');

    release(new Response(JSON.stringify({ rows: all }), { status: 200 }));
    await waitFor(() => expect(sortButtons().length).toBeGreaterThan(0));
    expect(currentPage()).toBe('Page 2');
    expect(screen.getByTestId('sample-size').textContent).toContain('120 of 120 matches');
    expect(screen.queryByText('Could not load all matches')).toBeNull();
  });
});

describe('PlayersExplorer with deferred rows', () => {
  const players = JSON.parse(
    readFileSync(resolve(__dirname, 'fixtures/data/pages/players.json'), 'utf-8'),
  ) as PagePlayers;
  // 120 distinct players with 1..120 games; the page embeds the 100 with the most.
  const allPlayers: PagePlayers['rows'] = Array.from({ length: 120 }, (_, i) => {
    const base = players.rows[i % players.rows.length];
    if (!base) throw new Error('empty fixture');
    return { ...base, player: { ...base.player, account_id: 800_000 + i, name: `P${i}` }, games: i + 1 };
  });
  const firstPlayers = headRows(allPlayers, INITIAL_ROWS, (row) => row.games);

  function mountPlayers(fetcher: typeof fetch) {
    vi.stubGlobal('fetch', fetcher);
    return render(PlayersExplorer, {
      rows: firstPlayers,
      dimensions: fixture.dimensions,
      minGamesDefault: 1,
      factsUrl: '/data/facts/player_match.json',
      rowsUrl: '/data/pages/players.json',
      initialCounts: { shown: allPlayers.length, total: allPlayers.length },
    });
  }
  const playerSorts = () => screen.getByRole('table', { name: 'Players' }).querySelectorAll('th button');

  it('names the subset, turns sorting off and shows an error when the full list fails', async () => {
    mountPlayers((async () => new Response('', { status: 503 })) as typeof fetch);
    await screen.findByText('Could not load all players');
    expect(document.body.textContent).toContain('Top 100 by games of 120 players');
    expect(playerSorts()).toHaveLength(0);
    // The embedded players stay usable: real rows with player links, not an empty state.
    expect(screen.getByRole('table', { name: 'Players' }).querySelectorAll('tbody a[href*="/player/"]').length).toBeGreaterThan(0);
  });

  it('keeps the selected page when the full list arrives', async () => {
    let release: (r: Response) => void = () => {};
    mountPlayers((() => new Promise<Response>((resolve) => (release = resolve))) as typeof fetch);
    await fireEvent.click(screen.getByRole('button', { name: 'Page 2' }));
    expect(currentPage()).toBe('Page 2');
    release(new Response(JSON.stringify({ rows: allPlayers }), { status: 200 }));
    await waitFor(() => expect(playerSorts().length).toBeGreaterThan(0));
    expect(currentPage()).toBe('Page 2');
    expect(document.body.textContent).toContain('120 of 120 players');
  });
});
