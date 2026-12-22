import { expect, test } from '@playwright/test';
import type { PageHeadToHead, PageMatch, PageSeries } from '../src/lib/contracts.gen';
import { expectNoSeriousViolations, waitForIslands } from './entity-helpers';
import { fixture } from './journey-utils';

// J7 (plan §17): event page → series preview → a game. Fixture: the week 4 EU finals, whose
// teams both played week 3 and the week 4 challenger, so form and head-to-head are non-empty.
const SERIES = 'ns-week-04-eu-finals';
const series = fixture<PageSeries>(`pages/series/${SERIES}.json`);
const title = `${series.series.team_a.name} vs ${series.series.team_b.name}`;

test.describe('J7 event → series preview → game', () => {
  test('series card → series page → a game', async ({ page }) => {
    await page.goto(`/event/${series.series.event.event_id}/`);
    const card = page.locator(`li[data-series="${SERIES}"]`);
    await card.getByRole('link', { name: `Series preview and result: ${title}` }).click();
    await expect(page).toHaveURL(new RegExp(`/series/${SERIES}/$`));
    await expect(page.getByRole('heading', { level: 1, name: title })).toBeVisible();
    await expect(page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: series.series.event.name })).toBeVisible();
    await waitForIslands(page);

    // The series' own games come first, the head-to-head last (owner 2026-12-22).
    await expect(page.locator('main h2')).toHaveText(['Games', 'Recent form', 'Rosters', 'Head-to-head']);

    // Head-to-head going in: the earlier meeting is listed.
    const earlier = page.getByRole('list', { name: `Earlier series between ${title}` });
    await expect(earlier.locator('li[data-series]')).toHaveCount(series.head_to_head.series.length);

    // Recent form and rosters, one table per team, before any chart.
    for (const side of [series.team_a, series.team_b]) {
      const form = page.getByRole('table', { name: `${side.team.name}: last ${side.recent_form.length} series` });
      await expect(form.locator('tbody tr')).toHaveCount(side.recent_form.length);
      const roster = page.getByRole('table', { name: `${side.team.name} roster` });
      await expect(roster.locator('tbody tr')).toHaveCount(side.roster.length);
    }
    const top = series.team_b.roster[0];
    if (!top) throw new Error('fixture roster is empty');
    await expect(page.getByRole('table', { name: `${series.team_b.team.name} roster` }).getByRole('link', { name: top.player.name })).toBeVisible();
    await expectNoSeriousViolations(page);

    // A game links to its match page.
    const game = series.series.games.find((g) => g.match_id !== null);
    if (!game) throw new Error('fixture series has no played game');
    await page.getByRole('list', { name: 'Games of this series' }).getByRole('link', { name: `Game ${game.game_number}` }).click();
    await expect(page).toHaveURL(new RegExp(`/match/${game.match_id}/$`));
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();

    // The match page links back to its series.
    await page.getByRole('link', { name: 'Series preview and result' }).click();
    await expect(page).toHaveURL(new RegExp(`/series/${SERIES}/$`));
  });

  test('game cards show the score line and open the match from anywhere on the card', async ({ page }) => {
    await page.goto(`/series/${SERIES}/`);
    const cards = page.getByRole('list', { name: 'Games of this series' }).locator('.game-card');
    await expect(cards).toHaveCount(series.series.games.length);
    for (const [i, game] of series.series.games.entries()) {
      const match = fixture<PageMatch>(`pages/match/${game.match_id}.json`);
      const card = cards.nth(i);
      const teams = card.locator('.team');
      await expect(teams).toHaveCount(2);
      for (const [t, team] of [series.series.team_a, series.series.team_b].entries()) {
        const side = match.sides.find((s) => s.team?.team_id === team.team_id);
        if (!side) throw new Error('side missing');
        await expect(teams.nth(t)).toContainText(team.name);
        await expect(teams.nth(t)).toContainText(`${side.totals.kills} kills`);
        await expect(teams.nth(t).locator('.heroes li')).toHaveCount(6);
        await expect(teams.nth(t)).toHaveAttribute('data-outcome', side.won ? 'won' : 'lost');
      }
      await expect(card.locator('.mvp')).toContainText(match.mvp.player.name);
    }
    // The link is the heading, stretched over the card: clicking a corner opens the match.
    const box = await cards.first().boundingBox();
    if (!box) throw new Error('no card box');
    await page.mouse.click(box.x + box.width - 12, box.y + box.height - 12);
    await expect(page).toHaveURL(new RegExp(`/match/${series.series.games[0]?.match_id}/$`));
  });

  test('team page → head-to-head page', async ({ page }) => {
    const team = series.series.team_a;
    const opponent = series.series.team_b;
    const pair = [team.team_id, opponent.team_id].sort().join('--');
    const h2h = fixture<PageHeadToHead>(`pages/h2h/${pair}.json`);
    await page.goto(`/team/${team.team_id}/`);
    await waitForIslands(page);
    await page.getByRole('link', { name: `Head-to-head vs ${opponent.name}` }).click();
    await expect(page).toHaveURL(new RegExp(`/h2h/${pair}/$`));
    await expect(page.getByRole('heading', { level: 1, name: `${h2h.team_a.name} vs ${h2h.team_b.name}` })).toBeVisible();
    await expect(page.getByTestId('h2h-games')).toHaveText(`${h2h.record.games.team_a}–${h2h.record.games.team_b}`);
    await waitForIslands(page);
    const compare = page.getByRole('table', { name: `Stat comparison, ${h2h.team_a.name} vs ${h2h.team_b.name}` });
    await expect(compare.locator('tbody tr')).toHaveCount(10);
    await expect(page.getByRole('list', { name: /^Series between/ }).locator('li[data-series]')).toHaveCount(h2h.series.length);
    await expectNoSeriousViolations(page);
  });

  test('keyboard reaches the series page and a game', async ({ page }) => {
    await page.goto(`/event/${series.series.event.event_id}/`);
    const link = page.locator(`li[data-series="${SERIES}"]`).getByRole('link', { name: /^Series preview and result/ });
    await link.focus();
    await expect(link).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page).toHaveURL(new RegExp(`/series/${SERIES}/$`));
    const game = page.getByRole('list', { name: 'Games of this series' }).getByRole('link').first();
    await game.focus();
    await expect(game).toBeFocused();
  });
});
