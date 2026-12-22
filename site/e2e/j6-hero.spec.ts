import { expect, test } from '@playwright/test';
import type { PageHero, PageMatch } from '../src/lib/contracts.gen';
import { expectNoSeriousViolations } from './entity-helpers';
import { fixture, fixtureIds, openFilters, waitForIslands } from './journey-utils';

// J6 (plan §17): match → hero page → top player. The match and hero are read from the fixture:
// the first match with a hero that has a top player.
function pickJourney(): { matchId: string; heroId: number; heroName: string; topPlayer: PageHero['top_players'][number] } {
  for (const matchId of fixtureIds('match')) {
    const match = fixture<PageMatch>(`pages/match/${matchId}.json`);
    for (const side of match.sides) {
      for (const line of side.players) {
        const hero = fixture<PageHero>(`pages/hero/${line.hero.hero_id}.json`);
        const [top] = hero.top_players;
        if (top) return { matchId, heroId: hero.hero.hero_id, heroName: hero.hero.name, topPlayer: top };
      }
    }
  }
  throw new Error('no fixture match has a hero with a top player');
}

test.describe('J6 match → hero → top player', () => {
  test('match → hero page → top player', async ({ page }) => {
    const { matchId, heroId, heroName, topPlayer } = pickJourney();
    await page.goto(`/match/${matchId}/`);
    // Keyboard focus on a scoreboard hero portrait shows the focus ring and keeps the side
    // stripe (Codex phase 4 r1: the stripe's box-shadow hid the ring).
    const portrait = page.locator(`main a.portrait[href$="/hero/${heroId}/"]`).first();
    await page.keyboard.press('Tab');
    await portrait.focus();
    await expect(portrait).toBeFocused();
    expect(await portrait.evaluate((el) => el.matches(':focus-visible'))).toBe(true);
    const shadow = await portrait.evaluate((el) => getComputedStyle(el).boxShadow);
    expect(shadow, 'focus ring (2px spread)').toMatch(/0px 0px 0px 2px/);
    expect(shadow, 'side stripe kept').toMatch(/inset/);
    await page.keyboard.press('Enter');

    await expect(page).toHaveURL(new RegExp(`/hero/${heroId}/$`));
    await expect(page.getByRole('heading', { level: 1, name: heroName })).toBeVisible();
    for (const name of ['Pick, ban and win rate', 'Trend by patch', 'Trend by event', 'Top players', 'Recent matches']) {
      await expect(page.getByRole('heading', { level: 2, name })).toBeVisible();
    }
    await expect(page.getByText('Pick rate', { exact: true }).first()).toBeVisible();
    await expect(page.getByRole('table', { name: 'Pick and win rate by event', includeHidden: true })).toBeAttached();
    await expectNoSeriousViolations(page);

    const top = page.getByRole('table', { name: `Top ${heroName} players` }).getByRole('link', { name: topPlayer.player.name, exact: true });
    await top.click();
    await expect(page).toHaveURL(new RegExp(`/player/${topPlayer.player.account_id}/$`));
    await expect(page.getByRole('heading', { level: 1, name: topPlayer.player.name })).toBeVisible();
    // The player's hero pool links back to hero pages.
    await expect(page.locator(`main a[href$="/hero/${heroId}/"]`).first()).toBeVisible();
  });

  test('heroes list: side filter recomputes from facts and survives reload', async ({ page }) => {
    await page.goto('/heroes/');
    await waitForIslands(page);
    const table = page.getByRole('table', { name: 'Heroes' });
    await expect(table.locator('tbody tr').first()).toBeVisible();
    await expectNoSeriousViolations(page);

    await openFilters(page);
    await page.getByLabel('Side').selectOption('amber');
    await expect(page).toHaveURL(/[?&]side=amber/);
    await expect(table.locator('tbody tr').first()).toBeVisible();
    await page.reload();
    await expect(page.getByLabel('Side')).toHaveValue('amber');
    const link = page.getByRole('table', { name: 'Heroes' }).locator('a[href*="/hero/"]').first();
    const name = (await link.textContent())?.trim() ?? '';
    await link.click();
    await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
  });
});
