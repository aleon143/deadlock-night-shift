import { expect, test } from '@playwright/test';
import type { PageHome } from '../src/lib/contracts.gen';
import { MOON_NAMES, moonPhase } from '../src/lib/moon';
import { expectNoSeriousA11yViolations, fixture, waitForIslands } from './journey-utils';

interface EventsDimension {
  dimensions: { events: { event_id: string; name: string; start_date: string | null }[] };
}


test.describe('moonlit', () => {
  test('moonlit: gallery shows all eight phases', async ({ page }) => {
    await page.goto('/dev/components/');
    await page.evaluate(() => document.querySelectorAll('details').forEach((d) => d.setAttribute('open', '')));
    const moons = page.locator('#moon-sample .moon');
    await expect(moons).toHaveCount(8);
    for (let i = 0; i < 8; i++) {
      const moon = moons.nth(i);
      await expect(moon).toHaveAttribute('data-phase', String(i));
      await expect(moon.locator('svg')).toHaveAttribute('aria-hidden', 'true');
      await expect(moon.locator('.visually-hidden')).toHaveText(MOON_NAMES[i] as string);
      await expect(moon).toHaveAttribute('title', MOON_NAMES[i] as string);
    }
  });

  test('moonlit: events list shows a moon per dated event', async ({ page }) => {
    const events = fixture<EventsDimension>('facts/player_match.json').dimensions.events;
    await page.goto('/events/');
    await waitForIslands(page);
    const dated = events.filter((e) => e.start_date);
    expect(dated.length).toBeGreaterThan(0);
    for (const e of events) {
      const row = page.locator('tbody tr', { has: page.getByText(e.name, { exact: true }) }).first();
      const moon = row.locator('td .moon');
      if (!e.start_date) {
        await expect(moon).toHaveCount(0);
        continue;
      }
      await expect(moon).toHaveCount(1);
      await expect(moon).toHaveAttribute('data-phase', String(moonPhase(e.start_date)?.index));
    }
    await expectNoSeriousA11yViolations(page);
  });

  test('moonlit: an events-list date cell reads "phase, date"', async ({ page }) => {
    await page.goto('/events/');
    await waitForIslands(page);
    const row = page.locator('tbody tr', { has: page.getByText('Night Shift #03', { exact: true }) }).first();
    const name = moonPhase('2025-08-27')?.name as string;
    await expect(row.getByRole('cell', { name: new RegExp(`${name},? 27 Aug 2025`) })).toHaveCount(1);
  });

  test('moonlit: event header shows its moon', async ({ page }) => {
    await page.goto('/event/ns-week-03/');
    const moon = page.locator('.page-header .moon');
    await expect(moon).toHaveCount(1);
    await expect(moon).toHaveAttribute('data-phase', String(moonPhase('2025-08-27')?.index));
    await expectNoSeriousA11yViolations(page);
  });

  test('moonlit: result cards show the series moon', async ({ page }) => {
    const latest = fixture<PageHome>('pages/home.json').latest_series;
    const starts = new Map(
      fixture<EventsDimension>('facts/player_match.json').dimensions.events.map((e) => [e.event_id, e.start_date]),
    );
    await page.goto('/');
    for (const s of latest) {
      const card = page.locator(`li.result-card[data-series="${s.series_id}"]`);
      const moon = card.locator('.series-meta .moon');
      const phase = moonPhase(starts.get(s.event.event_id));
      if (!phase) {
        await expect(moon).toHaveCount(0);
        continue;
      }
      await expect(moon).toHaveCount(1);
      await expect(moon).toHaveAttribute('data-phase', String(phase.index));
    }
  });
});
