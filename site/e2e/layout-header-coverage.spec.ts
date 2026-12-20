import { expect, test, type Locator, type Page } from '@playwright/test';
import type { SourceNotes } from '../src/lib/contracts.gen';
import { mainNav } from '../src/components/about-nav';
import { fixture, waitForIslands } from './journey-utils';

// Codex phase 5 r1: the header must not overflow once Compare joined the nav
// (finding 7), and coverage's sticky first column must leave the source notes readable on a
// phone (finding 6).

for (const width of [1024, 1280]) {
  test(`header at ${width} px: no horizontal overflow, every nav link and the search visible`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto('/');
    await waitForIslands(page);
    const sizes = await page.evaluate(() => {
      const bar = document.querySelector('header.topbar .bar');
      return {
        doc: document.documentElement.scrollWidth,
        view: window.innerWidth,
        bar: bar ? bar.scrollWidth - bar.clientWidth : -1,
      };
    });
    expect(sizes.doc).toBeLessThanOrEqual(sizes.view);
    expect(sizes.bar).toBe(0);

    const header = page.getByRole('banner');
    const search = header.getByRole('combobox', { name: /Search players, teams/ });
    await expect(search).toBeVisible();
    await expect(search).toBeInViewport({ ratio: 1 });
    const box = await search.boundingBox();
    expect(box?.width ?? 0).toBeGreaterThanOrEqual(200);

    const nav = header.getByRole('navigation', { name: 'Main' });
    for (const item of mainNav(undefined)) {
      await expect(nav.getByRole('link', { name: item.label, exact: true })).toBeInViewport({ ratio: 1 });
    }
  });
}

/** Scroll `cell`'s table so the cell starts just right of the sticky first column; return that edge. */
async function revealBesideStickyColumn(table: Locator, cell: Locator): Promise<number> {
  return cell.evaluate((el, tableEl) => {
    const scroller = tableEl.closest('.scroll') as HTMLElement;
    const sticky = tableEl.querySelector('tbody .sticky-col') as HTMLElement;
    const edge = sticky.getBoundingClientRect().right;
    scroller.scrollLeft += el.getBoundingClientRect().left - edge;
    return sticky.getBoundingClientRect().right;
  }, await table.elementHandle());
}

/** True when the point just inside `target`'s left edge hits it, not the sticky column. */
async function hitsAt(page: Page, target: Locator, x: number): Promise<boolean> {
  const box = await target.boundingBox();
  if (!box) return false;
  return target.evaluate((el, [px, py]) => {
    const hit = document.elementFromPoint(px as number, py as number);
    return hit !== null && (el === hit || el.contains(hit));
  }, [Math.max(x, box.x) + 6, box.y + box.height / 2]);
}

test('coverage source notes stay readable at 375 px', async ({ page }) => {
  const notes = fixture<SourceNotes>('pages/source_notes.json').notes;
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto('/coverage/');
  await waitForIslands(page);
  const table = page.getByRole('table', { name: 'Matches where dlns-stats differs' });
  await table.scrollIntoViewIfNeeded();
  await expect(table.locator('tbody tr')).toHaveCount(notes.length);

  // The sticky column is the match id alone: well under half of the phone's width.
  const sticky = table.locator('tbody .sticky-col').first();
  const stickyBox = await sticky.boundingBox();
  expect(stickyBox?.width ?? 999).toBeLessThan(375 / 2);
  await expect(sticky).toHaveText(/^\s*Match \d+\s*$/);

  for (const n of notes) {
    const row = table.locator('tbody tr').filter({ has: page.getByRole('link', { name: `Match ${n.match_id} on dlns-stats` }) });
    const link = row.getByRole('link', { name: `Match ${n.match_id} on dlns-stats` });
    const edge = await revealBesideStickyColumn(table, link);
    await expect(link).toBeVisible();
    expect(await hitsAt(page, link, edge), `source link of ${n.match_id} is covered`).toBe(true);

    const noteCell = row.getByRole('cell', { name: n.note });
    const noteEdge = await revealBesideStickyColumn(table, noteCell);
    await expect(noteCell).toBeVisible();
    expect(await hitsAt(page, noteCell, noteEdge), `note of ${n.match_id} is covered`).toBe(true);
  }
});

test.describe('fragment navigation clears the header once (Codex phase 5 r2)', () => {
  for (const size of [
    { width: 1280, height: 400 },
    { width: 375, height: 500 },
  ]) {
    test(`/glossary/#win_rate heading is in view at ${size.width}×${size.height}`, async ({ page }) => {
      await page.setViewportSize(size);
      await page.goto('/glossary/#win_rate');
      const heading = page.locator('#win_rate-name');
      await expect(heading).toBeInViewport();
      const box = await heading.boundingBox();
      // Below the sticky header (desktop) but not pushed far down by a doubled offset.
      expect(box?.y ?? 999).toBeLessThan(size.width > 640 ? 180 : 80);
    });
  }
});

test.describe('compact page header with hero art (visual refresh 4)', () => {
  test('list pages show dimmed lazy art in a short header; pages without art keep the beam', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    for (const path of ['/heroes/', '/events/', '/players/']) {
      await page.goto(path);
      const header = page.locator('main header.page-header');
      const art = header.locator('img.bg');
      await expect(art, `${path} has header art`).toHaveCount(1);
      await expect(art).toHaveAttribute('loading', 'lazy');
      await expect(art).toHaveAttribute('fetchpriority', 'low');
      expect((await header.boundingBox())?.height ?? 999, `${path} header height`).toBeLessThanOrEqual(130);
    }
    await page.goto('/glossary/');
    const plain = page.locator('main header.page-header');
    await expect(plain.locator('img.bg')).toHaveCount(0);
    await expect(plain.locator('.beam')).toHaveCount(1);
  });

  test('the home page keeps the tall header', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/');
    const header = page.locator('main header.page-header');
    await expect(header).not.toHaveClass(/compact/);
    await expect(header.locator('img.bg')).toHaveCount(0);
  });
});

test.describe('compact page header with Moon over the city', () => {
  test('at 1280 the moon city shows, no hero head floats, and the header stays short', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/heroes/');
    const header = page.locator('main header.page-header');
    await expect(header.locator('img.card')).toHaveCount(0);
    const city = header.locator('.moon-city');
    await expect(city).toHaveCount(1);
    await expect(city).toHaveAttribute('aria-hidden', 'true');
    await expect(city.locator('svg.sky')).toBeVisible();
    expect((await header.boundingBox())?.height ?? 999).toBeLessThanOrEqual(130);
  });

  for (const path of ['/heroes/', '/matches/', '/teams/']) {
    test(`at 1024 the moon city box stays clear of the text box, meta line included (${path})`, async ({ page }) => {
      await page.setViewportSize({ width: 1024, height: 800 });
      await page.goto(path);
      const header = page.locator('main header.page-header');
      const city = await header.locator('.moon-city').boundingBox();
      const innerBox = await header.locator('.inner').boundingBox();
      const padRight = await header.locator('.inner').evaluate((el) => parseFloat(getComputedStyle(el).paddingRight));
      const inner = innerBox ? { ...innerBox, width: innerBox.width - padRight } : null;
      const parts = await Promise.all(['h1', '.subtitle', '.meta'].map(async (sel) => (await header.locator(sel).count()) > 0 ? header.locator(sel).first().boundingBox() : null));
      if (!city || !inner) throw new Error('missing box');
      for (const box of [inner, ...parts]) {
        if (box) expect(box.x + box.width, 'text box ends before the moon city').toBeLessThanOrEqual(city.x + 1);
      }
    });
  }

  test('at 375 the moon city is hidden', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 800 });
    await page.goto('/heroes/');
    await expect(page.locator('main header.page-header .moon-city')).toBeHidden();
  });
});
