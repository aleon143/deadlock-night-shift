/**
 * Final QA sweep (phase 6, Task 3): every page template, at the viewport of the project that runs
 * it (playwright.qa.config.ts runs it at 375, 768 and 1280 px), on the data the server was built
 * from. Each template: axe (no serious or critical issue), no horizontal page overflow, keyboard
 * only (skip link first, then visible focus on every stop) and no personal data from Steam.
 */
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { expect, test, type Page } from '@playwright/test';
import type { PageHome } from '../src/lib/contracts.gen';
import { FIXTURE_DIR, expectNoSeriousA11yViolations, fixture, fixtureIds } from './journey-utils';
import { waitForIslands } from './entity-helpers';

/** Fields the Steam profile endpoint returns besides the persona name (docs/build.md): never stored. */
const PERSONAL = /realname|loccountrycode|locstatecode|loccityid|steamcommunity\.com\/(?:id|profiles)\/|avatars\.(?:steamstatic|akamai|cloudflare)/i;

const first = (kind: string) => fixtureIds(kind)[0];
const home = fixture<PageHome>('pages/home.json');
const twoPlayers = fixtureIds('player').slice(0, 2);
const firstHero = first('hero');

const TEMPLATES: [string, string | undefined][] = [
  ['home', '/'],
  ['matches', '/matches/'],
  ['events', '/events/'],
  ['players', '/players/'],
  ['teams', '/teams/'],
  ['heroes', '/heroes/'],
  ['records', '/leaderboards/'],
  ['ratings', '/ratings/'],
  ['compare (empty)', '/compare/'],
  ['compare (two players)', twoPlayers.length === 2 ? `/compare/?a=${twoPlayers[0]}&b=${twoPlayers[1]}&min=1` : undefined],
  ['search', firstHero ? `/search/?q=${encodeURIComponent(heroName(firstHero))}` : '/search/'],
  ['glossary', '/glossary/'],
  ['coverage', '/coverage/'],
  ['data', '/data/'],
  ['match', first('match') && `/match/${first('match')}/`],
  ['player', first('player') && `/player/${first('player')}/`],
  ['team', first('team') && `/team/${first('team')}/`],
  ['hero', firstHero && `/hero/${firstHero}/`],
  ['event', first('event') && `/event/${first('event')}/`],
  ['series', first('series') && `/series/${first('series')}/`],
  ['h2h', first('h2h') && `/h2h/${first('h2h')}/`],
  ['404', '/no-such-page/'],
];

function heroName(id: string): string {
  return fixture<{ hero: { name: string } }>(`pages/hero/${id}.json`).hero.name;
}

async function open(page: Page, path: string) {
  const response = await page.goto(path);
  expect(response?.status(), path).toBe(path === '/no-such-page/' ? 404 : 200);
  await waitForIslands(page);
}

test.describe('QA sweep: every template', () => {
  for (const [name, path] of TEMPLATES) {
    test(`${name}: axe, no overflow, no personal data`, async ({ page }) => {
      if (path === undefined) return test.skip(true, `no ${name} page in this data`);
      await open(page, path);
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      const sizes = await page.evaluate(() => ({ doc: document.documentElement.scrollWidth, view: window.innerWidth }));
      expect(sizes.doc, `${path} scrolls sideways`).toBeLessThanOrEqual(sizes.view);
      expect(await page.content()).not.toMatch(PERSONAL);
      await expectNoSeriousA11yViolations(page);
    });

    test(`${name}: keyboard only`, async ({ page }) => {
      if (path === undefined) return test.skip(true, `no ${name} page in this data`);
      await open(page, path);
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.locator('body').focus();
      // The first stop is the skip link, shown on focus, and it moves past the header.
      await page.keyboard.press('Tab');
      const skip = page.getByRole('link', { name: 'Skip to content' });
      await expect(skip).toBeFocused();
      await expect(skip).toBeInViewport();
      await page.keyboard.press('Enter');
      await expect(page).toHaveURL(/#main$/);

      // Every following stop is visible and shows a focus indicator.
      for (let i = 0; i < 20; i++) {
        await page.keyboard.press('Tab');
        const state = await page.evaluate(() => {
          const el = document.activeElement as HTMLElement | null;
          if (!el || el === document.body) return null;
          const style = getComputedStyle(el);
          const rect = el.getBoundingClientRect();
          return {
            label: `${el.tagName.toLowerCase()} ${el.textContent?.trim().slice(0, 40) ?? ''}`,
            ring: style.boxShadow !== 'none' || (style.outlineStyle !== 'none' && style.outlineColor !== 'rgba(0, 0, 0, 0)'),
            inView: rect.bottom > 0 && rect.top < window.innerHeight && rect.width > 0 && rect.height > 0,
          };
        });
        if (state === null) break; // tabbed out of the page
        expect(state.ring, `focus ring on ${state.label} (${path})`).toBe(true);
        expect(state.inView, `focused ${state.label} is on screen (${path})`).toBe(true);
      }
    });
  }

  // Regressions from the phase 6 QA pass, pinned at phone width so the desktop CI run sees them:
  // tables without links or sort buttons were not keyboard-scrollable (axe
  // scrollable-region-focusable on compare and head-to-head), and the glossary was 17 px too wide.
  test('at 375 px, overflowing tables scroll by keyboard and the glossary fits', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    const pair = first('h2h');
    for (const path of [`/compare/?a=${twoPlayers[0]}&b=${twoPlayers[1]}&min=1`, pair && `/h2h/${pair}/`, '/glossary/']) {
      if (!path) continue;
      await open(page, path);
      const sizes = await page.evaluate(() => ({ doc: document.documentElement.scrollWidth, view: window.innerWidth }));
      expect(sizes.doc, `${path} scrolls sideways`).toBeLessThanOrEqual(sizes.view);
      await expectNoSeriousA11yViolations(page);
    }
  });

  test('the 404 page leads back into the site', async ({ page }) => {
    await open(page, '/no-such-page/');
    await expect(page.getByRole('heading', { level: 1, name: 'Page not found' })).toBeVisible();
    await expect(page.getByRole('navigation', { name: 'Main' })).toBeVisible();
    await page.getByRole('main').getByRole('link', { name: 'Matches' }).click();
    await expect(page).toHaveURL(/\/matches\/$/);
  });

  test('no exported data file carries personal data from Steam', () => {
    const offenders: string[] = [];
    const walk = (dir: string) => {
      for (const name of readdirSync(dir)) {
        const path = join(dir, name);
        if (statSync(path).isDirectory()) walk(path);
        else if (name.endsWith('.json') && PERSONAL.test(readFileSync(path, 'utf-8'))) offenders.push(path);
      }
    };
    walk(FIXTURE_DIR);
    expect(offenders).toEqual([]);
  });

  test('home and player payloads name players only by handle, Steam name or account id', () => {
    const sources = new Set(['curated', 'steam', 'account_id']);
    const refs: { name_source?: string }[] = [];
    const collect = (v: unknown) => {
      if (Array.isArray(v)) v.forEach(collect);
      else if (v && typeof v === 'object') {
        const o = v as Record<string, unknown>;
        if ('account_id' in o && 'name_source' in o) refs.push(o as { name_source?: string });
        Object.values(o).forEach(collect);
      }
    };
    collect(home);
    if (twoPlayers[0]) collect(fixture<object>(`pages/player/${twoPlayers[0]}.json`));
    expect(refs.length).toBeGreaterThan(0);
    for (const ref of refs) expect(sources.has(ref.name_source ?? '')).toBe(true);
  });
});
