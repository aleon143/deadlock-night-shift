/** J2 (plan §17): matches filtered by team and event via the URL; reload keeps the filters. */
import { expect, test } from '@playwright/test';
import type { FactsPlayerMatch, PageMatches } from '../src/lib/contracts.gen';
import { expectNoSeriousA11yViolations, fixture, waitForIslands } from './journey-utils';

type Row = PageMatches['rows'][number];
const { rows } = fixture<PageMatches>('pages/matches.json');
const plays = (row: Row, teamId: string) =>
  [row.amber, row.sapphire, row.series?.team_a, row.series?.team_b].some((t) => t?.team_id === teamId);

// The event with the most matches, and the team on the amber side of its first one.
const counts = new Map<string, number>();
for (const r of rows) counts.set(r.event.event_id, (counts.get(r.event.event_id) ?? 0) + 1);
const eventId = [...counts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] ?? '';
const team = rows.find((r) => r.event.event_id === eventId && r.amber)?.amber;
const expected = rows.filter((r) => r.event.event_id === eventId && team && plays(r, team.team_id));

test.describe('J2 matches filtered via the URL', () => {
  test('event and team from the URL filter the table and survive a reload', async ({ page }) => {
    expect(team, 'fixture has a team in the busiest event').toBeDefined();
    if (!team) return;
    await page.goto(`/matches/?event=${eventId}&team=${team.team_id}`);
    await waitForIslands(page);

    const bar = page.getByRole('search', { name: 'Match filters' });
    const table = page.getByRole('table', { name: 'Matches' });
    const check = async () => {
      await expect(bar.getByLabel('Event')).toHaveValue(eventId);
      await expect(bar.getByLabel('Team')).toHaveValue(team.team_id);
      await expect(page.getByTestId('sample-size')).toContainText(`${expected.length} of ${rows.length} matches`);
      await expect(table.locator('tbody tr')).toHaveCount(Math.min(expected.length, 25));
      for (const r of expected) await expect(table.locator(`a[href$="/match/${r.match_id}/"]`)).toBeVisible();
    };
    await check();
    await expectNoSeriousA11yViolations(page);

    await page.reload();
    await waitForIslands(page);
    await check();
  });

  test('changing a filter in the bar writes it to the URL', async ({ page }) => {
    await page.goto('/matches/');
    await waitForIslands(page);
    await expect(page.getByTestId('sample-size')).toContainText(`${rows.length} of ${rows.length} matches`);

    await page.getByRole('search', { name: 'Match filters' }).getByLabel('Event').selectOption(eventId);
    await expect(page).toHaveURL(new RegExp(`[?&]event=${eventId}`));
    const inEvent = rows.filter((r) => r.event.event_id === eventId).length;
    await expect(page.getByTestId('sample-size')).toContainText(`${inEvent} of ${rows.length} matches`);

    await page.getByRole('button', { name: 'Reset' }).click();
    await expect(page).toHaveURL(/\/matches\/$/);
    await expect(page.getByTestId('sample-size')).toContainText(`${rows.length} of ${rows.length} matches`);
  });

  test('the player filter loads the player facts and keeps their matches', async ({ page }) => {
    const facts = fixture<FactsPlayerMatch>('facts/player_match.json');
    const accountId = facts.rows[0]?.account_id;
    const played = new Set(facts.rows.filter((r) => r.account_id === accountId).map((r) => r.match_id));
    await page.goto(`/matches/?player=${accountId}`);
    await waitForIslands(page);
    await expect(page.getByTestId('sample-size')).toContainText(`${played.size} of ${rows.length} matches`);
    // The first page (25 rows) lists only their matches; a full export can have more pages.
    const shown = page.getByRole('table').first().locator('tbody tr');
    await expect(shown).toHaveCount(Math.min(played.size, 25));
    // Each row has exactly one visible link to its match; the ids are distinct and are the
    // player's newest matches, in the table's default order (Codex phase 6 r1, r2).
    const count = await shown.count();
    const ids: number[] = [];
    for (let i = 0; i < count; i++) {
      const link = shown.nth(i).locator('a[href*="/match/"]');
      await expect(link, `row ${i + 1} has one match link`).toHaveCount(1);
      await expect(link).toBeVisible();
      ids.push(Number(/\/match\/(\d+)\//.exec((await link.getAttribute('href')) ?? '')?.[1]));
    }
    expect(new Set(ids).size, 'no match listed twice').toBe(ids.length);
    const expected = rows
      .filter((r) => played.has(r.match_id))
      .sort((a, b) => b.start_time.localeCompare(a.start_time))
      .slice(0, 25)
      .map((r) => r.match_id);
    expect(new Set(ids)).toEqual(new Set(expected));
  });

  test('sorting by a column header is announced with aria-sort', async ({ page }) => {
    await page.goto('/matches/');
    await waitForIslands(page);
    const header = page.getByRole('columnheader', { name: /Duration/ });
    await header.getByRole('button').click();
    await expect(header).toHaveAttribute('aria-sort', /ascending|descending/);
  });
});
