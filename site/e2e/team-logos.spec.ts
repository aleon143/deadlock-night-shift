/**
 * Team logos (owner decision 2026-12-19; docs/schema.md "Team logos"): a 64 px logo beside the
 * team page title, 24 px logos in tables, the letter badge for a team without one, the gallery
 * states and the credit.
 */
import { expect, test } from '@playwright/test';
import type { PageTeam, PageTeams } from '../src/lib/contracts.gen';
import { expectAllImagesLoaded, expectNoSeriousA11yViolations, fixture, fixtureIds, waitForIslands } from './journey-utils';

function teams(): PageTeam[] {
  return fixtureIds('team').map((id) => fixture<PageTeam>(`pages/team/${id}.json`));
}

test.describe('team logos', () => {
  test('a team page shows a 64 px decorative logo beside the title; one without a logo shows none', async ({ page }) => {
    const all = teams();
    const withLogo = all.find((t) => t.team.logo);
    const without = all.find((t) => !t.team.logo);
    if (!withLogo || !without) throw new Error('the fixture needs a team with and one without a logo');

    await page.goto(`/team/${withLogo.team.team_id}/`);
    const logo = page.locator('header.page-header .logo img');
    await expect(logo).toHaveCount(1);
    await expect(logo).toHaveAttribute('alt', '');
    await expect(logo).toHaveAttribute('width', '64');
    await expect(logo).toHaveAttribute('height', '64');
    expect(new URL((await logo.getAttribute('src')) ?? '', page.url()).pathname).toMatch(
      new RegExp(`/data/teams/${withLogo.team.team_id}/logo\\.webp$`),
    );
    await expectAllImagesLoaded(page);
    await expect(page.getByRole('heading', { level: 1, name: withLogo.team.name })).toBeVisible();
    await expectNoSeriousA11yViolations(page);

    await page.goto(`/team/${without.team.team_id}/`);
    await expect(page.locator('header.page-header .logo')).toHaveCount(0);
    await expect(page.getByRole('heading', { level: 1, name: without.team.name })).toBeVisible();
  });

  test('the teams list draws logos only for teams that have one', async ({ page }) => {
    const list = fixture<PageTeams>('pages/teams.json');
    const expected = list.rows.filter((r) => r.team.logo).length;
    expect(expected).toBeGreaterThan(0);
    await page.goto('/teams/');
    await waitForIslands(page);
    const table = page.getByRole('table', { name: 'Teams' });
    await expect(table.locator('tbody .logo img')).toHaveCount(expected);
  });

  test('footer and Data page credit the logos', async ({ page }) => {
    await page.goto('/data/');
    await expect(page.locator('footer')).toContainText("Team logos: each team's own mark, via dlns-stats (AUSKR, Yfp, Ntmr and Pulsar Esports via Liquipedia; Kastalia via its X account)");
    const sources = page.getByTestId('logo-sources').locator('li');
    expect(await sources.count()).toBeGreaterThan(0);
    await expect(page.getByTestId('logo-sources').getByRole('link').first()).toHaveAttribute('href', /^https:\/\//);
  });

  test('gallery shows the logo, text-badge and broken-logo states', async ({ page }) => {
    await page.goto('/dev/components/');
    await waitForIslands(page);
    const states = page.getByTestId('team-logo-states');
    await states.scrollIntoViewIfNeeded(); // the broken-logo chip hydrates when visible
    await expect(states.locator('.team-logo img')).toHaveCount(2);
    await expect(states.locator('.team-badge')).toHaveCount(2); // no logo, and the one that fails to load
    await expect(page.locator('#team-logo-table .logo img')).toHaveCount(2);
  });
});
