import { expect, test, type Locator, type Page } from '@playwright/test';
import type { PageHome } from '../src/lib/contracts.gen';
import { fixture, waitForIslands } from './journey-utils';

// Clearer winners: a Win/Awarded tag, a dimmed loser, a bright winner score and game-line
// winner text in normal colour, on the home cards, the series cards and the match Series strip.
const MUTED = 'rgb(147, 167, 180)'; // --text-muted #93a7b4
const WIN = 'rgb(90, 209, 154)'; // --win
const LOSS = 'rgb(255, 107, 107)'; // --loss
const TEXT_RE = /^rgb\(/;

const colour = (l: Locator) => l.evaluate((el) => getComputedStyle(el).color);

async function expectWinnerCard(card: Locator) {
  const won = card.locator('[data-outcome="won"]');
  const lost = card.locator('[data-outcome="lost"]');
  await expect(card.locator('.result-tag')).toHaveCount(1);
  await expect(card.locator('.result-tag')).toHaveText(/^(Win|Awarded)$/);
  // The tag sits beside the winning team, and the loser is muted.
  await expect(card.locator('.team-cell:has(.team[data-outcome="won"]) .result-tag')).toHaveCount(1);
  const winnerTeam = card.locator('.team[data-outcome="won"]');
  const loserTeam = card.locator('.team[data-outcome="lost"]');
  await expect(winnerTeam).toHaveCount(1);
  await expect(loserTeam).toHaveCount(1);
  expect(await colour(loserTeam)).toBe(MUTED);
  expect(await colour(winnerTeam)).not.toBe(MUTED);
  expect(await colour(card.locator('.score-num[data-outcome="lost"]'))).toBe(LOSS);
  expect(await colour(card.locator('.score-num[data-outcome="won"]'))).toBe(WIN);
  await expect(won.first()).toBeVisible();
  await expect(lost.first()).toBeVisible();
  await expect(card).toHaveAttribute('data-winner-side', /^[ab]$/);
  // The result text is visually hidden but stays in the accessibility tree.
  await expect(card.getByText(/ won/).first()).toBeAttached();
  await expect(card.locator('.result').first()).toHaveClass(/visually-hidden/);
}

const noOverflow = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);

test.describe('winners', () => {
  test('home latest results cards mark the winner, and only a counted one', async ({ page }) => {
    const latest = fixture<PageHome>('pages/home.json').latest_series;
    expect(latest.length).toBeGreaterThan(0);
    await page.goto('/');
    const section = page.locator('section[aria-labelledby="latest-title"]');
    for (const s of latest) {
      const card = section.locator(`li.series[data-series="${s.series_id}"]`);
      if (s.winner && s.result_source !== 'none') {
        await expectWinnerCard(card);
      } else {
        await expect(card.locator('.result-tag')).toHaveCount(0);
        await expect(card.locator('[data-outcome="won"], [data-outcome="lost"]')).toHaveCount(0);
        await expect(card).not.toHaveAttribute('data-winner-side', /.+/);
        await expect(card.getByText(/ won$/)).toHaveCount(0);
      }
    }
  });

  test('event page series cards mark the winner', async ({ page }) => {
    await page.goto('/event/ns-week-04/');
    const card = page.locator('li.series[data-series="ns-week-04-eu-finals"]');
    await expectWinnerCard(card);
    // Game lines: winner text is not muted, the duration is.
    const line = card.locator('.game').first();
    expect(await colour(line.locator('.game-winner'))).not.toBe(MUTED);
    expect(await colour(line.locator('.game-rest'))).toBe(MUTED);
  });

  test('match strip winner text is not muted, including the current game', async ({ page }) => {
    await page.goto('/match/40948993/');
    const games = page.locator('nav.strip li .game');
    expect(await games.count()).toBe(3);
    for (let i = 0; i < 3; i++) {
      const res = games.nth(i).locator('.res');
      await expect(res).toHaveText(/ won$/);
      expect(await colour(res)).toMatch(TEXT_RE);
      expect(await colour(res)).not.toBe(MUTED);
      await expect(res.locator('.result-tag')).toHaveText('Win');
      await expect(games.nth(i)).toHaveClass(/has-winner/);
    }
    await expect(games.nth(1)).toHaveAttribute('aria-current', 'page');
  });

  test('gallery strip: only games with a winner get the tag and the edge', async ({ page }) => {
    await page.goto('/dev/components/');
    const games = page.locator('#strip-sample nav.strip li .game');
    expect(await games.count()).toBe(4);
    for (const i of [0, 1]) {
      await expect(games.nth(i)).toHaveClass(/has-winner/);
      await expect(games.nth(i).locator('.result-tag')).toHaveAttribute('aria-hidden', 'true');
    }
    await expect(games.nth(1)).toHaveAttribute('aria-current', 'page');
    for (const [i, status] of [[2, 'Forfeit'], [3, 'Pending API']] as const) {
      await expect(games.nth(i)).not.toHaveClass(/has-winner/);
      await expect(games.nth(i).locator('.result-tag')).toHaveCount(0);
      await expect(games.nth(i).locator('.res')).toHaveText(status);
      expect(await colour(games.nth(i).locator('.res'))).toBe(MUTED);
    }
  });

  test('match strip keeps the focus ring on a linked game', async ({ page }) => {
    await page.goto('/match/40948993/');
    const link = page.locator('nav.strip a.game').first();
    await link.focus();
    const shadow = await link.evaluate((el) => getComputedStyle(el).boxShadow);
    expect(shadow).not.toContain('inset');
  });

  test('no horizontal overflow at 375 px', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 800 });
    for (const path of ['/', '/event/ns-week-04/', '/match/40948993/']) {
      await page.goto(path);
      expect(await noOverflow(page), path).toBe(true);
    }
  });

  test('gallery: awarded tag on the awarded example, none on the no-result one', async ({ page }) => {
    await page.goto('/dev/components/');
    await waitForIslands(page);
    const awarded = page.locator('li.series[data-series="sample-awarded"]');
    await expect(awarded.locator('.result-tag')).toHaveText('Awarded');
    await expect(awarded.locator('.team[data-outcome="lost"]')).toHaveCount(1);
    const none = page.locator('li.series[data-series="sample-no-result"]');
    await expect(none.locator('.result-tag')).toHaveCount(0);
    await expect(none.locator('[data-outcome="lost"]')).toHaveCount(0);
    await expect(none).not.toHaveAttribute('data-winner-side', /.*/);
  });
});
