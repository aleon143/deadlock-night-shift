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
    await page.setViewportSize({ width: 360, height: 780 });
    await page.goto('/matches/');
    await waitForIslands(page);
    const bar = page.getByRole('search', { name: 'Match filters' });
    await expect(bar.getByLabel('Event')).toBeVisible();
    await expect(bar.getByLabel('Team')).toBeVisible();
    await expect(bar.getByLabel('Patch')).toBeHidden();
    // Both team cells of every row end inside the table's visible width, not just the first team.
    const cut = await page.locator('main .scroll').first().evaluate((box) => {
      const edge = box.getBoundingClientRect().right;
      return [...box.querySelectorAll('tbody tr')].filter((tr) => [...tr.querySelectorAll('a[href*="/team/"]')].slice(0, 2).some((a) => a.getBoundingClientRect().right > edge)).length;
    });
    expect(cut, 'rows with a team cut off').toBe(0);
    await bar.getByRole('button', { name: 'More filters' }).click();
    await expect(bar.getByLabel('Patch')).toBeVisible();
    await expectNoSeriousA11yViolations(page);
  });
});

test('phone: an opened hero pool wraps instead of stretching the table', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  for (const id of fixtureIds('series')) {
    await page.goto(`/series/${id}/`);
    if ((await page.locator('details.pool-more').count()) > 0) break;
  }
  await waitForIslands(page);
  const more = page.locator('details.pool-more').first();
  await more.locator('summary').click();
  await expect(more.locator('li').first()).toBeAttached();
  // The fixture's pools hide one hero; real ones hide up to 29, so make the list that long.
  await more.locator('.items').evaluate((ul) => {
    const li = ul.firstElementChild;
    for (let i = 0; li && i < 20; i++) ul.append(li.cloneNode(true));
  });
  const width = await more.locator('.items').evaluate((el) => el.getBoundingClientRect().width);
  expect(width).toBeGreaterThan(0);
  expect(width).toBeLessThanOrEqual(281);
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
  for (const path of ['/players/', '/teams/', '/heroes/', '/events/']) {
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
