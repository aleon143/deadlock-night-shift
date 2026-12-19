import { expect, test } from '@playwright/test';
import { fixtureIds, waitForIslands } from './journey-utils';

// Visual refresh 2 (owner decision 2026-12-19): the rating system is hidden until a better
// calculation exists. No link, nav item, column header or heading may mention Elo or ratings.
const team = fixtureIds('team')[0];
const match = fixtureIds('match')[0];
const paths = ['/', '/teams/', `/team/${team}/`, `/match/${match}/`, '/glossary/', '/data/', '/matches/'];

for (const path of paths) {
  test(`no rating system on ${path}`, async ({ page }) => {
    await page.goto(path);
    await waitForIslands(page);
    await expect(page.locator('a[href*="ratings"]')).toHaveCount(0);
    const texts = await page
      .locator('nav, th, h1, h2, h3, [role="columnheader"]')
      .allInnerTexts();
    for (const t of texts) expect(t, `"${t}" on ${path}`).not.toMatch(/\bElo\b|\bRatings?\b/);
  });
}

test('/ratings/ is the 404 page', async ({ page }) => {
  await page.goto('/ratings/');
  await expect(page.getByRole('heading', { level: 1, name: 'Page not found' })).toBeVisible();
});
