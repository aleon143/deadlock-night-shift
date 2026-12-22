/**
 * Event recap (owner 2026-12-22): an event page opens with each region's winner and MVP, then the
 * biggest comeback and best single games, every one linked. Fixture data is the real league slice.
 */
import { expect, test } from '@playwright/test';
import type { PageEvent } from '../src/lib/contracts.gen';
import { FULL_DATA, expectNoSeriousA11yViolations, fixture, fixtureIds, waitForIslands } from './journey-utils';

test.describe('event recap', () => {
  test('every event opens with its winners and MVPs as exported', async ({ page }) => {
    for (const id of fixtureIds('event').slice(0, 6)) {
      const { recap } = fixture<PageEvent>(`pages/event/${id}.json`);
      await page.goto(`/event/${id}/`);
      await expect(page.locator('main h2').first()).toHaveText('Recap');
      const cards = page.getByRole('list', { name: 'Winners and MVPs' }).locator('> li');
      await expect(cards).toHaveCount(recap.regions.length);
      for (const [i, r] of recap.regions.entries()) {
        if (r.final) await expect(cards.nth(i).locator('.winner')).toHaveText(r.final.winner.name);
        if (r.mvp) {
          await expect(cards.nth(i).locator('.mvp .name')).toHaveAttribute('href', new RegExp(`/player/${r.mvp.player.account_id}/$`));
          await expect(cards.nth(i).locator('.mvp-badge')).toHaveText(r.mvp.estimated ? /MVP\s*est\./ : /^MVP$/);
        }
      }
      const highlights = page.getByRole('list', { name: 'Highlights' }).locator('> li');
      await expect(highlights).toHaveCount(recap.best_games.length + (recap.biggest_comeback ? 1 : 0));
    }
  });

  test('week 68: the comeback opens its match and the score opens the final', async ({ page }) => {
    test.skip(FULL_DATA, 'asserts committed-fixture values');
    const { recap } = fixture<PageEvent>('pages/event/ns-week-68.json');
    await page.goto('/event/ns-week-68/');
    await waitForIslands(page);
    await expectNoSeriousA11yViolations(page);
    const na = page.getByRole('listitem').filter({ hasText: 'Yfp won 2–0 against Cloud9' });
    await expect(na).toHaveCount(1);
    await na.getByRole('link', { name: '2–0, open the final' }).click();
    await expect(page).toHaveURL(/\/series\/ns-week-68-yfp-cloud9\/$/);
    await page.goBack();
    await page.getByRole('link', { name: 'Open the match: Biggest comeback' }).click();
    await expect(page).toHaveURL(new RegExp(`/match/${recap.biggest_comeback?.match_id}/$`));
  });

  test('fits a phone without scrolling sideways', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto('/event/ns-week-04/');
    await waitForIslands(page);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
    await expectNoSeriousA11yViolations(page);
  });
});
