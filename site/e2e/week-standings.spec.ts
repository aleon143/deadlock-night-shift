/** Home standings: one block per event of the newest ISO week (`current_events`), newest first. */
import { expect, test } from '@playwright/test';
import type { PageHome } from '../src/lib/contracts.gen';
import { expectNoSeriousA11yViolations, fixture } from './journey-utils';

test('home shows a standings block per event of the newest week, each linking its event', async ({ page }) => {
  const home = fixture<PageHome>('pages/home.json');
  expect(home.current_events.length).toBeGreaterThan(0);
  expect(home.current_events[0]).toEqual(home.current_event);
  await page.goto('/');
  const section = page.locator('section[aria-labelledby="standings-title"]');
  await expect(section.getByRole('heading', { level: 2, name: 'Standings' })).toBeVisible();
  const blocks = section.getByTestId('event-standings');
  await expect(blocks).toHaveCount(home.current_events.length);
  for (const [i, entry] of home.current_events.entries()) {
    const block = blocks.nth(i);
    await expect(block).toHaveAccessibleName(entry.event.name);
    const link = block.getByRole('heading', { level: 3 }).getByRole('link', { name: entry.event.name, exact: true });
    await expect(link).toHaveAttribute('href', new RegExp(`/event/${entry.event.event_id}/$`));
    for (const group of entry.standings) {
      const table = block.getByRole('table', { name: group.region ? `${group.region} standings` : 'Standings' });
      await expect(table).toBeVisible();
      await expect(table.locator('tbody tr')).toHaveCount(group.rows.length);
    }
  }
  await expectNoSeriousA11yViolations(page);
});
