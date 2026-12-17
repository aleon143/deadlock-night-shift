/** J3 (plan §17): a filter with no results shows the empty state; a low-sample flag is visible. */
import { expect, test } from '@playwright/test';
import type { PageMatches } from '../src/lib/contracts.gen';
import { expectNoSeriousA11yViolations, fixture, waitForIslands } from './journey-utils';

const { rows } = fixture<PageMatches>('pages/matches.json');
type Row = (typeof rows)[number];
const teamsOf = (r: Row) => [r.amber, r.sapphire, r.series?.team_a, r.series?.team_b].flatMap((t) => (t ? [t.team_id] : []));

// An event, and a team of the archive that never played in it.
const eventId = rows[0]?.event.event_id ?? '';
const inEvent = new Set(rows.filter((r) => r.event.event_id === eventId).flatMap(teamsOf));
const outsider = rows.flatMap(teamsOf).find((t) => !inEvent.has(t));
const eventCount = rows.filter((r) => r.event.event_id === eventId).length;

test.describe('J3 empty state and low-sample flag', () => {
  test('a filter combination with no matches shows the empty state', async ({ page }) => {
    expect(outsider, 'fixture has a team outside the first event').toBeDefined();
    await page.goto(`/matches/?event=${eventId}&team=${outsider}`);
    await waitForIslands(page);
    await expect(page.getByText('No matches in this scope')).toBeVisible();
    await expect(page.getByTestId('sample-size')).toContainText(`0 of ${rows.length} matches`);
    await expectNoSeriousA11yViolations(page);

    // Reset recovers the full list.
    await page.getByRole('button', { name: 'Reset' }).click();
    await expect(page.getByText('No matches in this scope')).toBeHidden();
  });

  test('a small scope carries a low-sample flag in text', async ({ page }) => {
    test.skip(eventCount >= 10, 'the first fixture event is not a low sample');
    await page.goto(`/matches/?event=${eventId}`);
    await waitForIslands(page);
    const line = page.getByTestId('sample-size');
    await expect(line).toContainText(`${eventCount} of ${rows.length} matches`);
    await expect(line.getByText(`Low sample: ${eventCount} games`)).toBeVisible();
    await expectNoSeriousA11yViolations(page);
  });

  test('the unfiltered list has no low-sample flag when it has enough games', async ({ page }) => {
    test.skip(rows.length < 10, 'fixture too small');
    await page.goto('/matches/');
    await waitForIslands(page);
    await expect(page.getByTestId('sample-size').getByText(/Low sample/)).toHaveCount(0);
  });
});
