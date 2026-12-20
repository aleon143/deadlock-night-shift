import { expect, test } from '@playwright/test';
import { moonPhase } from '../src/lib/moon';
import { expectNoSeriousA11yViolations, waitForIslands } from './journey-utils';

test.describe('identity: no small moon icons, heavy title', () => {
  for (const path of ['/events/', '/event/ns-week-03/', '/', '/team/cloud9/', '/dev/components/']) {
    test(`no moon-phase icon on ${path}`, async ({ page }) => {
      await page.goto(path);
      await waitForIslands(page);
      await expect(page.locator('.moon')).toHaveCount(0);
      await expect(page.locator('.meta-moon, .moon-cell')).toHaveCount(0);
    });
  }

  test('the event page keeps its Moon over the city with the start-date phase', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/event/ns-week-03/');
    const header = page.locator('main header.page-header');
    await expect(header.locator('.eyebrow svg')).toHaveCount(0);
    if ((await header.getAttribute('data-art')) === 'yes') {
      await expect(header.locator('.moon-city')).toHaveAttribute('data-phase', String(moonPhase('2025-08-27')?.index));
    }
  });

  test('the brand is Cinzel 900 with Stats in the accent', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/');
    const text = page.locator('.topbar .brand-text');
    expect(await text.evaluate((el) => getComputedStyle(el).fontWeight)).toBe('900');
    const sub = page.locator('.topbar .brand-sub');
    const colours = await sub.evaluate((el) => {
      const probe = document.createElement('i');
      probe.style.color = 'var(--accent)';
      document.body.append(probe);
      const accent = getComputedStyle(probe).color;
      probe.remove();
      return { sub: getComputedStyle(el).color, accent };
    });
    expect(colours.sub).toBe(colours.accent);
    expect(await sub.evaluate((el) => getComputedStyle(el).fontWeight)).toBe('800');
    expect(await page.locator('main header.page-header h1').first().evaluate((el) => getComputedStyle(el).fontWeight)).toBe('900');
    expect((await page.locator('.topbar .mark').boundingBox())?.width).toBe(32);
    await expectNoSeriousA11yViolations(page);
  });

  for (const width of [375, 768, 1280]) {
    test(`the header fits at ${width}: brand, search and nav in order, no overflow`, async ({ page }) => {
      await page.setViewportSize({ width, height: 800 });
      await page.goto('/');
      await waitForIslands(page);
      const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(over).toBeLessThanOrEqual(0);
      const brand = await page.locator('.topbar .brand').boundingBox();
      const nav = await page.locator('.topbar .nav').boundingBox();
      const search = await page.locator('.topbar input').first().boundingBox();
      if (!brand || !nav || !search) throw new Error('no box');
      expect(brand.x + brand.width).toBeLessThanOrEqual(width);
      expect(brand.y + brand.height).toBeLessThanOrEqual(nav.y + 1);
      expect(search.y + search.height).toBeLessThanOrEqual(nav.y + 1);
      if (width >= 768) {
        // One row: brand and search share it (their boxes overlap vertically).
        expect(search.y).toBeLessThan(brand.y + brand.height);
        expect(brand.y).toBeLessThan(search.y + search.height);
      } else {
        // Phones keep the layout that predates the heavy title: search on its own row under the brand.
        expect(search.y).toBeGreaterThanOrEqual(brand.y + brand.height - 1);
      }
    });
  }
});

test.describe('event page: links to details read as buttons', () => {
  test('the series link and each game link are bold, teal and boxed', async ({ page }) => {
    await page.goto('/event/ns-week-03/');
    await waitForIslands(page);
    const details = page.locator('.series .details').first();
    const game = page.locator('.series .game > a').first();
    for (const link of [details, game]) {
      await expect(link).toBeVisible();
      const style = await link.evaluate((el) => {
        const cs = getComputedStyle(el);
        const accent = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim();
        const probe = document.createElement('span');
        probe.style.color = accent;
        document.body.append(probe);
        const accentRgb = getComputedStyle(probe).color;
        probe.remove();
        return { weight: cs.fontWeight, color: cs.color, border: cs.borderTopColor, width: cs.borderTopWidth, accentRgb };
      });
      expect(style.weight).toBe('700');
      expect(style.color).toBe(style.accentRgb);
      expect(style.border).toBe(style.accentRgb);
      expect(style.width).toBe('1px');
    }
    // Keyboard focus keeps the standard §13 ring (2px accent), not the hover glow.
    for (const link of [details, game]) {
      await link.focus();
      const shadow = await link.evaluate((el) => getComputedStyle(el).boxShadow);
      expect(shadow).toMatch(/0px 0px 0px 2px/);
    }
    await expectNoSeriousA11yViolations(page);
  });
});
