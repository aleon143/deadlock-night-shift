import { expect, test } from '@playwright/test';
import type { PageRatings } from '../src/lib/contracts.gen';
import { expectNoSeriousViolations } from './entity-helpers';
import { fixture, waitForIslands } from './journey-utils';

// F16 journey (phase 5 plan, task 2): teams → ratings → a team's rating history. The team is the
// fixture's top-rated team with more than one game, so its chart has a line.
const ratings = fixture<PageRatings>('pages/ratings.json');
const team = ratings.teams.find((t) => t.games > 1) ?? ratings.teams[0];

test.describe('Ratings (F16)', () => {
  test('teams → ratings → a team\'s rating history', async ({ page }) => {
    if (!team) throw new Error('the fixture has no rated team');
    await page.goto('/teams/');
    await page.getByRole('main').getByRole('link', { name: 'team Elo ratings' }).click();

    await expect(page).toHaveURL(/\/ratings\/$/);
    await expect(page.getByRole('heading', { level: 1, name: 'Ratings' })).toBeVisible();
    await expect(page.getByText('Illustrative, not predictive').first()).toBeVisible();
    await waitForIslands(page);
    const table = page.getByRole('table', { name: 'Team ratings' });
    await expect(table.locator('tbody tr')).toHaveCount(ratings.teams.length);
    // Highest rating first, with its rank.
    const first = table.locator('tbody tr').first();
    await expect(first).toContainText(ratings.teams[0]?.team.name ?? '');
    await expect(first.locator('th').first()).toHaveText('1');
    await expectNoSeriousViolations(page);

    await table.getByRole('link', { name: team.team.name, exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`/team/${team.team.team_id}/$`));
    await expect(page.getByRole('heading', { level: 2, name: 'Rating' })).toBeVisible();
    await expect(page.getByText(`rank ${team.rank} of ${ratings.teams.length}`)).toBeVisible();
    const chart = page.getByRole('figure', { name: `${team.team.name} rating history` });
    await expect(chart).toBeVisible();
    // The drawn chart, not the toggle icon: Plot's svg inside the host, one dot per rated game.
    const plot = chart.locator('.plot svg');
    // The chart is a client:visible island: below the fold on a phone it draws once scrolled to.
    await chart.scrollIntoViewIfNeeded();
    await expect(plot).toBeVisible();
    await expect(plot.locator('g[aria-label="dot"] circle')).toHaveCount(team.history.length);
    await expectNoSeriousViolations(page);

    // The accessible table alternative lists every rated game, oldest first.
    await chart.getByRole('button', { name: 'Show as table' }).click();
    const rows = chart.getByRole('region', { name: `${team.team.name} rating history, data table` }).locator('tbody tr');
    await expect(rows).toHaveCount(team.history.length);
    const firstStep = team.history[0];
    await expect(rows.first()).toContainText(firstStep?.opponent.name ?? '');
    await expect(rows.first()).toContainText(firstStep?.won ? 'Won' : 'Lost');
    await expectNoSeriousViolations(page);

    // Back to the ratings table through the section's link.
    await page.getByRole('link', { name: 'ratings table' }).click();
    await expect(page).toHaveURL(/\/ratings\/$/);
  });
});
