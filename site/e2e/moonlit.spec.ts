import { expect, test } from '@playwright/test';
import type { PageHome } from '../src/lib/contracts.gen';
import { MOON_NAMES, litPath, moonPhase } from '../src/lib/moon';
import { expectNoSeriousA11yViolations, fixture, fixtureIds, waitForIslands } from './journey-utils';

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
    expect(await disc.getAttribute('stroke')).toBe('var(--text-muted)');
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
      expect(await moon.locator('path').getAttribute('d')).toBe(litPath(phase.fraction, 1, 0, 0));
    }
  });

  test('moonlit: SeriesList cards draw the moon of the event date', async ({ page }) => {
    const starts = new Map(
      fixture<EventsDimension>('facts/player_match.json').dimensions.events.map((e) => [e.event_id, e.start_date]),
    );
    const series = fixture<{ series: { series_id: string; event: { event_id: string } }[] }>('pages/team/cloud9.json').series;
    expect(series.length).toBeGreaterThan(0);
    await page.goto('/team/cloud9/');
    let checked = 0;
    for (const s of series) {
      const phase = moonPhase(starts.get(s.event.event_id));
      const moon = page.locator(`li.result-card[data-series="${s.series_id}"] .meta .moon`);
      if (!phase) {
        await expect(moon).toHaveCount(0);
        continue;
      }
      await expect(moon).toHaveCount(1);
      expect(await moon.locator('path').getAttribute('d'), s.series_id).toBe(litPath(phase.fraction, 1, 0, 0));
      checked++;
    }
    expect(checked).toBeGreaterThan(0);
  });
});

test.describe('moonlit week strip', () => {
  const datedEvents = () =>
    fixture<EventsDimension>('facts/player_match.json')
      .dimensions.events.filter((e) => e.start_date)
      .sort((a, b) => a.order - b.order);

  test('moonlit: home week strip', async ({ page, request }) => {
    const expected = Math.min(8, datedEvents().length);
    const shown = datedEvents().slice(-expected);
    const pages = new Set(fixtureIds('event'));
    expect(shown.some((e) => pages.has(e.event_id))).toBe(true);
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
      const id = shown[i]?.event_id as string;
      const link = item.locator('a');
      if (pages.has(id)) {
        await expect(link).toHaveCount(1);
        const href = (await link.getAttribute('href')) as string;
        expect(href.endsWith(`event/${id}/`), href).toBe(true);
        expect((await request.get(href)).status()).toBe(200);
      } else {
        await expect(link).toHaveCount(0);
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
      // Each gradient's centre (first) colour; color-mix computes to rgba(...) or color(srgb r g b / a),
      // and an opaque colour serialises as rgb(...) with no alpha, which counts as 1.
      const centres = bgImage
        .split('radial-gradient(')
        .slice(1)
        .map((g) => {
          const c = /(rgba?\([^)]*\)|color\([^)]*\))/.exec(g)?.[1] as string;
          expect(c, g).toBeTruthy();
          const rgba = /^rgba\(\s*[\d.]+,\s*[\d.]+,\s*[\d.]+,\s*([\d.]+)\)$/.exec(c);
          if (rgba) return Number(rgba[1]);
          const srgb = /\/\s*([\d.]+)\)$/.exec(c);
          if (c.startsWith('color(')) return srgb ? Number(srgb[1]) : 1;
          return 1;
        });
      expect(centres.length).toBeGreaterThanOrEqual(8);
      expect(centres.length).toBeLessThanOrEqual(14);
      for (const a of centres) {
        expect(a).toBeGreaterThan(0);
        expect(a).toBeLessThanOrEqual(0.15);
      }
      expect(await field.evaluate((el) => getComputedStyle(el).maskImage)).toBe('none');
      expect(await field.evaluate((el) => getComputedStyle(el).animationName)).toBe('none');
      expect(await page.locator('h1').first().evaluate((el) => getComputedStyle(el).color)).toBe('rgb(230, 238, 242)');
      await expectNoSeriousA11yViolations(page);
    }
  });

  test('moonlit: winning result cards glow green, on both sides', async ({ page }) => {
    await page.goto('/');
    const glowColor = 'rgba(90, 209, 154, 0.4)';
    const hoverGlow = 'rgba(90, 209, 154, 0.3)';
    const unusedGlow = await page.evaluate(() => {
      const probe = document.createElement('i');
      probe.style.color = 'var(--glow)';
      document.body.append(probe);
      const c = getComputedStyle(probe).color;
      probe.remove();
      return c;
    });
    expect(unusedGlow).not.toMatch(/rgba\(0, 0, 0, 0\)|transparent/);
    const hovers = await page.evaluate(() => matchMedia('(hover: hover)').matches);
    for (const side of ['a', 'b']) {
      const card = page.locator(`li.result-card[data-winner-side='${side}']`).first();
      await expect(card, `a fixture card won by side ${side}`).toBeVisible();
      const shadow = () => card.evaluate((el) => getComputedStyle(el).boxShadow);
      const base = await shadow();
      expect(base).toMatch(/inset/);
      expect(base).toContain(`${glowColor} 0px 0px 24px -8px`);
      if (hovers) {
        await card.hover();
        await expect.poll(shadow).toContain(`${hoverGlow} 0px 0px 16px 0px`);
        const hovered = await shadow();
        expect(hovered).toMatch(/inset/);
        expect(hovered).toContain(`${glowColor} 0px 0px 24px -8px`);
        await page.mouse.move(0, 0);
      }
    }
    // The gallery has a no-winner result card: no winner glow.
    await page.goto('/dev/components/');
    await page.evaluate(() => document.querySelectorAll('details').forEach((d) => d.setAttribute('open', '')));
    const none = page.locator('.result-card:not([data-winner-side])').first();
    await expect(none).toBeAttached();
    expect(await none.evaluate((el) => getComputedStyle(el).boxShadow)).not.toMatch(/24px -8px/);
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

  test('moonlit: Moon over the city in compact headers, bigger moons', async ({ page }) => {
    const events = fixture<EventsDimension>('facts/player_match.json').dimensions.events;
    await page.setViewportSize({ width: 1280, height: 800 });
    let checked = 0;
    for (const e of events) {
      if (!e.start_date || !fixtureIds('event').includes(e.event_id)) continue;
      await page.goto(`/event/${e.event_id}/`);
      const header = page.locator('main header.page-header');
      await expect(header.locator('img.card')).toHaveCount(0);
      if ((await header.getAttribute('data-art')) !== 'yes') continue;
      await expect(header.locator('.moon-city')).toHaveAttribute('data-phase', String(moonPhase(e.start_date)?.index));
      checked++;
    }
    expect(checked).toBeGreaterThan(0);
    await page.goto('/events/');
    await waitForIslands(page);
    const list = page.locator('main header.page-header .moon-city');
    await expect(list).toBeVisible();
    await expect(list).toHaveAttribute('data-phase', String(moonPhase(new Date().toISOString())?.index));
    expect((await page.locator('tbody td .moon svg').first().boundingBox())?.width).toBe(20);
    await page.goto('/');
    expect((await page.getByRole('navigation', { name: 'Recent weeks' }).locator('.moon svg').first().boundingBox())?.width).toBe(30);
    await page.setViewportSize({ width: 375, height: 800 });
    await page.goto('/events/');
    await expect(page.locator('main header.page-header .moon-city')).toBeHidden();
  });

  test('moonlit: match and series headers carry their event week moon, exact path, not today', async ({ page }) => {
    const events = fixture<EventsDimension>('facts/player_match.json').dimensions.events;
    await page.setViewportSize({ width: 1280, height: 800 });
    const cases: { path: string; eventId: string }[] = [
      ...fixtureIds('match').map((id) => ({ path: `/match/${id}/`, eventId: fixture<{ header: { event: { event_id: string } } }>(`pages/match/${id}.json`).header.event.event_id })),
      ...fixtureIds('series').map((id) => ({ path: `/series/${id}/`, eventId: fixture<{ series: { event: { event_id: string } } }>(`pages/series/${id}.json`).series.event.event_id })),
    ];
    let checked = 0;
    const kinds = new Set<string>();
    for (const c of cases) {
      await page.goto(c.path);
      const header = page.locator('main header.page-header');
      if ((await header.getAttribute('data-art')) !== 'yes') continue;
      const start = events.find((e) => e.event_id === c.eventId)?.start_date;
      const city = header.locator('.moon-city');
      const phase = moonPhase(start);
      if (!phase) {
        await expect(city, c.path).toHaveCount(0);
      } else {
        await expect(city, c.path).toHaveAttribute('data-phase', String(phase.index));
        await expect(city).not.toHaveAttribute('data-live', 'yes');
        await expect(city.locator('path.lit'), c.path).toHaveAttribute('d', litPath(phase.fraction, 46, 50, 50));
      }
      kinds.add(c.path.split('/')[1] as string);
      checked++;
    }
    expect(checked).toBeGreaterThan(0);
    expect([...kinds].sort()).toEqual(['match', 'series']);
  });

  test('moonlit: the halo uses the theme accent, never the hero accent', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    const theme = [110, 231, 224];
    let checked = 0;
    for (const path of ['/events/', '/teams/', '/event/ns-week-03/', '/event/ns-week-04/', '/event/shift06-apac/']) {
      await page.goto(path);
      const header = page.locator('main header.page-header');
      if ((await header.getAttribute('data-art')) !== 'yes') continue;
      const hex = (await header.evaluate((el) => getComputedStyle(el).getPropertyValue('--hero-accent'))).trim();
      const m = /^#([0-9a-f]{6})$/i.exec(hex);
      if (!m) continue;
      const rgb = [0, 2, 4].map((i) => parseInt((m[1] as string).slice(i, i + 2), 16));
      if (rgb.join() === theme.join()) continue;
      const filter = await header.locator('.orb').evaluate((el) => getComputedStyle(el).filter);
      expect(filter, path).toContain(`rgb(${theme.join(', ')})`);
      expect(filter, path).not.toContain(`rgb(${rgb.join(', ')})`);
      checked++;
    }
    expect(checked).toBeGreaterThan(0);
  });

  test('moonlit: the live moon updates to the browser date, path and phase, without moving the header', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    const built = moonPhase(new Date().toISOString())?.index;
    // Two dates a week apart: at least one differs from the build date's phase.
    const dates = ['2026-01-03T12:00:00Z', '2026-01-10T12:00:00Z'];
    const heights: number[] = [];
    let differed = 0;
    for (const iso of dates) {
      const expected = moonPhase(iso);
      if (!expected) throw new Error('no phase');
      const fresh = await page.context().newPage();
      await fresh.setViewportSize({ width: 1280, height: 800 });
      await fresh.clock.setFixedTime(new Date(iso));
      await fresh.goto('/events/');
      const city = fresh.locator('main header.page-header .moon-city');
      await expect(city).toHaveAttribute('data-phase', String(expected.index));
      await expect(city.locator('path.lit')).toHaveAttribute('d', litPath(expected.fraction, 46, 50, 50));
      heights.push((await fresh.locator('main header.page-header').boundingBox())?.height ?? 0);
      if (expected.index !== built) differed++;
      await fresh.close();
    }
    expect(differed).toBeGreaterThan(0);
    expect(heights[0]).toBe(heights[1]);
    expect(heights[0]).toBeLessThanOrEqual(130);
  });

  test('moonlit: moon sizes on cards and in the header eyebrow', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/');
    expect((await page.locator('.meta-moon svg').first().boundingBox())?.width).toBe(18);
    await page.goto('/event/ns-week-03/');
    expect((await page.locator('main header.page-header .eyebrow .moon svg').boundingBox())?.width).toBe(22);
  });

  test('moonlit: gallery MoonCity sample draws its orb inside its frame', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/dev/components/');
    await page.evaluate(() => document.querySelectorAll('details').forEach((d) => d.setAttribute('open', '')));
    const frame = page.locator('.moon-city-sample');
    const orb = frame.locator('.orb');
    await expect(orb).toBeVisible();
    const f = await frame.boundingBox();
    const o = await orb.boundingBox();
    if (!f || !o) throw new Error('no box');
    expect(f.height).toBeGreaterThan(100);
    expect(o.x).toBeGreaterThanOrEqual(f.x);
    expect(o.y).toBeGreaterThanOrEqual(f.y);
    expect(o.x + o.width).toBeLessThanOrEqual(f.x + f.width);
    expect(o.y + o.height).toBeLessThanOrEqual(f.y + f.height);
  });
});
