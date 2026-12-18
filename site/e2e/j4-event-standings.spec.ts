import { expect, test } from '@playwright/test';
import { existsSync } from 'node:fs';
import { expectNoSeriousViolations } from './entity-helpers';

// J4 (plan §17): event page standings → series → match.
test.describe('J4 event standings → series → match', () => {
  test('events list → event → a series game → its match', async ({ page }) => {
    await page.goto('/events/');
    await expect(page.getByRole('heading', { level: 1, name: 'Events' })).toBeVisible();
    await expect(page.getByRole('table', { name: 'Events' })).toBeVisible();
    await expectNoSeriousViolations(page);

    // The first event that has a page and a series with a counted game.
    const eventLinks = page.getByRole('table', { name: 'Events' }).locator('a[href*="/event/"]');
    const count = await eventLinks.count();
    expect(count).toBeGreaterThan(0);
    let found = false;
    for (let i = 0; i < count && !found; i += 1) {
      await page.goto('/events/');
      const link = page.getByRole('table', { name: 'Events' }).locator('a[href*="/event/"]').nth(i);
      await link.click();
      await expect(page).toHaveURL(/\/event\/[^/]+\/$/);
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      await expect(page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: 'Events' })).toBeVisible();
      const gameLinks = page.locator('ul[aria-label^="Series of"] a[href*="/match/"]');
      if ((await gameLinks.count()) === 0) continue;
      found = true;

      // Standings: one table per region ("EU standings", or "Standings" with no region), rows link to teams.
      const standings = page.getByRole('table', { name: /standings$/i });
      await expect(standings.first()).toBeVisible();
      await expect(standings.first().locator('a[href*="/team/"]').first()).toBeVisible();
      await expectNoSeriousViolations(page);

      const game = gameLinks.first();
      const target = await game.getAttribute('href');
      await game.click();
      await expect(page).toHaveURL(new RegExp(`${target}$`));
      // The match page is Task 2's; until it is merged here the link target is all we can check.
      if (existsSync('src/pages/match')) await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    }
    expect(found, 'an event with a counted series game').toBe(true);
  });

  test('keyboard reaches a series game link', async ({ page }) => {
    await page.goto('/events/');
    const link = page.getByRole('table', { name: 'Events' }).locator('a[href*="/event/"]').first();
    await link.focus();
    await page.keyboard.press('Enter');
    await expect(page).toHaveURL(/\/event\//);
    const first = page.locator('ul[aria-label^="Series of"] a').first();
    await first.focus();
    await expect(first).toBeFocused();
  });
});
