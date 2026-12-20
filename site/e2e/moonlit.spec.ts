import { expect, test } from '@playwright/test';
import { MOON_NAMES } from '../src/lib/moon';

test.describe('moonlit', () => {
  test('moonlit: gallery shows all eight phases', async ({ page }) => {
    await page.goto('/dev/components/');
    await page.evaluate(() => document.querySelectorAll('details').forEach((d) => d.setAttribute('open', '')));
    const moons = page.locator('#moon-sample .moon');
    await expect(moons).toHaveCount(8);
    for (let i = 0; i < 8; i++) {
      const moon = moons.nth(i);
      await expect(moon).toHaveAttribute('data-phase', String(i));
      await expect(moon.locator('svg')).toHaveAttribute('aria-hidden', 'true');
      await expect(moon.locator('.visually-hidden')).toHaveText(MOON_NAMES[i] as string);
      await expect(moon).toHaveAttribute('title', MOON_NAMES[i] as string);
    }
  });
});
