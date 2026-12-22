import { expect, test, type Page, type Route } from '@playwright/test';
import type { FactsPlayerMatch, PageLeaderboards } from '../src/lib/contracts.gen';
import { fixture, waitForIslands } from './journey-utils';

// Codex phase 4 r1: the heroes and leaderboards explorers must return to their default payload
// after Reset, even when the facts request failed or fails later; and the leaderboard notes
// (threshold exemption, unranked players, games without a stat) must be visible.

const leaderboards = fixture<PageLeaderboards>('pages/leaderboards.json');

interface Explorer {
  name: string;
  path: string;
  facts: string;
  filters: string;
  table: string;
}

const EXPLORERS: Explorer[] = [
  { name: 'heroes', path: '/heroes/', facts: '**/data/facts/hero_match.json', filters: 'Hero filters', table: 'Heroes' },
  {
    name: 'leaderboards',
    path: '/leaderboards/',
    facts: '**/data/facts/player_match.json',
    filters: 'Leaderboard filters',
    table: 'Win rate leaderboard',
  },
];

async function reset(page: Page, explorer: Explorer) {
  await page.getByRole('search', { name: explorer.filters }).getByRole('button', { name: 'Reset' }).click();
  await expect(page).not.toHaveURL(/side=/);
}

for (const explorer of EXPLORERS) {
  test.describe(`${explorer.name} explorer recovers on Reset`, () => {
    test('a failed facts request does not block the default scope after Reset', async ({ page }) => {
      await page.route(explorer.facts, (route) => route.abort());
      await page.goto(`${explorer.path}?side=amber`);
      await waitForIslands(page);
      await expect(page.getByRole('alert')).toBeVisible();
      await reset(page, explorer);
      await expect(page.getByRole('alert')).toHaveCount(0);
      await expect(page.getByRole('table', { name: explorer.table }).locator('tbody tr').first()).toBeVisible();
    });

    test('a request that fails after Reset is ignored', async ({ page }) => {
      let release = () => {};
      const gate = new Promise<void>((resolve) => (release = resolve));
      let requested = false;
      await page.route(explorer.facts, async (route: Route) => {
        requested = true;
        await gate;
        await route.abort();
      });
      await page.goto(`${explorer.path}?side=amber`);
      await waitForIslands(page);
      await expect.poll(() => requested).toBe(true);
      await reset(page, explorer);
      const rows = page.getByRole('table', { name: explorer.table }).locator('tbody tr');
      await expect(rows.first()).toBeVisible();
      const failed = page.waitForEvent('requestfailed', (request) => request.url().includes('/data/facts/'));
      release();
      await failed;
      // Give the island a moment to process the failure, then the default view must still show.
      await page.waitForTimeout(200);
      await expect(page.getByRole('alert')).toHaveCount(0);
      await expect(rows.first()).toBeVisible();
    });
  });
}

test.describe('leaderboard disclosures', () => {
  test('the threshold exemption and record note show with hidden captions', async ({ page }) => {
    await page.goto('/leaderboards/?stat=win_rate&mode=total');
    await waitForIslands(page);
    // A total ranks every player regardless of Min games.
    await expect(page.getByText(/Every player, no games threshold/)).toBeVisible();
    await expect(page.getByRole('table', { name: 'Win rate leaderboard' })).toHaveAccessibleDescription(/no games threshold/);
    await page.goto('/leaderboards/?stat=kills');
    await waitForIslands(page);
    await expect(page.getByText(`Top ${leaderboards.records_top_n} single-game values`)).toBeVisible();
  });

  test('a total ranking ignores Min games: no control, no pill, no facts request (Codex r1 F1)', async ({ page }) => {
    await page.route('**/data/facts/player_match.json', (route) => route.fulfill({ status: 503 }));
    await page.goto('/leaderboards/?stat=win_rate&mode=total&min=30');
    await waitForIslands(page);
    const filters = page.getByRole('search', { name: 'Leaderboard filters' });
    await expect(page.getByRole('table', { name: 'Win rate leaderboard' }).locator('a[href*="/player/"]').first()).toBeVisible();
    await expect(page.getByRole('alert')).toHaveCount(0);
    await expect(filters.getByText('Min games')).toHaveCount(0);
    // The threshold is kept for the average ranking.
    await filters.getByLabel('Rank by').selectOption('average');
    await expect(filters.getByLabel('Min games')).toHaveValue('30');
  });

  test('unranked players and games without the stat are counted on screen', async ({ page }) => {
    const facts = fixture<FactsPlayerMatch>('facts/player_match.json');
    const account = facts.rows[0]?.account_id;
    // One player never has damage recorded: unranked on the damage boards, and each of their
    // games is left out of the damage record.
    const missing = facts.rows.filter((row) => row.account_id === account && row.side === facts.rows[0]?.side).length;
    const served: FactsPlayerMatch = {
      ...facts,
      rows: facts.rows.map((row) => (row.account_id === account ? { ...row, damage: null } : row)),
    };
    await page.route('**/data/facts/player_match.json', (route) => route.fulfill({ json: served }));
    await page.goto(`/leaderboards/?stat=damage_per_min&mode=total&side=${facts.rows[0]?.side}`);
    await waitForIslands(page);
    await expect(page.getByRole('table', { name: 'Damage per minute leaderboard' })).toBeVisible();
    await expect(page.getByText(/1 without a recorded value not ranked/)).toBeVisible();
    // The linked rule matches what the board does: only players with a recorded value are ranked.
    await expect(page.getByRole('link', { name: "How it's counted" })).toHaveAttribute('href', /glossary\/#leaderboard_total$/);
    await page.goto(`/leaderboards/?stat=damage&side=${facts.rows[0]?.side}`);
    await waitForIslands(page);
    await expect(page.getByText(`${missing} player performances without this stat are left out, not counted as 0`, { exact: false })).toBeVisible();
    await page.goto('/glossary/');
    await expect(page.locator('#leaderboard_total').first()).toContainText('every player with a recorded value');
  });
});
