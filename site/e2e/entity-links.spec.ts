/**
 * Entity links read as links at rest (owner decision 2026-12-19, "subtle underline"): a player
 * name in a table, leaderboard or team page carries a visible underline colour and points to
 * /player/<id>/; comparison headers link to the players.
 */
import { expect, test } from '@playwright/test';
import { waitForIslands } from './entity-helpers';
import { fixtureIds } from './journey-utils';

const PLAYER_HREF = /\/player\/\d+\/$/;

async function expectVisibleUnderline(link: import('@playwright/test').Locator) {
  await expect(link.first()).toBeVisible();
  const style = await link.first().evaluate((el) => {
    const s = getComputedStyle(el);
    return { color: s.textDecorationColor, line: s.textDecorationLine };
  });
  expect(style.line).toContain('underline');
  expect(style.color, 'underline colour at rest').not.toBe('rgba(0, 0, 0, 0)');
  expect(style.color).not.toBe('transparent');
}

const teamId = fixtureIds('team')[0];

for (const path of ['/players/?min=1', '/leaderboards/', `/team/${teamId}/`]) {
  test(`${path}: a player name links to its page with a visible underline`, async ({ page }) => {
    await page.goto(path);
    await waitForIslands(page);
    const link = page.locator('main a[href*="/player/"]:not(.portrait)');
    await expect(link.first()).toHaveAttribute('href', PLAYER_HREF);
    await expectVisibleUnderline(link);
  });
}

test('compare: column headers and hero-pool captions link to the players', async ({ page }) => {
  const [a, b] = fixtureIds('player');
  await page.goto(`/compare/?a=${a}&b=${b}`);
  await waitForIslands(page);
  const heads = page.locator('thead a.entity');
  await expect(heads).toHaveCount(2);
  await expect(heads.nth(0)).toHaveAttribute('href', new RegExp(`/player/${a}/$`));
  await expect(heads.nth(1)).toHaveAttribute('href', new RegExp(`/player/${b}/$`));
  await expect(page.locator('h3.dt-caption a.entity[href*="/player/"]').first()).toBeVisible();
});

test('phone: a first-column name carries its full text as a title', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto('/players/?min=1');
  await waitForIslands(page);
  const link = page.locator('tbody th a.entity').first();
  await expect(link).toHaveAttribute('title', (await link.textContent()) ?? '');
});

test('phone: a plain first-column label (a patch) wraps instead of being cut (VR-10)', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto('/team/auskr/');
  await waitForIslands(page);
  const label = page.getByRole('table', { name: /By patch/ }).locator('tbody th.sticky-col .first > span').first();
  await expect(label).toBeVisible();
  const clipped = await label.evaluate((el) => ({ over: el.scrollWidth > el.clientWidth + 1, ellipsis: getComputedStyle(el).textOverflow }));
  expect(clipped.over, 'label is clipped').toBe(false);
  await expect(label).toContainText(/\d{2}-\d{2}-\d{4}/);
});

test('leaderboards: record bars keep the unfiltered scale under a region filter (VR-9)', async ({ page }) => {
  await page.goto('/leaderboards/?region=APAC&record=kills');
  await waitForIslands(page);
  const widths = await page
    .getByRole('table', { name: 'Most kills record' })
    .locator('tbody tr')
    .first()
    .locator('.bar')
    .evaluate((el) => (el as HTMLElement).style.getPropertyValue('--w'));
  // Fixture: the unfiltered maximum is 16 kills, APAC's best game is 11.
  expect(parseFloat(widths)).toBeCloseTo(68.75, 1);
});
