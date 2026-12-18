import { expect, test, type Route } from '@playwright/test';
import type { PageMatches } from '../src/lib/contracts.gen';
import { fixture, waitForIslands } from './journey-utils';

// Phase 6 (owner decision 2026-12-18): /matches/ and /players/ put only their first rows in the
// HTML and fetch the full page payload after mount. The default view never waits for it; any
// other filter waits, and says so when the request fails.

const matches = fixture<PageMatches>('pages/matches.json');
const eventId = matches.rows[0]?.event.event_id ?? '';
const inEvent = matches.rows.filter((r) => r.event.event_id === eventId).length;

const LISTS = [
  { name: 'matches', path: '/matches/', data: '**/data/pages/matches.json', table: 'Matches', loading: 'Loading all matches', failed: 'Could not load all matches' },
  { name: 'players', path: '/players/', data: '**/data/pages/players.json', table: 'Players', loading: 'Loading all players', failed: 'Could not load all players' },
];

for (const list of LISTS) {
  test.describe(`${list.name} list with deferred rows`, () => {
    test('without the full payload the default view shows its first rows, unsorted, and says so', async ({ page }) => {
      await page.route(list.data, (route) => route.abort());
      await page.goto(list.path);
      await waitForIslands(page);
      const table = page.getByRole('table', { name: list.table });
      await expect(table.locator('tbody tr').first()).toBeVisible();
      // Codex phase 6 r2: a failed request must not pass the subset off as the whole list.
      await expect(page.getByRole('alert')).toContainText(list.failed);
      await expect(table.getByRole('columnheader').getByRole('button')).toHaveCount(0);
    });

    test('sorting turns on once the full payload arrives', async ({ page }) => {
      await page.goto(list.path);
      await waitForIslands(page);
      const table = page.getByRole('table', { name: list.table });
      await expect(table.getByRole('columnheader').getByRole('button').first()).toBeVisible();
      await expect(page.getByRole('alert')).toHaveCount(0);
    });

    test('a filter waits for the full payload, then applies', async ({ page }) => {
      let release = () => {};
      const gate = new Promise<void>((resolve) => (release = resolve));
      await page.route(list.data, async (route: Route) => {
        await gate;
        await route.continue();
      });
      await page.goto(`${list.path}?event=${eventId}`);
      await waitForIslands(page);
      await expect(page.getByText(list.loading).first()).toBeVisible();
      release();
      await expect(page.getByRole('table', { name: list.table }).locator('tbody tr').first()).toBeVisible();
      if (list.name === 'matches') {
        await expect(page.getByTestId('sample-size')).toContainText(`${inEvent} of ${matches.rows.length} matches`);
      }
    });

    test('a filter shows an error when the full payload fails', async ({ page }) => {
      await page.route(list.data, (route) => route.abort());
      await page.goto(`${list.path}?event=${eventId}`);
      await waitForIslands(page);
      await expect(page.getByRole('alert')).toBeVisible();
    });
  });
}

