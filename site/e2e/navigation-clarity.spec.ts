/**
 * Navigation and clarity (owner 2026-12-22): long pages have an "On this page" bar, phones show the
 * whole main nav, the list pages scroll with the page, and lists read newest first.
 */
import { expect, test } from '@playwright/test';
import type { PageEvent, PageMatch } from '../src/lib/contracts.gen';
import { mainNav } from '../src/components/about-nav';
import { waitForIslands } from './entity-helpers';
import { fixture, fixtureIds } from './journey-utils';

const LONG = [
  `/team/cloud9/`,
  `/player/${fixtureIds('player')[0]}/`,
  `/hero/${fixtureIds('hero')[0]}/`,
  '/event/ns-week-04/',
  '/series/ns-week-04-eu-finals/',
  ...[1, 2].flatMap((games) => fixtureIds('match').filter((id) => Math.min(2, fixture<PageMatch>(`pages/match/${id}.json`).series_strip.length) === games).slice(0, 1)).map((id) => `/match/${id}/`),
];

for (const path of LONG) {
  test(`the section bar on ${path} lists every link once, in page order, each to a heading`, async ({ page }) => {
    await page.goto(path);
    const nav = page.getByRole('navigation', { name: 'On this page' });
    const targets = await nav.getByRole('link').evaluateAll((els) => els.map((e) => (e as HTMLAnchorElement).hash.slice(1)));
    expect(targets.length).toBeGreaterThan(2);
    const headings = await page.locator('main h2').evaluateAll((els) => els.map((e) => e.id));
    expect(headings.filter((id) => targets.includes(id))).toEqual(targets);
    expect(headings.filter((id) => !targets.includes(id))).toEqual([]);
  });
}

for (const size of [{ width: 1280, height: 800 }, { width: 375, height: 700 }]) {
  test(`a section link brings its heading just below the bar and is marked, at ${size.width} px`, async ({ page }) => {
    await page.setViewportSize(size);
    await page.goto('/team/cloud9/');
    await waitForIslands(page);
    const nav = page.getByRole('navigation', { name: 'On this page' });
    for (const name of ['Match history', 'Heroes', 'Bans', 'Roster history']) {
      const link = nav.getByRole('link', { name, exact: true });
      await link.click();
      await expect(link).toHaveAttribute('aria-current', 'true');
      await expect(link).toBeInViewport({ ratio: 1 });
      await expect(nav.locator('[aria-current]')).toHaveCount(1);
      const id = (await link.getAttribute('href'))?.slice(1) ?? '';
      const bar = await nav.boundingBox();
      const heading = await page.locator(`#${id}`).boundingBox();
      expect(heading?.y ?? 0, `${name} is not under the bar`).toBeGreaterThanOrEqual((bar?.y ?? 0) + (bar?.height ?? 0));
      await expect(page.locator(`#${id}`)).toBeInViewport({ ratio: 1 });
    }
    // Scrolling on by hand moves the mark.
    await page.evaluate(() => window.scrollTo(0, 0));
    await expect(nav.getByRole('link', { name: 'Roster history' })).not.toHaveAttribute('aria-current');
  });
}

for (const size of [{ width: 1920, height: 1080 }, { width: 2560, height: 1440 }, { width: 900, height: 1200 }, { width: 375, height: 812 }]) {
  test(`every section link brings its heading to the bar, the last ones too, at ${size.width} px`, async ({ page }) => {
    await page.setViewportSize(size);
    // The match with the most Mid boss rows: they push Pauses down where the two sections stack.
    const bosses = (id: string) => fixture<PageMatch>(`pages/match/${id}.json`).mid_boss.length;
    const busiest = fixtureIds('match').reduce((a, b) => (bosses(b) > bosses(a) ? b : a));
    for (const path of [...LONG, `/match/${busiest}/`]) {
      await page.goto(path);
      await waitForIslands(page);
      const nav = page.getByRole('navigation', { name: 'On this page' });
      for (const link of await nav.getByRole('link').all()) {
        await link.click();
        const id = (await link.getAttribute('href'))?.slice(1) ?? '';
        const bar = await nav.boundingBox();
        const heading = await page.locator(`#${id}`).boundingBox();
        const gap = (heading?.y ?? 0) - ((bar?.y ?? 0) + (bar?.height ?? 0));
        expect(gap, `${path} ${id}`).toBeGreaterThanOrEqual(0);
        expect(gap, `${path} ${id}`).toBeLessThanOrEqual(40);
      }
    }
  });
}

test('short sections do not end a page: Teams follows Record, Roster history precedes Head-to-head', async ({ page }) => {
  const labels = () => page.getByRole('navigation', { name: 'On this page' }).getByRole('link').allInnerTexts();
  await page.goto(`/player/${fixtureIds('player')[0]}/`);
  expect((await labels()).slice(0, 2)).toEqual(['Record', 'Teams']);
  expect((await labels()).at(-1)).toBe('Teammates');
  await page.goto('/team/cloud9/');
  expect((await labels()).slice(-2)).toEqual(['Roster history', 'Head-to-head']);
});

for (const width of [320, 375]) {
  test(`every main nav link is on screen at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 700 });
    await page.goto('/leaderboards/');
    const nav = page.getByRole('navigation', { name: 'Main' });
    for (const item of mainNav(undefined)) await expect(nav.getByRole('link', { name: item.label, exact: true })).toBeInViewport({ ratio: 1 });
  });
}

for (const path of ['/matches/', '/events/', '/players/', '/teams/', '/heroes/', '/leaderboards/']) {
  test(`${path} scrolls with the page, column headings under the site header`, async ({ page }) => {
    for (const width of [1280, 1024, 375]) {
      await page.setViewportSize({ width, height: 420 });
      await page.goto(path);
      await waitForIslands(page);
      const box = page.locator('main .scroll').first();
      expect(await box.evaluate((el) => el.scrollHeight - el.clientHeight), `${width} px: no inner scroll`).toBeLessThanOrEqual(1);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${width} px`).toBeLessThanOrEqual(0);
      // A tab stop only where there is something to scroll.
      await expect(box).toHaveJSProperty('tabIndex', width < 1280 ? 0 : -1);
      if (width < 1280) continue;
      await box.locator('tbody tr').last().evaluate((row) => window.scrollTo(0, row.getBoundingClientRect().top + window.scrollY - 120));
      const header = await page.locator('header.topbar').boundingBox();
      const head = await box.locator('thead th').first().boundingBox();
      expect(Math.abs((head?.y ?? 0) - ((header?.y ?? 0) + (header?.height ?? 0)))).toBeLessThanOrEqual(1);
    }
  });
}

test('a very long patch name wraps instead of pushing the matches list off the page', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto('/matches/');
  await waitForIslands(page);
  const box = page.locator('main .scroll').first();
  await box.locator('tbody tr').first().evaluate((row) => {
    (row.lastElementChild as HTMLElement).textContent = 'Major update 01-22-2026 (notes not in the feed), a much longer patch name than any so far';
  });
  const over = await box.evaluate((el) => (el.querySelector('table')?.getBoundingClientRect().right ?? 0) - el.getBoundingClientRect().right);
  expect(over).toBeLessThanOrEqual(0);
});

test('event top performers: one ranked card per stat, as on Home', async ({ page }) => {
  const event = fixture<PageEvent>('pages/event/ns-week-04.json');
  await page.goto('/event/ns-week-04/');
  const cards = page.locator('section[aria-labelledby="h-top"] li.performer');
  const metrics = [...new Set(event.top_performers.map((t) => t.metric_id))];
  await expect(cards).toHaveCount(metrics.length);
  for (const id of metrics) {
    const names = event.top_performers.filter((t) => t.metric_id === id).slice(0, 3).map((t) => t.player.name);
    await expect(page.locator(`li.performer[data-metric="${id}"] a.entity`)).toHaveText(names);
  }
});
