import { expect, test } from '@playwright/test';
import type { PageLeaderboards, PageTeam } from '../src/lib/contracts.gen';
import { comebackLabels } from '../src/lib/comebacks';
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
    await expect(first).toContainText(comebackLabels(top.value).winner);
    await expect(first).toContainText(comebackLabels(top.value).loser);
    // The number is the winner's chance and the sort value the loser's, so there is no bar (Codex r1 F4).
    await expect(table.locator('tbody .bar')).toHaveCount(0);
  });

  test('a filtered list says won and lost for a match nobody came back in (Codex r1 F2)', async ({ page }) => {
    const board = fixture<PageLeaderboards>('pages/leaderboards.json');
    const level = board.match_comebacks.find((c) => c.match_id === 39915107);
    test.skip(level === undefined, 'match 39915107 is not in the data');
    expect(level?.value).toBe(50);
    await page.goto('/leaderboards/?record=biggest_comeback&event=ns-week-03');
    const row = page.getByRole('table', { name: 'Biggest comeback record' }).locator('tbody tr').filter({ hasText: '39915107' });
    await expect(row).toContainText('won');
    await expect(row).toContainText('lost');
    await expect(row).not.toContainText('came back');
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
