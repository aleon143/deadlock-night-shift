import { test } from '@playwright/test';

// Produces site/docs/gallery.png for design review: `npm run screenshot`.
test('gallery screenshot', async ({ page }) => {
  await page.goto('/dev/components/');
  await page.locator('#match').scrollIntoViewIfNeeded();
  await page.locator('.plot svg').waitFor();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: 'docs/gallery.png', fullPage: true });
});
