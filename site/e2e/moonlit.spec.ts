import { expect, test } from '@playwright/test';
import type { PageHome } from '../src/lib/contracts.gen';
import { MOON_NAMES, moonPhase } from '../src/lib/moon';
import { expectNoSeriousA11yViolations, fixture, waitForIslands } from './journey-utils';

interface EventsDimension {
  dimensions: { events: { event_id: string; name: string; start_date: string | null; order: number }[] };
}


test.describe('moonlit', () => {
  test('moonlit: gallery shows all eight phases', async ({ page }) => {
    await page.goto('/dev/components/');
    await page.evaluate(() => document.querySelectorAll('details').forEach((d) => d.setAttribute('open', '')));
    const moons = page.locator('#moon-sample .moon');
    await expect(moons).toHaveCount(8);
    const disc = moons.first().locator('circle.disc');
    expect(await disc.getAttribute('stroke')).toBe('var(--border-strong)');
    expect(Number(await disc.getAttribute('stroke-width'))).toBeGreaterThan(0);
    for (let i = 0; i < 8; i++) {
      const moon = moons.nth(i);
      await expect(moon).toHaveAttribute('data-phase', String(i));
      await expect(moon.locator('svg')).toHaveAttribute('aria-hidden', 'true');
      await expect(moon.locator('.visually-hidden')).toHaveText(`${MOON_NAMES[i]}, `);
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
    await expect(row.getByRole('cell', { name: new RegExp(`${name}, 27 Aug 2025`) })).toHaveCount(1);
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

test.describe('moonlit week strip', () => {
  const datedEvents = () =>
    fixture<EventsDimension>('facts/player_match.json')
      .dimensions.events.filter((e) => e.start_date)
      .sort((a, b) => a.order - b.order);

  test('moonlit: home week strip', async ({ page, request }) => {
    const expected = Math.min(8, datedEvents().length);
    await page.goto('/');
    const nav = page.getByRole('navigation', { name: 'Recent weeks' });
    const items = nav.locator('li');
    await expect(nav.locator('.caption')).toHaveText(
      expected === 1 ? 'The latest week, with the moon on its date' : `The last ${expected} weeks, each with the moon on its date`,
    );
    await expect(items).toHaveCount(expected);
    for (let i = 0; i < expected; i++) {
      const item = items.nth(i);
      await expect(item.locator('.moon')).toHaveCount(1);
      const link = item.locator('a');
      if ((await link.count()) > 0) {
        const res = await request.get((await link.getAttribute('href')) as string);
        expect(res.status()).toBe(200);
      }
    }
    const current = nav.locator('[aria-current="true"]');
    await expect(current).toHaveCount(1);
    await expect(current).toContainText(datedEvents().at(-1)?.name.replace(/^Night Shift /, '') as string);
    await expect(items.last().locator('[aria-current="true"]')).toHaveCount(1);
    await expectNoSeriousA11yViolations(page);
  });

  test('moonlit: week strip does not overflow at 375 px', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 800 });
    await page.goto('/');
    await expect(page.getByRole('navigation', { name: 'Recent weeks' })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  });

  test('moonlit: gallery shows the week strip', async ({ page }) => {
    await page.goto('/dev/components/');
    await page.evaluate(() => document.querySelectorAll('details').forEach((d) => d.setAttribute('open', '')));
    await expect(page.locator('#week-strip-sample li')).not.toHaveCount(0);
    await expect(page.locator('#week-strip-sample .caption')).toContainText('with the moon on its date');
  });
  test('moonlit: page titles sit on a starfield', async ({ page }) => {
    for (const path of ['/', '/team/cloud9/']) {
      await page.goto(path);
      const field = page.locator('.page-header .starfield').first();
      await expect(field).toHaveCount(1);
      await expect(field).toHaveAttribute('aria-hidden', 'true');
      const bgImage = await field.evaluate((el) => getComputedStyle(el).backgroundImage);
      const gradients = bgImage.match(/radial-gradient/g) ?? [];
      expect(gradients.length).toBeGreaterThanOrEqual(8);
      expect(gradients.length).toBeLessThanOrEqual(14);
      // color-mix computes to rgba(...) or color(srgb r g b / a) depending on the engine.
      const alphas = [
        ...[...bgImage.matchAll(/rgba\(\s*\d+,\s*\d+,\s*\d+,\s*([\d.]+)\)/g)].map((m) => Number(m[1])),
        ...[...bgImage.matchAll(/color\(srgb [\d. ]+\/\s*([\d.]+)\)/g)].map((m) => Number(m[1])),
      ];
      expect(alphas.length).toBeGreaterThanOrEqual(12);
      expect(await field.evaluate((el) => getComputedStyle(el).maskImage)).toBe('none');
      expect(alphas.length).toBeGreaterThan(0);
      for (const a of alphas) expect(a).toBeLessThanOrEqual(0.15);
      expect(await field.evaluate((el) => getComputedStyle(el).animationName)).toBe('none');
      expect(await page.locator('h1').first().evaluate((el) => getComputedStyle(el).color)).toBe('rgb(230, 238, 242)');
      await expectNoSeriousA11yViolations(page);
    }
  });

  test('moonlit: winning result cards glow', async ({ page }) => {
    await page.goto('/');
    const shadow = (sel: string) => page.locator(sel).first().evaluate((el) => getComputedStyle(el).boxShadow);
    const winner = page.locator('li.result-card[data-winner-side]').first();
    await expect(winner).toBeVisible();
    const base = await shadow('li.result-card[data-winner-side]');
    expect(base).toMatch(/inset/);
    expect(base).toMatch(/rgba?\([^)]*\) 0px 0px 24px -8px/);
    // The fixture's home cards all have winners; the gallery has a no-winner result card.
    await page.goto('/dev/components/');
    await page.evaluate(() => document.querySelectorAll('details').forEach((d) => d.setAttribute('open', '')));
    await expect(page.locator('.result-card:not([data-winner-side])').first()).toBeAttached();
    expect(await shadow('.result-card:not([data-winner-side])')).not.toMatch(/24px -8px/);
    await page.goto('/');
    if (await page.evaluate(() => matchMedia('(hover: hover)').matches)) {
      await winner.hover();
      await expect.poll(() => shadow('li.result-card[data-winner-side]')).toMatch(/ 0px 0px 16px 0px/);
      const hovered = await shadow('li.result-card[data-winner-side]');
      expect(hovered).toMatch(/inset/);
      expect(hovered).toMatch(/24px -8px/);
    }
  });

  test('moonlit: crescent logo mark', async ({ page }) => {
    await page.goto('/');
    const mark = page.locator('.topbar .brand .mark');
    await expect(mark.locator('svg path')).toHaveCount(1);
    expect(await mark.evaluate((el) => getComputedStyle(el, '::after').content)).toBe('none');
  });

  test('moonlit: no horizontal overflow at 375', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 800 });
    for (const path of ['/', '/events/', '/event/ns-week-03/']) {
      await page.goto(path);
      await waitForIslands(page);
      const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(over, path).toBeLessThanOrEqual(0);
    }
  });
});
