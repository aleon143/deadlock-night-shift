import { expect, test } from '@playwright/test';
import { existsSync } from 'node:fs';
import type { PageCoverage } from '../src/lib/contracts.gen';
import { expectNoSeriousViolations, waitForIslands } from './entity-helpers';
import { fixture } from './journey-utils';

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

  test('events list has one "Not counted" column in place of the three count columns', async ({ page }) => {
    await page.goto('/events/');
    await waitForIslands(page);
    const table = page.getByRole('table', { name: 'Events' });
    // On a phone the column is secondary: behind "More columns".
    const more = page.getByRole('button', { name: 'More columns' });
    if (await more.isVisible()) await more.click();
    await expect(table.getByRole('columnheader')).toHaveCount(4);
    for (const old of ['No sides', 'Pending', 'Not in stats']) {
      await expect(table.getByRole('columnheader', { name: old, exact: true })).toHaveCount(0);
    }
    const header = table.getByRole('columnheader', { name: /^Not counted/ });
    // Visible on touch screens too (the header title is a tooltip): games without sides are inside Counted games.
    const note = page.locator('#not-counted-note');
    await expect(note).toContainText('Games without sides count for players and heroes only.');
    await expect(note).toContainText('Pending, forfeit, unavailable and rejected games are not counted.');
    await expect(note.getByRole('link', { name: 'See coverage' })).toHaveAttribute('href', /coverage\/$/);
    // The header explains the three parts to screen readers and in its tooltip.
    await expect(header).toContainText(/sides unknown.*match API.*forfeit, unavailable or rejected/i);
    await expect(header.getByRole('button')).toHaveAttribute('title', /Without sides.*Pending.*Not in stats/);

    // Each event's cell: a dash when all its games count, else the parts, linked to coverage.
    for (const { event, counts } of fixture<PageCoverage>('pages/coverage.json').events) {
      const parts = [
        [counts.eligible_no_sides, 'without sides'],
        [counts.pending_api, 'pending'],
        [counts.forfeit + counts.unavailable + counts.rejected, 'not in stats'],
      ].filter(([n]) => Number(n) > 0);
      const cell = table.getByRole('row').filter({ has: page.getByRole('rowheader', { name: event.name }) }).getByRole('cell').last();
      if (parts.length === 0) {
        await expect(cell).toHaveText('—');
        await expect(cell.getByRole('link')).toHaveCount(0);
      } else {
        await expect(cell).toHaveText(parts.map(([n, label]) => `${n} ${label}`).join(' · '));
        await expect(cell.getByRole('link')).toHaveAttribute('href', /\/coverage\/#events-title$/);
      }
    }

    // Sorting is by the number of games, announced on the header.
    await header.getByRole('button').click();
    await expect(header).toHaveAttribute('aria-sort', 'descending');
    await expectNoSeriousViolations(page);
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
