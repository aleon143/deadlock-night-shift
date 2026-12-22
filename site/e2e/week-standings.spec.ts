/** Home standings: one block per event of the newest ISO week (`current_events`), newest first. */
import { expect, test } from '@playwright/test';
import type { PageHome } from '../src/lib/contracts.gen';
import { FULL_DATA, expectNoSeriousA11yViolations, fixture } from './journey-utils';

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

test('the fixture week renders #06 APAC then #68, each with its own heading, tables and link', async ({ page }) => {
  test.skip(FULL_DATA, 'asserts the committed fixture slice');
  // The committed fixture holds two real events of 2026-W50: shift06-apac (12-11) and ns-week-68 (12-09).
  const home = fixture<PageHome>('pages/home.json');
  expect(home.current_events.map((e) => e.event.event_id)).toEqual(['shift06-apac', 'ns-week-68']);
  await page.goto('/');
  const blocks = page.locator('section[aria-labelledby="standings-title"]').getByTestId('event-standings');
  await expect(blocks).toHaveCount(2);
  const expected = [
    { id: 'shift06-apac', name: 'Night Shift #06 APAC', regions: ['APAC'] },
    { id: 'ns-week-68', name: 'Night Shift #68', regions: ['EU', 'NA'] },
  ];
  const ids = new Set<string>();
  for (const [i, e] of expected.entries()) {
    const block = blocks.nth(i);
    const heading = block.getByRole('heading', { level: 3, name: e.name, exact: true });
    await expect(heading).toHaveAttribute('id', `standings-${e.id}`);
    await expect(block).toHaveAttribute('aria-labelledby', `standings-${e.id}`);
    await expect(heading.getByRole('link')).toHaveAttribute('href', new RegExp(`/event/${e.id}/$`));
    ids.add(`standings-${e.id}`);
    for (const region of e.regions) {
      const tableId = `standings-${e.id}-${region}`;
      const table = block.getByRole('table', { name: `${region} standings` });
      await expect(table).toBeVisible();
      await expect(table).toHaveAttribute('aria-labelledby', `${tableId}-caption`);
      ids.add(tableId);
    }
    await expect(block.getByRole('table')).toHaveCount(e.regions.length);
  }
  expect(ids.size).toBe(5);
  // Every id on the page is unique.
  const dupes = await page.evaluate(() => {
    const seen = new Map<string, number>();
    for (const el of document.querySelectorAll('[id]')) seen.set(el.id, (seen.get(el.id) ?? 0) + 1);
    return [...seen].filter(([, n]) => n > 1).map(([id]) => id);
  });
  expect(dupes).toEqual([]);
  await expectNoSeriousA11yViolations(page);
});
