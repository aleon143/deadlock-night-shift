/**
 * Hero art (owner decision 2026-12-18; plan §13 "Hero imagery", docs/schema.md "Hero art"):
 * the hero page banner, its fallbacks when a part of the art is missing (gallery states), and
 * the 32 px portraits wherever a table or scoreboard names a hero.
 */
import { expect, test, type Locator, type Page } from '@playwright/test';
import type { PageHero, PageHeroes, PageMatch, PageSeries } from '../src/lib/contracts.gen';
import { waitForIslands } from './entity-helpers';
import { expectAllImagesLoaded, expectNoSeriousA11yViolations, fixture, fixtureIds } from './journey-utils';

/** The first hero whose export carries the card, the background and the colour. */
function heroWithFullArt(): PageHero {
  for (const id of fixtureIds('hero')) {
    const hero = fixture<PageHero>(`pages/hero/${id}.json`);
    if (hero.art.card && hero.art.background && hero.art.accent) return hero;
  }
  throw new Error('no hero in this data has card, background and accent');
}

const pathOf = (src: string | null) => (src === null ? null : new URL(src).pathname);

/** The images under `scope` have loaded (lazy ones are scrolled to first). */
async function expectLoaded(images: Locator) {
  const count = await images.count();
  expect(count).toBeGreaterThan(0);
  for (let i = 0; i < count; i++) {
    const img = images.nth(i);
    await img.scrollIntoViewIfNeeded();
    await expect.poll(() => img.evaluate((el: HTMLImageElement) => el.complete && el.naturalWidth > 0)).toBe(true);
  }
}

async function noSidewaysScroll(page: Page) {
  const sizes = await page.evaluate(() => ({ doc: document.documentElement.scrollWidth, view: window.innerWidth }));
  expect(sizes.doc).toBeLessThanOrEqual(sizes.view);
}

test.describe('hero page banner', () => {
  test('shows the card and background under the base path, the name as h1 and the record', async ({ page }) => {
    const hero = heroWithFullArt();
    const id = hero.hero.hero_id;
    await page.goto(`/hero/${id}/`);
    const banner = page.locator('header.hero-banner');
    await expect(banner).toHaveCount(1);
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(hero.hero.name);
    await expect(banner.getByRole('heading', { level: 1, name: hero.hero.name })).toBeVisible();

    const card = banner.locator('.card-art img');
    expect(pathOf(await card.evaluate((el: HTMLImageElement) => el.src))).toBe(`/data/heroes/${id}/card.webp`);
    await expect(card).toHaveAttribute('alt', '');
    await expect(card).toHaveAttribute('fetchpriority', 'high');
    await expect(card).not.toHaveAttribute('loading', 'lazy');
    await expect(card).toHaveAttribute('width', /^\d+$/);
    await expect(card).toHaveAttribute('height', /^\d+$/);
    const background = banner.locator('img.bg');
    expect(pathOf(await background.evaluate((el: HTMLImageElement) => el.src))).toBe(`/data/heroes/${id}/background.webp`);
    await expect(background).toHaveAttribute('alt', '');
    await expectLoaded(banner.locator('img'));

    // The hero colour is decoration only: a custom property for the rules, never a text colour.
    await expect(banner).toHaveAttribute('data-accent', 'hero');
    expect(await banner.evaluate((el) => getComputedStyle(el).getPropertyValue('--hero-accent').trim().toUpperCase())).toBe(hero.art.accent);
    const textColours = await banner.evaluate((el) => [...new Set([...el.querySelectorAll('p, h1, span')].map((n) => getComputedStyle(n).color))]);
    const accentRgb = await banner.evaluate((el) => {
      const probe = document.createElement('span');
      probe.style.color = getComputedStyle(el).getPropertyValue('--hero-accent');
      el.append(probe);
      const colour = getComputedStyle(probe).color;
      probe.remove();
      return colour;
    });
    expect(textColours).not.toContain(accentRgb);

    // The banner is art and name only (owner decision 2026-12-18): the record is in the tiles below.
    await expect(banner.locator('dl, .stat')).toHaveCount(0);
    await expect(banner).not.toContainText('Win rate');
    await expect(banner).not.toContainText('Pick rate');
    await expect(banner).not.toContainText(`of ${hero.record.pick_rate.denominator} matches`);
    const record = page.locator('section[aria-labelledby="h-record"]');
    await expect(record.getByRole('heading', { name: 'Pick, ban and win rate' })).toBeVisible();
    await expect(record).toContainText(
      `picked in ${hero.record.picks} of ${hero.record.pick_rate.denominator} matches · ${hero.record.wins}–${hero.record.losses}`,
    );
    await expect(record).toContainText('Pick rate');
    await expect(record).toContainText('Win rate');
    if (hero.record.win_rate.value !== null) {
      await expect(record).toContainText((hero.record.win_rate.value * 100).toFixed(1));
    }
    await expectNoSeriousA11yViolations(page);
  });

  test('wide screens keep text out of the art window; the art is dimmed', async ({ page }) => {
    const hero = heroWithFullArt();
    for (const width of [1024, 1280, 1920]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(`/hero/${hero.hero.hero_id}/`);
      const edges = await page.locator('header.hero-banner').evaluate((banner) => {
        const box = banner.getBoundingClientRect();
        const right = Math.max(
          ...[...banner.querySelectorAll('.eyebrow, .name, .subtitle')].map((el) => {
            const range = document.createRange();
            range.selectNodeContents(el);
            return range.getBoundingClientRect().right;
          }),
        );
        return { textEnd: (right - box.left) / box.width, opacity: Number(getComputedStyle(banner.querySelector('img.bg') as Element).opacity) };
      });
      // HeroBanner.astro: the scrim holds the art at 16% up to 64% of the width (--text-zone).
      expect(edges.textEnd, `text ends inside the scrimmed zone at ${width} px`).toBeLessThanOrEqual(0.64);
      expect(edges.opacity).toBeLessThanOrEqual(0.5);
    }
  });

  test('at 375 px the banner stacks without sideways scroll', async ({ page }) => {
    const hero = heroWithFullArt();
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto(`/hero/${hero.hero.hero_id}/`);
    const banner = page.locator('header.hero-banner');
    await expect(banner.getByRole('heading', { level: 1, name: hero.hero.name })).toBeVisible();
    await noSidewaysScroll(page);
    const [card, title, subtitle] = await Promise.all(
      ['.card-art', '.name', '.subtitle'].map((sel) => banner.locator(sel).boundingBox()),
    );
    if (!card || !title || !subtitle) throw new Error('banner parts missing');
    expect(title.x, 'title beside the card').toBeGreaterThanOrEqual(card.x + card.width);
    expect(subtitle.y, 'subtitle under the card').toBeGreaterThanOrEqual(card.y + card.height);
    expect(subtitle.x + subtitle.width).toBeLessThanOrEqual(375);
    await expectNoSeriousA11yViolations(page);
  });

  test('no layout shift: the card box is fixed before the image loads', async ({ page }) => {
    const hero = heroWithFullArt();
    // Hold the images back, measure, then let them through.
    let release: () => void = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    await page.route('**/data/heroes/**', async (route) => {
      await held;
      await route.continue();
    });
    await page.goto(`/hero/${hero.hero.hero_id}/`, { waitUntil: 'domcontentloaded' });
    const banner = page.locator('header.hero-banner');
    await page.evaluate(() => document.fonts.ready);
    const before = await banner.boundingBox();
    release();
    await expectLoaded(banner.locator('img'));
    expect(await banner.boundingBox()).toEqual(before);
  });
});

test.describe('hero banner fallbacks (gallery states)', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/dev/components/');
    await page.locator('#pages').scrollIntoViewIfNeeded();
  });
  const state = (page: Page, id: string) => page.locator(`[data-banner="${id}"] .hero-banner`);

  test('full art', async ({ page }) => {
    const banner = state(page, 'full');
    await expect(banner.locator('.card-art img')).toHaveCount(1);
    await expect(banner.locator('img.bg')).toHaveCount(1);
    await expect(banner).toHaveAttribute('data-accent', 'hero');
    await expectLoaded(banner.locator('img'));
    // The gallery has one h1 of its own: banners there use a paragraph.
    await expect(banner.locator('h1')).toHaveCount(0);
  });

  test('no background: plain dark surface, card kept', async ({ page }) => {
    const banner = state(page, 'no-background');
    await expect(banner.locator('img.bg')).toHaveCount(0);
    await expect(banner.locator('.scrim')).toHaveCount(0);
    await expect(banner.locator('.card-art img')).toHaveCount(1);
    await expect(banner).toHaveAttribute('data-background', 'no');
  });

  test('no card: the text starts at the left edge', async ({ page }) => {
    const banner = state(page, 'no-card');
    await expect(banner.locator('.card-art')).toHaveCount(0);
    await expect(banner.locator('img.bg')).toHaveCount(1);
    const [box, name] = await Promise.all([banner.locator('.inner').boundingBox(), banner.locator('.name').boundingBox()]);
    if (!box || !name) throw new Error('banner parts missing');
    expect(name.x - box.x).toBeLessThanOrEqual(24);
  });

  test('no hero colour: the theme accent', async ({ page }) => {
    const banner = state(page, 'no-accent');
    await expect(banner).toHaveAttribute('data-accent', 'theme');
    const colours = await banner.evaluate((el) => ({
      hero: getComputedStyle(el).getPropertyValue('--hero-accent').trim(),
      theme: getComputedStyle(document.documentElement).getPropertyValue('--accent').trim(),
    }));
    expect(colours.hero).toBe(colours.theme);
  });

  test('no art at all: name and subtitle only', async ({ page }) => {
    const banner = state(page, 'text-only');
    await expect(banner.locator('img')).toHaveCount(0);
    await expect(banner.locator('.card-art')).toHaveCount(0);
    await expect(banner.locator('.name')).toBeVisible();
    await expect(banner.locator('.subtitle')).toBeVisible();
  });

  test('table cell with several heroes: portrait, initials fallback, plain text when empty', async ({ page }) => {
    const table = page.getByRole('table', { name: 'Roster · hero pool cell' });
    const rows = table.locator('tbody tr');
    // First row: the example hero with its portrait, then heroes without one (initials).
    const items = rows.nth(0).locator('ul.items li');
    const entries = await items.count();
    expect(entries).toBeGreaterThan(1);
    await expect(rows.nth(0).locator('ul.items a.entity')).toHaveCount(entries);
    await expect(rows.nth(0).locator('ul.items .portrait')).toHaveCount(entries);
    await expect(items.first().locator('.portrait img')).toHaveCount(1);
    await expectLoaded(items.first().locator('img'));
    await expect(items.first()).toContainText('(3)');
    const fallback = items.nth(1);
    await expect(fallback.locator('img')).toHaveCount(0);
    const name = (await fallback.locator('a.entity').textContent()) ?? '';
    await expect(fallback.locator('.portrait')).toHaveText(name.slice(0, 2));
    await expect(rows.nth(1).locator('ul.items li')).toHaveCount(1);
    await expect(rows.nth(2).locator('ul.items')).toHaveCount(0);
    await expect(rows.nth(2)).toContainText('No games in window');
  });
});

test.describe('hero portraits', () => {
  test('match scoreboard: each player line shows the hero portrait', async ({ page }) => {
    const matchId = fixtureIds('match').find((id) =>
      fixture<PageMatch>(`pages/match/${id}.json`).sides.some((s) => s.players.some((p) => p.hero.portrait !== null)),
    );
    test.skip(matchId === undefined, 'no match with a hero portrait in this data');
    const match = fixture<PageMatch>(`pages/match/${matchId}.json`);
    await page.goto(`/match/${matchId}/`);
    const line = match.sides.flatMap((s) => s.players).find((p) => p.hero.portrait !== null);
    if (!line) throw new Error('unreachable');
    const img = page.locator(`main .boards a.portrait[href$="/hero/${line.hero.hero_id}/"] img`).first();
    expect(pathOf(await img.evaluate((el: HTMLImageElement) => el.src))).toBe(`/${line.hero.portrait}`);
    await expect(img).toHaveAttribute('loading', 'lazy');
    await expect(img).toHaveAttribute('alt', '');
    const withArt = match.sides.flatMap((s) => s.players).filter((p) => p.hero.portrait !== null).length;
    await expect(page.locator('main .boards a.portrait img')).toHaveCount(withArt);
    await expectLoaded(page.locator('main .boards a.portrait img'));
    // The link still names the hero for screen readers.
    await expect(page.locator(`main .boards a.portrait[href$="/hero/${line.hero.hero_id}/"]`).first()).toContainText(line.hero.name);
  });

  test('heroes list: a portrait in every hero row', async ({ page }) => {
    const heroes = fixture<PageHeroes>('pages/heroes.json');
    await page.goto('/heroes/');
    await waitForIslands(page);
    const table = page.getByRole('table', { name: 'Heroes' });
    const withArt = heroes.rows.filter((r) => r.hero.portrait !== null);
    expect(withArt.length).toBeGreaterThan(0);
    await expect(table.locator('tbody tr')).toHaveCount(heroes.rows.length);
    await expect(table.locator('tbody th img')).toHaveCount(withArt.length);
    const first = withArt[0];
    if (!first) throw new Error('unreachable');
    const img = table.locator('tbody tr', { has: page.getByRole('link', { name: first.hero.name, exact: true }) }).locator('img');
    expect(pathOf(await img.evaluate((el: HTMLImageElement) => el.src))).toBe(`/${first.hero.portrait}`);
    // The heroes list uses 40 px portraits (the others 32 px).
    expect(await img.evaluate((el) => el.getBoundingClientRect().width)).toBeLessThanOrEqual(40);
    await expectLoaded(table.locator('tbody th img'));
  });

  const playerId = fixtureIds('player')[0];
  const teamId = fixtureIds('team')[0];
  const eventId = fixtureIds('event')[0];
  const pair = fixtureIds('player').slice(0, 2);
  const PAGES: [string, string | undefined, string][] = [
    ['home: hero pick leaders', '/', 'Hero pick leaders'],
    ['player: hero pool', playerId && `/player/${playerId}/`, 'Hero pool'],
    ['player: match history', playerId && `/player/${playerId}/`, 'Match history'],
    ['team: hero pool', teamId && `/team/${teamId}/`, 'Hero pool'],
    ['event: hero picks', eventId && `/event/${eventId}/`, 'Hero picks'],
    ['compare: hero pools', pair.length === 2 ? `/compare/?a=${pair[0]}&b=${pair[1]}&min=1` : undefined, 'hero pool'],
    ['records: single-game records', '/leaderboards/?stat=kills', 'record'],
  ];
  for (const [name, path, caption] of PAGES) {
    test(`${name}: hero cells carry loaded portraits`, async ({ page }) => {
      test.skip(path === undefined, 'not in this data');
      await page.goto(path as string);
      await waitForIslands(page);
      const table = page.getByRole('table', { name: new RegExp(caption) }).first();
      await expect(table).toBeAttached();
      // On phones a hero column can be a secondary one, shown by the table's "More columns".
      // (A clicked button is renamed "Fewer columns", so the first match is always the next one.)
      const more = page.getByRole('button', { name: 'More columns' }).filter({ visible: true });
      while ((await more.count()) > 0) await more.first().click();
      const images = table.locator('tbody .portrait img');
      await expect(images.first()).toBeAttached();
      const src = await images.first().evaluate((el: HTMLImageElement) => el.src);
      expect(pathOf(src)).toMatch(/^\/data\/heroes\/\d+\/portrait\.webp$/);
      await expectLoaded(images);
      await expectAllImagesLoaded(page);
    });
  }

  test('series rosters: each hero of a pool shows its portrait, name and games', async ({ page }) => {
    const seriesId = 'ns-week-04-eu-finals';
    const series = fixture<PageSeries>(`pages/series/${seriesId}.json`);
    await page.goto(`/series/${seriesId}/`);
    // axe first, at the top of the page: once the rosters are scrolled under the sticky site
    // header, axe counts the overlap as a target-size failure (any scrolled content would).
    await expectNoSeriousA11yViolations(page);
    let portraits = 0;
    for (const side of [series.team_a, series.team_b]) {
      const table = page.getByRole('table', { name: `${side.team.name} roster` });
      await table.scrollIntoViewIfNeeded();
      await expect(table.locator('tbody tr')).toHaveCount(side.roster.length);
      // A long pool folds its tail behind "+N more".
      for (const more of await table.locator('details.pool-more > summary').all()) await more.click();
      for (const player of side.roster) {
        const row = table.locator('tbody tr', { has: page.getByRole('link', { name: player.player.name, exact: true }) });
        await expect(row.locator('ul.items li:not(.more)')).toHaveCount(player.hero_pool.length);
        for (const entry of player.hero_pool) {
          const item = row.locator('ul.items li:not(.more)', { has: page.getByRole('link', { name: entry.hero.name, exact: true }) });
          await expect(item.getByRole('link')).toHaveAttribute('href', new RegExp(`/hero/${entry.hero.hero_id}/$`));
          await expect(item).toContainText(`(${entry.games})`);
          if (entry.hero.portrait === null) {
            // Text fallback: initials in the portrait box, no image.
            await expect(item.locator('img')).toHaveCount(0);
            await expect(item.locator('.portrait')).toHaveText(entry.hero.name.slice(0, 2));
          } else {
            portraits += 1;
            const img = item.locator('.portrait img');
            expect(pathOf(await img.evaluate((el: HTMLImageElement) => el.src))).toBe(`/${entry.hero.portrait}`);
            await expect(img).toHaveAttribute('alt', '');
            await expect(img).toHaveAttribute('loading', 'lazy');
          }
        }
      }
      if (side.roster.some((p) => p.hero_pool.some((h) => h.hero.portrait !== null))) await expectLoaded(table.locator('ul.items img'));
    }
    expect(portraits, 'the fixture series has hero portraits in its rosters').toBeGreaterThan(0);
  });

  test('footer credits the art', async ({ page }) => {
    await page.goto('/');
    const credit = page.locator('footer .credits li', { hasText: 'Hero art' });
    await expect(credit).toContainText('official Deadlock artwork © Valve');
    await expect(credit.getByRole('link', { name: 'deadlock-api' })).toHaveAttribute('href', 'https://deadlock-api.com');
  });

  test('data page: MIT covers the code and JSON data, not the hero artwork', async ({ page }) => {
    await page.goto('/data/');
    const licence = page.locator('section[aria-labelledby="h-licence"]');
    await expect(licence).toContainText('The code and the exported JSON data files are published under the MIT licence');
    await expect(licence).not.toContainText('exported files are published under the MIT');
    const art = licence.getByTestId('art-licence');
    await expect(art).toContainText('not covered by the MIT licence');
    await expect(art).toContainText('© Valve');
    await expect(art.getByRole('link', { name: 'deadlock-api' })).toHaveAttribute('href', 'https://deadlock-api.com');
  });
});
