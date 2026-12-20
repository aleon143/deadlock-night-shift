import { expect, test } from '@playwright/test';
import { expectNoSeriousA11yViolations, waitForIslands } from './journey-utils';

// Owner decision 2026-12-20: Glossary, Coverage and Data leave the main nav for one "About the
// data" link; each of the three pages keeps its URL and shows the same tab strip.

const PAGES = [
  { path: '/glossary/', tab: "How it's counted", h1: "How it's counted" },
  { path: '/coverage/', tab: 'Coverage', h1: 'Coverage' },
  { path: '/data/', tab: 'Data', h1: 'Data exports' },
];

test('the main nav has one "About the data" link and no Glossary, Coverage or Data links', async ({ page }) => {
  await page.goto('/');
  const nav = page.getByRole('navigation', { name: 'Main' });
  await expect(nav.getByRole('link')).toHaveCount(8);
  await expect(nav.getByRole('link', { name: 'About the data', exact: true })).toHaveCount(1);
  await expect(nav.getByRole('link', { name: 'About the data', exact: true })).not.toHaveAttribute('aria-current', 'page');
  for (const name of ['Glossary', 'Coverage', 'Data']) {
    await expect(nav.getByRole('link', { name, exact: true })).toHaveCount(0);
  }
  await expect(page.getByRole('navigation', { name: 'About the data' })).toHaveCount(0);
});

for (const p of PAGES) {
  test(`${p.path}: tab strip marks "${p.tab}", the nav marks About the data, no serious axe violations`, async ({ page }) => {
    await page.goto(p.path);
    await waitForIslands(page);
    await expect(page.getByRole('heading', { level: 1, name: p.h1 })).toBeVisible();

    const main = page.getByRole('navigation', { name: 'Main' });
    // The About link leads to /glossary/: "page" there, "true" (current section) on Coverage and Data.
    const aboutCurrent = p.path === '/glossary/' ? 'page' : 'true';
    await expect(main.getByRole('link', { name: 'About the data', exact: true })).toHaveAttribute('aria-current', aboutCurrent);
    await expect(main.locator('[aria-current]')).toHaveCount(1);

    const tabs = page.getByRole('navigation', { name: 'About the data' });
    await expect(tabs.getByRole('link')).toHaveText(PAGES.map((x) => x.tab));
    await expect(tabs.locator('[aria-current="page"]')).toHaveCount(1);
    await expect(tabs.getByRole('link', { name: p.tab, exact: true })).toHaveAttribute('aria-current', 'page');

    // The focus ring is not clipped by the scrolling strip: the ul leaves room above and below the links.
    const room = await tabs.evaluate((nav) => {
      const ul = nav.querySelector('ul')?.getBoundingClientRect();
      const a = nav.querySelector('a')?.getBoundingClientRect();
      if (!ul || !a) return { top: -1, bottom: -1 };
      return { top: a.top - ul.top, bottom: ul.bottom - a.bottom };
    });
    expect(room.top).toBeGreaterThanOrEqual(2);
    expect(room.bottom).toBeGreaterThanOrEqual(2);

    await expectNoSeriousA11yViolations(page);
  });
}

test('at 375px the About the data nav link stays on one line', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto('/coverage/');
  const link = page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'About the data', exact: true });
  await link.scrollIntoViewIfNeeded();
  // One line of text: the label's line boxes all share one top.
  const fits = await link.evaluate((el) => {
    const range = document.createRange();
    range.selectNodeContents(el);
    const tops = new Set([...range.getClientRects()].map((r) => Math.round(r.top)));
    return { white: getComputedStyle(el).whiteSpace, lines: tops.size };
  });
  expect(fits.white).toBe('nowrap');
  expect(fits.lines).toBe(1);
});

test('the tabs navigate between the three pages, by click and by keyboard', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'About the data', exact: true }).click();
  await expect(page).toHaveURL(/\/glossary\/$/);

  const tabs = page.getByRole('navigation', { name: 'About the data' });
  await tabs.getByRole('link', { name: 'Coverage', exact: true }).click();
  await expect(page).toHaveURL(/\/coverage\/$/);
  await expect(page.getByRole('heading', { level: 1, name: 'Coverage' })).toBeVisible();

  await tabs.getByRole('link', { name: 'Coverage', exact: true }).focus();
  await page.keyboard.press('Tab');
  await expect(tabs.getByRole('link', { name: 'Data', exact: true })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/data\/$/);
  await expect(page.getByRole('heading', { level: 1, name: 'Data exports' })).toBeVisible();

  await page.getByRole('navigation', { name: 'About the data' }).getByRole('link', { name: "How it's counted", exact: true }).click();
  await expect(page).toHaveURL(/\/glossary\/$/);
});

test('glossary anchors and the coverage events anchor still resolve at the old URLs', async ({ page }) => {
  await page.goto('/glossary/#win_rate');
  await expect(page.locator('#win_rate-name')).toBeInViewport();
  await page.goto('/coverage/#events-title');
  await expect(page.locator('#events-title')).toBeInViewport();
});

test('at 375 px the tab strip fits without page overflow', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  for (const p of PAGES) {
    await page.goto(p.path);
    const tabs = page.getByRole('navigation', { name: 'About the data' });
    for (const x of PAGES) await expect(tabs.getByRole('link', { name: x.tab, exact: true })).toBeInViewport({ ratio: 1 });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, `${p.path} overflows`).toBeLessThanOrEqual(0);
  }
});

test('the gallery shows the tab strip in each of its three states', async ({ page }) => {
  await page.goto('/dev/components/');
  const block = page.locator('#about-tabs');
  await expect(block.getByRole('navigation')).toHaveCount(3);
  for (const [i, name] of PAGES.map((x) => x.tab).entries()) {
    const strip = block.getByRole('navigation').nth(i);
    await expect(strip.locator('[aria-current="page"]')).toHaveText(name);
  }
});
