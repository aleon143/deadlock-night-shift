import { expect, test } from '@playwright/test';
import { litPath, moonPhase } from '../src/lib/moon';
import { expectNoSeriousA11yViolations, fixture, fixtureIds, waitForIslands } from './journey-utils';

interface EventsDimension {
  dimensions: { events: { event_id: string; name: string; start_date: string | null; order: number }[] };
}

test.describe('moonlit week strip', () => {
  test('clarity: the home page has no week strip', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByRole('navigation', { name: 'Recent weeks' })).toHaveCount(0);
    await expect(page.locator('.week-strip')).toHaveCount(0);
    await expect(page.getByText('with the moon on its date')).toHaveCount(0);
  });

  test('clarity: the gallery has no week strip', async ({ page }) => {
    await page.goto('/dev/components/');
    await expect(page.locator('#week-strip-sample')).toHaveCount(0);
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
      expect(await page.locator('h1').first().evaluate((el) => getComputedStyle(el).color)).toBe('rgb(243, 248, 251)');
      await expectNoSeriousA11yViolations(page);
    }
  });

  test('moonlit: winning result cards glow green, on both sides', async ({ page }) => {
    await page.goto('/');
    // color-mix() over --win (90 209 154) serialises as color(srgb ...) in computed styles.
    const glowColor = 'color(srgb 0.352941 0.819608 0.603922 / 0.4)';
    const hoverGlow = 'color(srgb 0.352941 0.819608 0.603922 / 0.3)';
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
    // About 40 pages, spread over every week, however large the export is.
    const step = Math.max(1, Math.floor(cases.length / 40));
    for (const c of cases.filter((_, i) => i % step === 0)) {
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
    const theme = [94, 242, 234];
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
