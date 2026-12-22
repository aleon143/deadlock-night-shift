/**
 * Final quality pass (2026-12-21): narrow phones, folded filters, share previews and heading order.
 */
import { expect, test } from '@playwright/test';
import type { PageMatches } from '../src/lib/contracts.gen';
import { expectNoSeriousA11yViolations, fixture, fixtureIds, waitForIslands } from './journey-utils';

test.describe('narrow phones', () => {
  test('match, series, event, team and head-to-head pages do not scroll sideways at 320 px', async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 640 });
    for (const kind of ['match', 'series', 'event', 'team', 'h2h']) {
      for (const id of fixtureIds(kind).slice(0, 8)) {
        await page.goto(`/${kind}/${id}/`);
        const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        expect(over, `/${kind}/${id}/`).toBeLessThanOrEqual(0);
      }
    }
  });

  test('matches: both teams are on screen beside the date, and most filters are folded', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto('/matches/');
    await waitForIslands(page);
    const bar = page.getByRole('search', { name: 'Match filters' });
    await expect(bar.getByLabel('Event')).toBeVisible();
    await expect(bar.getByLabel('Team')).toBeVisible();
    await expect(bar.getByLabel('Patch')).toBeHidden();
    const newest = [...fixture<PageMatches>('pages/matches.json').rows].sort((a, b) => b.start_time.localeCompare(a.start_time))[0];
    const row = page.locator('main tbody tr').first();
    await expect(row.getByRole('link', { name: newest?.amber?.name ?? '' }).first()).toBeInViewport();
    await bar.getByRole('button', { name: 'More filters' }).click();
    await expect(bar.getByLabel('Patch')).toBeVisible();
    await expectNoSeriousA11yViolations(page);
  });
});

test('every shared link has a preview: title, description and an absolute image that exists', async ({ page, request }) => {
  for (const path of ['/', `/match/${fixtureIds('match')[0]}/`]) {
    await page.goto(path);
    const meta = (name: string) => page.locator(`meta[property="og:${name}"]`).getAttribute('content');
    expect(await meta('title')).toBeTruthy();
    expect(await meta('description')).toBeTruthy();
    const image = new URL((await meta('image')) ?? '');
    expect(image.protocol).toBe('https:');
    expect((await request.get(image.pathname)).status()).toBe(200);
    expect(new URL((await meta('url')) ?? '').pathname).toBe(path);
  }
});

test('list pages go from the page title to a second-level heading', async ({ page }) => {
  for (const path of ['/players/', '/teams/', '/heroes/']) {
    await page.goto(path);
    const levels = await page.locator('main :is(h1, h2, h3)').evaluateAll((els) => els.map((e) => e.tagName));
    expect(levels.slice(0, 2), path).toEqual(['H1', 'H2']);
  }
});

test('coverage says how recent the data is', async ({ page }) => {
  await page.goto('/coverage/');
  const newest = fixture<PageMatches>('pages/matches.json').rows.map((r) => r.start_time).sort().at(-1);
  await expect(page.getByText('Newest counted game:').locator('time')).toHaveAttribute('datetime', newest ?? '');
});

test('compare: the prompt to choose players does not wait for the match facts', async ({ page }) => {
  let asked = 0;
  await page.route('**/facts/player_match.json', () => { asked += 1; }); // never answers
  await page.goto('/compare/');
  await expect(page.getByText('Choose two players')).toBeVisible();
  expect(asked).toBe(0);
  // Reaching for a picker starts the download, so the pick itself waits less.
  await page.getByRole('combobox', { name: 'Player A' }).focus();
  await expect.poll(() => asked).toBe(1);
  // A shared comparison waits for its data instead of asking for players.
  await page.goto('/compare/?a=1&b=2');
  await expect(page.getByText('Loading player facts')).toBeAttached();
  await expect(page.getByText('Choose two players')).toHaveCount(0);
});
