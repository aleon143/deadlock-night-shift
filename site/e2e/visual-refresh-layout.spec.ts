/**
 * Layout regressions from the final visual-refresh review (docs/reviews/visual-refresh-r1.md):
 * phone tables keep their stats reachable, match headers keep a readable title, bars keep their
 * scale under a filter, and the home panel's text stays on its scrim and keeps a focus ring.
 */
import { expect, test } from '@playwright/test';
import { REASON_LABELS, STAGE_LABELS } from '../src/lib/matches-list';
import { fixture, fixtureIds, waitForIslands } from './journey-utils';

test.describe('teams list on phones (r1 finding 1)', () => {
  for (const width of [375, 430]) {
    test(`at ${width} px the sticky team column leaves the Games column reachable`, async ({ page }) => {
      await page.setViewportSize({ width, height: 800 });
      await page.goto('/teams/');
      await waitForIslands(page);
      const table = page.getByRole('table', { name: 'Teams' });
      // The worst case in the full export (a long name with a logo, an alias and the low-sample
      // badge): written into the first row, since the fixture has no such team.
      await table.locator('tbody tr').first().evaluate((tr) => {
        const first = tr.querySelector('.first');
        const link = first?.querySelector('a.entity');
        if (!first || !link) throw new Error('first row has no linked name');
        link.textContent = 'WORK IN PROGRESS';
        let sub = first.querySelector('.sub');
        if (!sub) {
          sub = document.createElement('span');
          sub.className = 'sub';
          link.after(sub);
        }
        sub.textContent = 'aka Work In Progress Esports';
      });
      const sticky = table.locator('tbody tr').first().locator('th.sticky-col');
      const stickyBox = await sticky.boundingBox();
      // At most 45vw of content plus the cell's inline padding (2 × --space-3).
      expect(stickyBox?.width ?? 999, 'sticky column width').toBeLessThanOrEqual(width * 0.45 + 24 + 1);

      // Names that fit in 45vw are never cut: the table must not squeeze the column below them.
      // A name wider than the space left beside the logo (45vw minus 24 px logo and 8 px gap)
      // is cut on purpose, with its full text in the title (e.g. "WORK IN PROGRESS" at 375 px).
      const cut = await table.locator('tbody tr:not(:first-child) th.sticky-col a.entity').evaluateAll((links, avail) => {
        const natural = (a: Element) => {
          const range = document.createRange();
          range.selectNodeContents(a);
          return range.getBoundingClientRect().width;
        };
        return links.filter((a) => natural(a) <= avail && a.scrollWidth > a.clientWidth + 1).map((a) => a.textContent);
      }, width * 0.45 - 24 - 8);
      expect(cut).toEqual([]);

      const games = table.getByRole('columnheader', { name: /Games/ }).first();
      await games.evaluate((el) => el.scrollIntoView({ inline: 'end', block: 'nearest' }));
      const gamesBox = await games.boundingBox();
      const headSticky = await table.locator('thead th.sticky-col').boundingBox();
      if (!gamesBox || !headSticky) throw new Error('Games or sticky header has no box');
      // Fully to the right of the sticky column and inside the viewport.
      expect(gamesBox.x).toBeGreaterThanOrEqual(headSticky.x + headSticky.width - 1);
      expect(gamesBox.x + gamesBox.width).toBeLessThanOrEqual(width);
    });
  }
});

test('heroes list at 375 px: the sticky column is not squeezed below a hero name', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto('/heroes/');
  await waitForIslands(page);
  const table = page.getByRole('table', { name: 'Heroes' });
  await expect(table.locator('tbody tr').first()).toBeVisible();
  const cut = await table.locator('tbody th.sticky-col a.entity').evaluateAll((links) =>
    links.filter((a) => a.scrollWidth > a.clientWidth + 1).map((a) => a.textContent),
  );
  expect(cut).toEqual([]);
});

/**
 * The matches whose header is hardest on the title column, ranked from the strings the header
 * displays (src/pages/match/[id].astro): the title (team names as rendered), and every meta part
 * (stage, region, patch label). Internal keys (series_id, game_key) are not shown, so they do not
 * count. With a full export (about 550 matches) checking every page times out, so the top 3 by
 * title length and the top 3 by meta length are checked (de-duplicated, at most `count`), plus the
 * match from Codex r1 (docs/reviews/visual-refresh-r1.md) when the data has it.
 */
interface MatchHeaderShape {
  header: {
    match_id: number | string;
    event?: { name?: string } | null;
    stage?: keyof typeof STAGE_LABELS | null;
    region?: string | null;
    patch: { value: { label: string } | null; unavailable_reason?: keyof typeof REASON_LABELS };
  };
  sides: { side: string; team?: { name?: string } | null }[];
}
const R1_MATCH = '40943703';
function widestHeaderMatches(count: number): string[] {
  const shape = (id: string) => {
    const m = fixture<MatchHeaderShape>(`pages/match/${id}.json`);
    const h = m.header;
    const name = (side: string) => m.sides.find((s) => s.side === side)?.team?.name;
    const title = name('amber') && name('sapphire') ? `${name('amber')} vs ${name('sapphire')}` : `Match ${h.match_id}`;
    const patch = h.patch.value !== null ? h.patch.value.label : REASON_LABELS[h.patch.unavailable_reason ?? 'not_recorded'];
    const meta = [h.stage === null || h.stage === undefined ? 'Ungrouped' : STAGE_LABELS[h.stage], h.region, patch];
    return { id, title: title.length, meta: meta.reduce((n, p) => n + (p?.length ?? 0), 0) };
  };
  const ids = fixtureIds('match');
  const rows = ids.map(shape);
  // Ties (many matches share a patch label) fall to the other dimension, then to the id.
  const top = (key: 'title' | 'meta') => {
    const other = key === 'title' ? 'meta' : 'title';
    return [...rows].sort((a, b) => b[key] - a[key] || b[other] - a[other] || a.id.localeCompare(b.id)).slice(0, 3).map((r) => r.id);
  };
  const worst = [...new Set([...top('title'), ...top('meta')])].slice(0, count);
  return ids.includes(R1_MATCH) && !worst.includes(R1_MATCH) ? [...worst, R1_MATCH] : worst;
}

test.describe('match header title (r1 finding 2)', () => {
  for (const width of [1024, 1280, 1440]) {
    test(`at ${width} px the widest match headers keep a readable title`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      const ids = widestHeaderMatches(5);
      expect(ids.length).toBeGreaterThan(0);
      for (const id of ids) {
        await page.goto(`/match/${id}/`);
        const h1 = page.getByRole('heading', { level: 1 });
        await expect(h1).toBeVisible();
        // The column offered to the title (the h1 itself shrinks to a short title's width).
        const size = await h1.evaluate((el) => {
          const range = document.createRange();
          range.selectNodeContents(el);
          const lines = new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size;
          return { width: el.closest('.lead')?.getBoundingClientRect().width ?? 0, lines };
        });
        expect(size.width, `${id}: title column width`).toBeGreaterThanOrEqual(300);
        // Not wrapped word by word: at most two lines.
        expect(size.lines, `${id}: h1 lines`).toBeLessThanOrEqual(2);
      }
    });
  }
});

test('a scrolling table keeps focused cells clear of its sticky header row (QA-full)', async ({ page }) => {
  // The browser's focus scroll honours scroll-padding, so the scroller must reserve the height of
  // the sticky header row; otherwise a Tab stop in a tall table lands under it (series rosters).
  // The painted result is covered by the full-data QA sweep ("series: keyboard only" at 375 px).
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto('/players/?min=1');
  await waitForIslands(page);
  const scroller = page.getByRole('region', { name: /Players, scrollable/ });
  await expect(scroller.locator('tbody tr').first()).toBeVisible();
  const sizes = await scroller.evaluate((el) => ({
    padding: parseFloat(getComputedStyle(el).scrollPaddingTop) || 0,
    head: el.querySelector('thead')?.getBoundingClientRect().height ?? 0,
  }));
  expect(sizes.head).toBeGreaterThan(0);
  expect(sizes.padding, 'scroll-padding-top covers the header row').toBeGreaterThanOrEqual(sizes.head);
});

test.describe('heroes bars keep their scale under a filter (r1 finding 5)', () => {
  /** Per hero: the pick-rate value as shown (fraction) and its bar width (percent). */
  async function pickRateBars(page: import('@playwright/test').Page) {
    const table = page.getByRole('table', { name: 'Heroes' });
    await expect(table.locator('tbody tr').first()).toBeVisible();
    return table.evaluate((t) => {
      const heads = [...t.querySelectorAll('thead th')].map((th) => th.textContent?.trim() ?? '');
      const col = heads.findIndex((h) => h.startsWith('Pick rate'));
      return [...t.querySelectorAll('tbody tr')].map((tr) => {
        const cell = tr.children[col] as HTMLElement;
        const bar = cell.querySelector('.bar') as HTMLElement | null;
        const value = parseFloat((cell.textContent ?? '').replace(/[^\d.]/g, ' ').trim().split(/\s+/)[0] ?? 'NaN') / 100;
        return { value, width: parseFloat(bar?.style.getPropertyValue('--w') ?? 'NaN') };
      });
    });
  }

  test('a side filter draws pick-rate bars against the unfiltered maximum', async ({ page }) => {
    await page.goto('/heroes/');
    await waitForIslands(page);
    const before = await pickRateBars(page);
    const max = Math.max(...before.map((r) => r.value));
    expect(max).toBeGreaterThan(0);

    await page.goto('/heroes/?side=amber');
    await waitForIslands(page);
    await expect(page.getByText('Recomputing heroes for this scope')).toHaveCount(0);
    const after = await pickRateBars(page);
    expect(after.length).toBeGreaterThan(0);
    // The scoped data differ, so a rescaled table would stretch its top value to 100 %.
    expect(after.map((r) => r.value)).not.toEqual(before.map((r) => r.value));
    for (const r of after) {
      // Shown values are rounded to 0.1 %: allow a point of slack.
      expect(Math.abs(r.width - Math.min(100, (r.value / max) * 100))).toBeLessThan(1);
    }
  });
});

test.describe('home event panel (r1 findings 7 and 8)', () => {
  for (const width of [375, 768, 1280]) {
    test(`at ${width} px the text stays inside the scrim's text zone`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto('/');
      const panel = page.getByTestId('latest-event');
      test.skip((await panel.count()) === 0 || !(await panel.evaluate((el) => el.classList.contains('has-art'))), 'no panel art');
      const m = await panel.evaluate((el) => {
        // The scrim's second stop is where it starts to fade: "color-mix(…) 0%, color-mix(…) 64%, …".
        const gradient = getComputedStyle(el, '::before').backgroundImage;
        const stops = [...gradient.matchAll(/\)\s+(\d+(?:\.\d+)?)%/g)].map((s) => Number(s[1]));
        const box = el.getBoundingClientRect();
        const body = el.querySelector('.body')?.getBoundingClientRect();
        return { gradient, fade: stops[1] ?? NaN, left: box.left, width: box.width, right: body?.right ?? NaN };
      });
      expect(m.fade, `fade stop in ${m.gradient}`).not.toBeNaN();
      expect(m.right).toBeLessThanOrEqual(m.left + (m.width * m.fade) / 100 + 1);
    });
  }

  test('the event link shows a focus outline in forced-colors mode', async ({ page }) => {
    await page.emulateMedia({ forcedColors: 'active' });
    await page.goto('/');
    const link = page.getByTestId('latest-event').getByRole('heading', { level: 2 }).getByRole('link');
    test.skip((await link.count()) === 0, 'no latest event panel');
    await link.focus();
    await page.keyboard.press('Shift+Tab');
    await page.keyboard.press('Tab');
    await expect(link).toBeFocused();
    const outline = await link.evaluate((el) => {
      const s = getComputedStyle(el);
      return { style: s.outlineStyle, width: parseFloat(s.outlineWidth) };
    });
    expect(outline.style).not.toBe('none');
    expect(outline.width).toBeGreaterThanOrEqual(2);
  });
});
