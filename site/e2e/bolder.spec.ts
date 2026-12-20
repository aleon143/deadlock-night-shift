import { expect, test } from '@playwright/test';
import { waitForIslands } from './journey-utils';

// Clarity task 3: bolder palette (background wash, table header tint, hero colour edge on rows).
test.describe('bolder palette', () => {
  test('the page background carries a teal and a violet wash', async ({ page }) => {
    await page.goto('/');
    const bg = await page.evaluate(() => {
      const s = getComputedStyle(document.body);
      return { image: s.backgroundImage, colour: s.backgroundColor };
    });
    expect(bg.colour).toBe('rgb(7, 11, 16)');
    expect(bg.image.match(/radial-gradient/g)?.length).toBe(2);
    expect(bg.image).toContain('rgba(94, 242, 234, 0.1)');
    expect(bg.image).toContain('rgba(120, 90, 220, 0.12)');
  });

  test('table headers have a teal tint and --text labels', async ({ page }) => {
    await page.goto('/matches/');
    await waitForIslands(page);
    const th = page.locator('table thead th').first();
    await expect(th).toBeVisible();
    const css = await th.evaluate((el) => {
      const s = getComputedStyle(el);
      return { image: s.backgroundImage, colour: s.color };
    });
    expect(css.image).toContain('linear-gradient');
    expect(css.image).toContain('rgba(94, 242, 234, 0.16)');
    expect(css.colour).toBe('rgb(243, 248, 251)');
  });

  test('heroes table rows carry a hero-colour edge on the first cell', async ({ page }) => {
    await page.goto('/heroes/');
    await waitForIslands(page);
    const row = page.locator('table tbody tr.hued').first();
    await expect(row).toBeVisible();
    const hue = await row.evaluate((el) => getComputedStyle(el).getPropertyValue('--row-hue').trim());
    expect(hue).toMatch(/^#[0-9a-f]{6}$/i);
    const shadow = await row.locator('th').first().evaluate((el) => getComputedStyle(el).boxShadow);
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hue.slice(i, i + 2), 16));
    expect(shadow).toContain(`rgb(${r}, ${g}, ${b}) 3px 0px 0px 0px inset`);
  });
});
