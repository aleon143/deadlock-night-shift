import { expect, test } from '@playwright/test';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { DATA_DIR, expectNoSeriousViolations, idsOf } from './entity-helpers';
import { openFilters } from './journey-utils';

// J1 (plan §17), the leg from a match to its players and their team: match → player → team.
// Also covers the players and teams lists the leg starts from.
test.describe('J1 match → player → team', () => {
  test('match → player → team', async ({ page }) => {
    test.skip(!existsSync('src/pages/match'), 'the match page (Task 2) is not on this branch yet');
    const players = new Set(idsOf('player'));
    // A match page with a link to a built player page.
    let reached = false;
    for (const matchId of idsOf('match')) {
      await page.goto(`/match/${matchId}/`);
      const hrefs = await page.locator('main a[href*="/player/"]').evaluateAll((as) => as.map((a) => a.getAttribute('href') ?? ''));
      const href = hrefs.find((h) => players.has(h.split('/').filter(Boolean).pop() ?? ''));
      if (!href) continue;
      await page.locator(`main a[href="${href}"]`).first().click();
      reached = true;
      break;
    }
    expect(reached, 'a match page linking to a player page').toBe(true);

    await expect(page).toHaveURL(/\/player\/\d+\/$/);
    await expect(page.getByRole('heading', { level: 2, name: 'Record and averages' })).toBeVisible();
    await expect(page.getByRole('heading', { level: 2, name: 'Hero pool' })).toBeVisible();
    await expectNoSeriousViolations(page);

    const team = page.locator('header a[href*="/team/"], main a[href*="/team/"]').first();
    const teamName = (await team.textContent())?.trim() ?? '';
    await team.click();
    await expect(page).toHaveURL(/\/team\/[^/]+\/$/);
    await expect(page.getByRole('heading', { level: 1, name: teamName })).toBeVisible();
    await expect(page.getByRole('heading', { level: 2, name: 'Objective habits' })).toBeVisible();
    await expectNoSeriousViolations(page);
  });

  test('players list: threshold and scope survive reload, rows link to players', async ({ page }) => {
    await page.goto('/players/');
    const table = page.getByRole('table', { name: 'Players' });
    await expect(table).toBeVisible();
    await expectNoSeriousViolations(page);

    await page.getByLabel('Min games').selectOption('1');
    await expect(page).toHaveURL(/[?&]min=1/);
    await openFilters(page);
    const side = page.getByLabel('Side');
    await side.selectOption('amber');
    await expect(page).toHaveURL(/[?&]side=amber/);
    await expect(table.locator('tbody tr').first()).toBeVisible();
    await page.reload();
    await expect(page.getByLabel('Min games')).toHaveValue('1');
    await expect(page.getByLabel('Side')).toHaveValue('amber');
    await expect(page.getByRole('table', { name: 'Players' }).locator('tbody tr').first()).toBeVisible();

    const first = page.getByRole('table', { name: 'Players' }).locator('a[href*="/player/"]').first();
    if ((await first.count()) > 0) {
      await first.click();
      await expect(page).toHaveURL(/\/player\/\d+\/$/);
    }
  });

  test('a failed facts request does not block the default scope after reset', async ({ page }) => {
    // Codex phase 3 r1: reset after a failed scope change left the error state on screen.
    await page.route('**/data/facts/player_match.json', (route) => route.abort());
    await page.goto('/players/?side=amber');
    await expect(page.getByRole('alert').or(page.getByText(/failed/i)).first()).toBeVisible();
    await page.getByRole('search', { name: 'Player filters' }).getByRole('button', { name: 'Reset' }).click();
    await expect(page).not.toHaveURL(/side=/);
    await expect(page.getByRole('table', { name: 'Players' }).locator('tbody tr').first()).toBeVisible();
  });

  test('teams list links to team pages', async ({ page }) => {
    await page.goto('/teams/');
    const table = page.getByRole('table', { name: 'Teams' });
    await expect(table).toBeVisible();
    await expectNoSeriousViolations(page);
    const link = table.locator('a[href*="/team/"]').first();
    const name = (await link.textContent())?.trim() ?? '';
    await link.click();
    await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
  });

  test('team page leads with the current roster cards, visible without scrolling', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    const teamId = idsOf('team').find((id) => {
      const data = JSON.parse(readFileSync(join(DATA_DIR, 'pages', 'team', `${id}.json`), 'utf8')) as { current_roster: unknown[] };
      return data.current_roster.length > 0;
    });
    expect(teamId, 'a fixture team with a current roster').toBeTruthy();
    const roster = (JSON.parse(readFileSync(join(DATA_DIR, 'pages', 'team', `${teamId}.json`), 'utf8')) as { current_roster: unknown[] }).current_roster;
    await page.goto(`/team/${teamId}/`);
    const heading = page.getByRole('heading', { level: 2, name: 'Current roster' });
    await expect(heading).toBeInViewport();
    const cards = page.getByTestId('roster-card');
    await expect(cards).toHaveCount(roster.length);
    await expect(cards.first()).toBeInViewport();
    for (const card of await cards.all()) {
      await expect(card.locator('a[href*="/player/"]').first()).toBeVisible();
    }
    await cards.first().locator('a[href*="/player/"]').first().click();
    await expect(page).toHaveURL(/\/player\/\d+\/$/);
  });
});
