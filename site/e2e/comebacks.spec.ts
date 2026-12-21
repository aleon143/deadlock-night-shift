import { expect, test } from '@playwright/test';
import type { PageLeaderboards, PageTeam } from '../src/lib/contracts.gen';
import { expectNoSeriousA11yViolations, fixture } from './journey-utils';

test.describe('comebacks and throws', () => {
  test('the records page ranks the biggest comebacks and names who came back and who threw', async ({ page }) => {
    const board = fixture<PageLeaderboards>('pages/leaderboards.json');
    const record = board.records.find((r) => r.record_id === 'biggest_comeback');
    const top = record?.entries[0];
    test.skip(top?.teams == null, 'no biggest-comeback record in the fixture');
    if (!top?.teams) return;
    await page.goto('/leaderboards/?record=biggest_comeback');
    const table = page.getByRole('table', { name: 'Biggest comeback record' });
    await expect(table.getByRole('columnheader', { name: /Won from/ })).toBeVisible();
    const first = table.locator('tbody tr').first();
    // The value is the winner's lowest chance: 100 minus the loser's highest.
    await expect(first).toContainText(`${100 - top.value}%`);
    await expect(first.getByRole('link', { name: top.teams.came_back.name })).toHaveAttribute('href', new RegExp(`/team/${top.teams.came_back.team_id}/$`));
    await expect(first.getByRole('link', { name: top.teams.threw.name })).toHaveAttribute('href', new RegExp(`/team/${top.teams.threw.team_id}/$`));
    await expect(first).toContainText('came back');
    await expect(first).toContainText('threw');
  });

  test('a team page counts comebacks and throws and links the biggest ones', async ({ page }) => {
    const team = fixture<PageTeam>('pages/team/team-focus.json');
    const ct = team.comebacks_and_throws;
    test.skip(ct.games === 0, 'team has no game with a win probability');
    await page.goto('/team/team-focus/');
    const section = page.getByTestId('comebacks-and-throws');
    await expect(section.getByRole('heading', { name: 'Comebacks and throws' })).toBeVisible();
    await expect(section).toContainText(`Comebacks`);
    const comeback = ct.biggest_comeback;
    if (comeback && comeback.chance < 50) {
      const line = section.getByTestId('biggest-comeback');
      await expect(line).toContainText(`Won from ${comeback.chance}% vs`);
      await expect(line.getByRole('link', { name: comeback.opponent.name })).toBeVisible();
      await expect(line.getByRole('link', { name: `match ${comeback.match_id}` })).toBeVisible();
    }
    await expectNoSeriousA11yViolations(page);
  });
});
