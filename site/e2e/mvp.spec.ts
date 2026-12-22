import { expect, test } from '@playwright/test';
import type { PageLeaderboards, PageMatch, PagePlayer, PageSeries } from '../src/lib/contracts.gen';
import { expectNoSeriousA11yViolations, fixture } from './journey-utils';

// Fixture: weeks 3 and 4 are from 2025 (estimated); week 68 has the game's own picks.
const ESTIMATED_SERIES = 'ns-week-04-eu-finals';
const GAME_SERIES = 'ns-week-68-buff-enjoyers-leviathan';
const series = (id: string) => fixture<PageSeries>(`pages/series/${id}.json`).series;
const firstMatch = (id: string) => {
  const matchId = series(id).games[0]?.match_id;
  if (matchId == null) throw new Error(`no match in ${id}`);
  return fixture<PageMatch>(`pages/match/${matchId}.json`);
};

for (const [id, source] of [[ESTIMATED_SERIES, 'estimated'], [GAME_SERIES, 'game']] as const) {
  test(`a match page names its MVP and marks an estimate (${source})`, async ({ page }) => {
    const match = firstMatch(id);
    expect(match.mvp.source).toBe(source);
    await page.goto(`/match/${match.header.match_id}/`);
    const header = page.getByTestId('match-mvp');
    await expect(header.getByRole('link', { name: match.mvp.player.name, exact: true })).toHaveAttribute('href', new RegExp(`/player/${match.mvp.player.account_id}/$`));
    await expect(header.getByText('est.')).toHaveCount(source === 'estimated' ? 1 : 0);
    const note = page.getByTestId('mvp-note');
    // Only an estimate needs explaining.
    await expect(note).toHaveCount(source === 'estimated' ? 1 : 0);
    if (source === 'estimated') {
      await expect(note).toContainText('our estimate');
      await expect(note.getByRole('link')).toHaveAttribute('href', /glossary\/#mvps$/);
    }
    // One badge over both scoreboards, in the MVP's own row.
    const badge = page.locator('tbody .mvp-badge');
    await expect(badge).toHaveCount(1);
    await expect(page.locator('tbody tr').filter({ has: page.locator('.mvp-badge') })).toContainText(match.mvp.player.name);
    await expect(badge).toHaveText(source === 'estimated' ? /MVP\s*est\./ : /^MVP$/);
  });

  test(`a series page names its MVP, how often, and the rule (${source})`, async ({ page }) => {
    const mvp = series(id).mvp;
    if (!mvp) throw new Error('no series MVP');
    await page.goto(`/series/${id}/`);
    const line = page.locator('.mvp-line');
    await expect(line).toContainText(`MVP of ${mvp.match_mvps} of ${mvp.games} games`);
    await expect(line.getByRole('link', { name: mvp.player.name, exact: true })).toBeVisible();
    await expect(line.getByText('est.')).toHaveCount(source === 'estimated' ? 1 : 0);
    await line.getByRole('link', { name: "How it's chosen" }).click();
    await expect(page).toHaveURL(/glossary\/#series_mvp$/);
    await expect(page.locator('#series_mvp')).toBeInViewport();
  });
}

test('an event lists the MVP on each series card', async ({ page }) => {
  await page.goto('/event/ns-week-68/');
  const mvp = series(GAME_SERIES).mvp;
  if (!mvp) throw new Error('no series MVP');
  await expect(page.getByTestId('series-mvp').filter({ hasText: mvp.player.name }).first()).toBeVisible();
});

test('a player page counts match and series MVPs', async ({ page }) => {
  const mvp = series(GAME_SERIES).mvp;
  if (!mvp) throw new Error('no series MVP');
  const player = fixture<PagePlayer>(`pages/player/${mvp.player.account_id}.json`);
  await page.goto(`/player/${mvp.player.account_id}/`);
  for (const [label, count] of [['Match MVPs', player.mvps.match], ['Series MVPs', player.mvps.series]] as const) {
    const tile = page.locator('.tile').filter({ has: page.getByText(label, { exact: true }) });
    await expect(tile.locator('data')).toHaveAttribute('value', String(count));
  }
});

test('Records ranks MVPs and says how many are estimates', async ({ page }) => {
  const board = fixture<PageLeaderboards>('pages/leaderboards.json').boards.find((b) => b.metric_id === 'mvps');
  const top = board?.total?.entries[0];
  if (!board || !top) throw new Error('no MVP board');
  expect(board.average).toBeNull();
  await page.goto('/leaderboards/?stat=mvps&mode=total');
  const row = page.locator('main table tbody tr').first();
  await expect(row).toContainText(top.player.name);
  await expect(row).toContainText(String(top.value));
  if (top.estimated) await expect(row).toContainText(`${top.estimated} est.`);
  await expectNoSeriousA11yViolations(page);
});

test('MVP pages fit a small phone', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  for (const path of [`/match/${firstMatch(ESTIMATED_SERIES).header.match_id}/`, `/series/${ESTIMATED_SERIES}/`, '/event/ns-week-04/', '/']) {
    await page.goto(path);
    expect(await page.evaluate(() => document.documentElement.scrollWidth), path).toBeLessThanOrEqual(320);
  }
  // The MVP board shows its last column, with the "est." count, without a swipe.
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto('/leaderboards/?stat=mvps&mode=total');
  const table = page.locator('main table').first();
  await expect(table.getByText(/\d+ est\./).first()).toBeInViewport({ ratio: 1 });
  expect(await table.evaluate((t) => t.scrollWidth - (t.parentElement?.clientWidth ?? 0))).toBeLessThanOrEqual(0);
});
