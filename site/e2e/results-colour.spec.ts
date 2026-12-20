import { expect, test, type Locator } from '@playwright/test';
import { waitForIslands } from './journey-utils';

// Clarity: green winner, red loser, everywhere a result is shown (computed colours).
const WIN = 'rgb(90, 209, 154)'; // --win
const LOSS = 'rgb(255, 123, 123)'; // --loss

const prop = (l: Locator, p: string) => l.evaluate((el, name) => getComputedStyle(el).getPropertyValue(name), p);
const rgb = (s: string) => s.match(/rgba?\([^)]*\)/g) ?? [];

test.describe('result colours', () => {
  test('home cards: green on the winner side, red on the loser side, both orientations', async ({ page }) => {
    await page.goto('/');
    for (const side of ['a', 'b']) {
      const card = page.locator(`section[aria-labelledby="latest-title"] li.result-card[data-winner-side='${side}']`).first();
      await expect(card, `a home card won by side ${side}`).toBeVisible();
      const shadow = await card.evaluate((el) => getComputedStyle(el).boxShadow);
      const left = shadow.match(/(rgba?\([^)]*\)) 4px 0px 0px 0px inset/)?.[1];
      const right = shadow.match(/(rgba?\([^)]*\)) -4px 0px 0px 0px inset/)?.[1];
      expect(left).toBe(side === 'a' ? WIN : LOSS);
      expect(right).toBe(side === 'a' ? LOSS : WIN);
      const bg = await card.evaluate((el) => getComputedStyle(el).backgroundImage);
      const [first, second] = rgb(bg);
      expect(first).toBe(side === 'a' ? 'rgba(90, 209, 154, 0.16)' : 'rgba(255, 107, 107, 0.12)');
      expect(second).toBe(side === 'a' ? 'rgba(255, 107, 107, 0.12)' : 'rgba(90, 209, 154, 0.16)');
      expect(await prop(card.locator('.score-num[data-outcome="won"]'), 'color')).toBe(WIN);
      expect(await prop(card.locator('.score-num[data-outcome="lost"]'), 'color')).toBe(LOSS);
      expect(await prop(card.locator('.result-tag'), 'color')).toBe(WIN);
      // Colour is never the only signal: tag and "won" text stay.
      await expect(card.locator('.result-tag')).toHaveText(/^(Win|Awarded)$/);
    }
  });

  test('a card with no counted result has no green or red', async ({ page }) => {
    await page.goto('/dev/components/');
    await page.evaluate(() => document.querySelectorAll('details').forEach((d) => d.setAttribute('open', '')));
    const none = page.locator('.result-card:not([data-winner-side])').first();
    await expect(none).toBeAttached();
    const css = await none.evaluate((el) => {
      const s = getComputedStyle(el);
      return `${s.boxShadow} ${s.backgroundImage}`;
    });
    expect(css).not.toContain('90, 209, 154');
    expect(css).not.toContain('255, 107, 107');
    await expect(none.locator('[data-outcome="won"], [data-outcome="lost"], .result-tag')).toHaveCount(0);
  });

  test('matches table: the winner cell is green, the loser cell red, driven by data', async ({ page }) => {
    await page.goto('/matches/');
    await waitForIslands(page);
    const row = page.locator('tbody tr').first();
    await expect(row).toBeVisible();
    const won = row.locator('.out-team.out-won');
    const lost = row.locator('.out-team.out-lost');
    await expect(won).toHaveCount(1);
    await expect(lost).toHaveCount(1);
    expect(await won.evaluate((el) => getComputedStyle(el).boxShadow)).toContain(`${WIN} 3px 0px 0px 0px inset`);
    expect(await lost.evaluate((el) => getComputedStyle(el).boxShadow)).toContain(`${LOSS} 3px 0px 0px 0px inset`);
    expect(await won.evaluate((el) => getComputedStyle(el).backgroundImage)).toContain('rgba(90, 209, 154, 0.16)');
    expect(await lost.evaluate((el) => getComputedStyle(el).backgroundImage)).toContain('rgba(255, 107, 107, 0.12)');
    // The Winner column still names the winning team in text.
    const winnerName = (await won.locator('a.entity').innerText()).trim();
    await expect(row.getByText(winnerName).first()).toBeVisible();
  });

  test('match page: winning board green, losing board red, side tags stay', async ({ page }) => {
    await page.goto('/match/40948993/');
    const won = page.locator('section.board[data-outcome="won"]');
    const lost = page.locator('section.board[data-outcome="lost"]');
    await expect(won).toHaveCount(1);
    await expect(lost).toHaveCount(1);
    expect(await prop(won, 'border-top-color')).toBe(WIN);
    expect(await prop(won, 'border-top-width')).toBe('4px');
    expect(await prop(lost, 'border-top-color')).toBe(LOSS);
    expect(await prop(lost, 'border-top-width')).toBe('4px');
    expect(await won.locator('header.head').evaluate((el) => getComputedStyle(el).backgroundImage)).toContain('rgba(90, 209, 154, 0.16)');
    expect(await lost.locator('header.head').evaluate((el) => getComputedStyle(el).backgroundImage)).toContain('rgba(255, 107, 107, 0.12)');
    // Side tags (Amber / Sapphire) stay on both boards.
    await expect(won.getByText(/Amber|Sapphire/).first()).toBeVisible();
    await expect(lost.getByText(/Amber|Sapphire/).first()).toBeVisible();
    // The series strip names the winner in green.
    expect(await prop(page.locator('nav.strip .wname').first(), 'color')).toBe(WIN);
  });

  test('series page recent form: Won is green, Lost is red', async ({ page }) => {
    await page.goto('/series/ns-week-04-eu-finals/');
    await waitForIslands(page);
    const won = page.locator('td.out-won');
    const lost = page.locator('td.out-lost');
    if ((await won.count()) > 0) expect(await prop(won.first(), 'color')).toBe(WIN);
    if ((await lost.count()) > 0) expect(await prop(lost.first(), 'color')).toBe(LOSS);
  });
});
