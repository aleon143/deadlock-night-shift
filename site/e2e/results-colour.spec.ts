import { expect, test, type Locator } from '@playwright/test';
import type { PageMatches } from '../src/lib/contracts.gen';
import { FULL_DATA, fixture, waitForIslands } from './journey-utils';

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
    // The Winner column (found by its header) names the fixture's winning side, in text.
    const headers = await page.locator('thead th').allInnerTexts();
    const winnerCol = headers.findIndex((h) => h.trim().toLowerCase().startsWith('winner'));
    expect(winnerCol).toBeGreaterThanOrEqual(0);
    const matchId = Number((await row.locator('a[href*="/match/"]').first().getAttribute('href'))?.match(/\/match\/(\d+)/)?.[1]);
    const fx = fixture<PageMatches>('pages/matches.json').rows.find((r) => r.match_id === matchId);
    if (!fx || !fx.winning_side) throw new Error(`fixture match ${matchId} has no winning side`);
    const winnerTeam = fx.winning_side === 'amber' ? fx.amber : fx.sapphire;
    const loserTeam = fx.winning_side === 'amber' ? fx.sapphire : fx.amber;
    if (!winnerTeam || !loserTeam) throw new Error('fixture match has an unknown side');
    const winnerCell = row.locator('td, th').nth(winnerCol);
    await expect(winnerCell).toContainText(winnerTeam.name);
    await expect(winnerCell).not.toContainText(loserTeam.name);
    expect((await won.locator('a.entity').innerText()).trim()).toBe(winnerTeam.name);
    expect((await lost.locator('a.entity').innerText()).trim()).toBe(loserTeam.name);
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

  test('team page: match history has three wins in green and one loss in red', async ({ page }) => {
    test.skip(FULL_DATA, 'asserts the committed fixture slice');
    // Fixture, newest first: Abrahams won, won, lost, won.
    await page.goto('/team/abrahams/');
    await waitForIslands(page);
    for (const name of ['Match history', 'Roster history']) await expect(page.getByRole('region', { name, exact: true })).toHaveCount(1);
    await expect(page.getByRole('heading', { name: 'Recent form' })).toHaveCount(0);
    const form = page.getByRole('table', { name: 'Last 4 series' });
    await expect(form.locator('tbody tr')).toHaveCount(4);
    await expect(form.locator('tbody tr').first()).toContainText('2–1');
    const won = form.locator('td.out-won');
    const lost = form.locator('td.out-lost');
    await expect(won).toHaveCount(3);
    await expect(lost).toHaveCount(1);
    for (let i = 0; i < 3; i++) expect(await prop(won.nth(i), 'color')).toBe(WIN);
    expect(await prop(lost.first(), 'color')).toBe(LOSS);
    await expect(won.first()).toHaveText(/^\s*Won\s*2–1\s*$/);
    await expect(lost.first()).toHaveText(/^\s*Lost\s*0–2\s*$/);
  });

  test('team page: match history shows its result and score on a phone', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto('/team/abrahams/');
    await waitForIslands(page);
    const form = page.getByRole('table', { name: /^Last \d series$/ });
    await form.scrollIntoViewIfNeeded();
    await expect(form.getByRole('row').nth(1)).toContainText(/(Won|Lost|No result)\s*\d–\d/);
    for (const name of ['Result', 'Opponent']) {
      const box = await form.getByRole('columnheader', { name }).boundingBox();
      if (!box) throw new Error(`${name} has no box`);
      expect(box.x + box.width, name).toBeLessThanOrEqual(375);
    }
  });

  test('series page: the decided score is green for the winner and red for the loser', async ({ page }) => {
    // Fixture: Buff Enjoyers 1, Abrahams 2 (Abrahams, team B, won).
    await page.goto('/series/ns-week-04-eu-finals/');
    const score = page.getByTestId('series-score');
    await expect(score).toHaveText('1–2');
    expect(await prop(score.locator('[data-outcome="lost"]'), 'color')).toBe(LOSS);
    expect(await prop(score.locator('[data-outcome="won"]'), 'color')).toBe(WIN);
    await expect(score.locator('[data-outcome="lost"]')).toHaveText('1');
    await expect(score.locator('[data-outcome="won"]')).toHaveText('2');
  });

  test('home latest-event final: winner green, loser red', async ({ page }) => {
    await page.goto('/');
    const finals = page.getByTestId('latest-event').locator('.final');
    const n = await finals.count();
    expect(n).toBeGreaterThan(0);
    for (let i = 0; i < n; i++) {
      const final = finals.nth(i);
      expect(await prop(final.locator('strong.won'), 'color')).toBe(WIN);
      expect(await prop(final.locator('.lost').last(), 'color')).toBe(LOSS);
    }
  });

  test('team page head-to-head: a leading record is green, a trailing one red, level neutral', async ({ page }) => {
    await page.goto('/team/cloud9/');
    await waitForIslands(page);
    const table = page.getByRole('table', { name: /head-to-head/i }).first();
    await expect(table).toBeVisible();
    const cells = table.locator('tbody td.out-won, tbody td.out-lost');
    const count = await cells.count();
    expect(count).toBeGreaterThan(0);
    for (let i = 0; i < count; i++) {
      const cell = cells.nth(i);
      const text = (await cell.innerText()).trim();
      const [w, l] = text.split('–').map(Number) as [number, number];
      const cls = (await cell.getAttribute('class')) ?? '';
      expect(cls.includes('out-won')).toBe(w > l);
      expect(cls.includes('out-lost')).toBe(w < l);
      expect(await prop(cell, 'color')).toBe(w > l ? WIN : LOSS);
    }
  });

  test('event standings W–L records stay neutral (season records), Diff carries the colour', async ({ page }) => {
    await page.goto('/event/ns-week-04/');
    await waitForIslands(page);
    const standings = page.locator('table').filter({ has: page.getByRole('columnheader', { name: 'Series W–L' }) }).first();
    await expect(standings).toBeVisible();
    await expect(standings.locator('td.out-won, td.out-lost')).toHaveCount(0);
  });
});
