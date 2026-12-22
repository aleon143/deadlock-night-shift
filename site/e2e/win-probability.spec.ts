/**
 * F18: the match page's win-probability chart and key moments, and the biggest-swing record.
 * Values come from the committed fixture slice (frozen model v5, docs/winprob.md).
 */
import { expect, test } from '@playwright/test';
import type { PageLeaderboards, PageMatch } from '../src/lib/contracts.gen';
import { expectNoSeriousA11yViolations, fixture, fixtureIds } from './journey-utils';

const withMoments = fixtureIds('match')
  .map((id) => fixture<PageMatch>(`pages/match/${id}.json`))
  .filter((m) => m.key_moments.length > 0)
  .sort((a, b) => (b.key_moments[0]?.swing_pp ?? 0) - (a.key_moments[0]?.swing_pp ?? 0));

test.describe('F18 win probability', () => {
  test('the match page draws the chart and lists the key moments, largest first', async ({ page }) => {
    const m = withMoments[0];
    test.skip(m === undefined, 'no fixture match has a key moment');
    if (m === undefined) return;
    await page.goto(`/match/${m.header.match_id}/`);
    const section = page.getByTestId('win-probability');
    await section.scrollIntoViewIfNeeded();
    await expect(section.getByRole('heading', { name: 'Win probability' }).first()).toBeVisible();
    await expect(section.locator('[data-testid="win-probability-plot"] svg')).toHaveCount(1);

    const cards = page.getByTestId('key-moment');
    await expect(cards).toHaveCount(m.key_moments.length);
    for (const [i, moment] of m.key_moments.entries()) {
      const card = cards.nth(i);
      await expect(card).toContainText(`#${moment.rank}`);
      await expect(card).toContainText(`+${moment.swing_pp} pts`);
      await expect(card).toContainText(`Kills ${moment.kills[moment.side]}–${moment.kills[moment.side === 'amber' ? 'sapphire' : 'amber']}`);
      await expect(card.locator('.events li')).toHaveCount(1 + moment.objectives.length + moment.mid_boss.length);
      const players = card.getByTestId('moment-player');
      await expect(players).toHaveCount(moment.top_players.length);
      for (const [j, p] of moment.top_players.entries()) {
        await expect(players.nth(j).getByRole('link', { name: p.player.name, exact: true })).toHaveAttribute('href', new RegExp(`/player/${p.player.account_id}/$`));
        await expect(players.nth(j)).toContainText(p.hero.name);
        await expect(players.nth(j)).toContainText(`+${p.souls.toLocaleString('en-US')} souls`);
      }
    }

    // The table view lists every point with both sides' chances.
    await section.getByRole('button', { name: /show as table/i }).click();
    const points = m.win_probability.value?.points ?? [];
    await expect(section.getByRole('table').locator('tbody tr')).toHaveCount(points.length);
    await expectNoSeriousA11yViolations(page);
  });

  test('the records page ranks matches by their biggest swing', async ({ page }) => {
    const board = fixture<PageLeaderboards>('pages/leaderboards.json');
    const record = board.records.find((r) => r.record_id === 'biggest_swing');
    test.skip(record === undefined || record.entries.length === 0, 'no biggest-swing record in the fixture');
    if (record === undefined) return;
    const top = record.entries[0];
    if (top === undefined) return;
    await page.goto('/leaderboards/?stat=biggest_swing');
    await expect(page.getByRole('cell', { name: `${top.value} pts` }).first()).toBeVisible();
    await expect(page.getByRole('link', { name: String(top.match_id) }).first()).toBeVisible();
  });
});
