/**
 * Entity links read as links at rest (owner decision 2026-12-19, "subtle underline"): a player
 * name in a table, leaderboard or team page carries a visible underline colour and points to
 * /player/<id>/; comparison headers link to the players.
 */
import { expect, test } from '@playwright/test';
import { waitForIslands } from './entity-helpers';
import type { FactsPlayerMatch, PageLeaderboards } from '../src/lib/contracts.gen';
import { fixture, fixtureIds } from './journey-utils';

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

for (const path of ['/players/?min=1', '/leaderboards/?min=1', `/team/${teamId}/`]) {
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
  await page.goto('/leaderboards/?region=APAC&stat=kills');
  await waitForIslands(page);
  const widths = await page
    .getByRole('table', { name: 'Most kills record' })
    .locator('tbody tr')
    .first()
    .locator('.bar')
    .evaluate((el) => (el as HTMLElement).style.getPropertyValue('--w'));
  // The unfiltered maximum is the default Most kills board's leader; the APAC leader is the
  // best kills among the facts rows of the APAC games. Both follow the dataset under test.
  const board = fixture<PageLeaderboards>('pages/leaderboards.json').records.find((r) => r.record_id === 'kills');
  const globalMax = board?.entries[0]?.value ?? 0;
  const apac = fixture<FactsPlayerMatch>('facts/player_match.json').rows.filter(
    (r) => r.region === 'APAC' && (r.status === 'eligible' || r.status === 'eligible_no_sides') && r.kills !== null,
  );
  const apacMax = Math.max(...apac.map((r) => r.kills as number));
  expect(globalMax).toBeGreaterThanOrEqual(apacMax);
  expect(parseFloat(widths)).toBeCloseTo((apacMax / globalMax) * 100, 1);
});
