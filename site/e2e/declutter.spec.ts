import { expect, test, type Page } from '@playwright/test';
import type { PageHome, PageMatch } from '../src/lib/contracts.gen';
import { expectNoSeriousA11yViolations, fixture, fixtureIds, waitForIslands } from './journey-utils';

// Declutter: long team lists show their latest items, the rest sits behind a disclosure.
interface TeamFile {
  series: unknown[];
}
const teams = fixtureIds('team').map((id) => ({ id, n: fixture<TeamFile>(`pages/team/${id}.json`).series.length }));
const longest = teams.reduce((a, b) => (b.n > a.n ? b : a));
const short = teams.find((t) => t.n <= 6 && t.n > 0);
const hasLong = longest.n > 6;

test.describe('declutter: team page', () => {
  test('team: shows the 6 latest series and the rest behind "Show all N series"', async ({ page }) => {
    await page.goto(`/team/${longest.id}/`);
    const section = page.locator('section[aria-labelledby="h-series"]');
    await expect(section.locator('> ul.series-list > li')).toHaveCount(Math.min(6, longest.n));
    test.skip(!hasLong, `fixture has no team with more than 6 series (max ${longest.n})`);
    const details = section.locator('details');
    await expect(details.locator('summary')).toHaveText(`Show all ${longest.n} series`);
    await expect(details).not.toHaveAttribute('open', '');
    await details.locator('summary').click();
    await expect(details.locator('li.series')).toHaveCount(longest.n - 6);
    await expect(section.locator('li.series')).toHaveCount(longest.n);
  });

  test('team: a team with at most 6 series has no disclosure', async ({ page }) => {
    test.skip(!short, 'no fixture team with 1 to 6 series');
    if (!short) return;
    await page.goto(`/team/${short.id}/`);
    await expect(page.locator('section[aria-labelledby="h-series"] details')).toHaveCount(0);
    await expect(page.locator('section[aria-labelledby="h-series"] li.series')).toHaveCount(short.n);
  });

  test('team: by patch shows the latest 5 patches', async ({ page }) => {
    // The full table is always in the DOM (visible, or inside the closed disclosure).
    let total = 0;
    let withMore: string | null = null;
    for (const t of teams) {
      await page.goto(`/team/${t.id}/`);
      await expect(page.locator('#by-patch-scroll')).toHaveCount(1); // the full table is always present
      total = await page.locator('#by-patch-scroll tbody tr').count();
      if (total > 5) {
        withMore = t.id;
        break;
      }
    }
    if (withMore === null) {
      // No fixture team has more than 5 patches: one table, no disclosure.
      await page.goto(`/team/${longest.id}/`);
      await expect(page.locator('section[aria-labelledby="h-by-patch"] details')).toHaveCount(0);
      await expect(page.locator('#by-patch-recent-scroll')).toHaveCount(0);
      test.skip(true, 'fixture has no team with more than 5 patches');
      return;
    }
    const section = page.locator('section[aria-labelledby="h-by-patch"]');
    await expect(section.locator('#by-patch-recent-scroll tbody tr')).toHaveCount(5);
    await expect(section.locator('summary')).toHaveText(`Show all ${total} patches`);
    await expect(section.locator('details #by-patch-scroll tbody tr')).toHaveCount(total);
  });

  test('team: roster history starts collapsed', async ({ page }) => {
    await page.goto(`/team/${longest.id}/`);
    const details = page.locator('section[aria-labelledby="h-history"] details');
    await expect(details).toHaveCount(1);
    await expect(details).not.toHaveAttribute('open', '');
    await expect(details.locator('summary')).toHaveText('Show roster history');
    await expect(details.locator('ul.timeline')).toBeAttached();
  });
});

// The committed fixture has no team with more than 6 series or 5 patches, so the long-list
// disclosures are exercised through gallery samples (10 series, 8 patch rows, the last unknown).
test.describe('declutter: long-list sections (gallery samples)', () => {
  const sampleIds = Array.from({ length: 10 }, (_, i) => `sample-series-${String(i + 1).padStart(2, '0')}`);

  test('team series: 6 visible in order, the rest behind "Show all 10 series"', async ({ page }) => {
    await page.goto('/dev/components/');
    const root = page.locator('#team-series-sample');
    const visible = root.locator('> ul.series-list > li.series');
    await expect(visible).toHaveCount(6);
    expect(await visible.evaluateAll((els) => els.map((e) => e.getAttribute('data-series')))).toEqual(sampleIds.slice(0, 6));
    const details = root.locator('details');
    await expect(details.locator('summary')).toHaveText('Show all 10 series');
    await expect(details).not.toHaveAttribute('open', '');
    await details.locator('summary').click();
    const all = root.locator('li.series');
    await expect(all).toHaveCount(10);
    expect(await all.evaluateAll((els) => els.map((e) => e.getAttribute('data-series')))).toEqual(sampleIds);
  });

  test('patch trend: the last 5 known patches, the full table behind "Show all 8 patches"', async ({ page }) => {
    await page.goto('/dev/components/');
    const root = page.locator('#patch-trend-sample');
    const recent = root.locator('#by-patch-recent-scroll tbody tr');
    await expect(recent).toHaveCount(5);
    const firstCells = async (rows: typeof recent) => rows.evaluateAll((els) => els.map((e) => e.querySelector('th, td')?.textContent?.trim()));
    expect(await firstCells(recent)).toEqual([7, 6, 5, 4, 3].map((n) => expect.stringContaining(`Sample patch ${n}`)));
    const details = root.locator('details');
    await expect(details.locator('summary')).toHaveText('Show all 8 patches');
    await expect(details).not.toHaveAttribute('open', '');
    await details.locator('summary').click();
    await expect(details.locator('#by-patch-scroll tbody tr')).toHaveCount(8);
  });

  test('patch trend: no method note under the tables', async ({ page }) => {
    await page.goto('/dev/components/');
    const root = page.locator('#patch-trend-sample');
    await expect(root.locator('#by-patch-recent-scroll')).toBeAttached();
    await expect(root.locator('.dt-note')).toHaveCount(0);
  });
});

test('gallery: disclosure opens with the keyboard', async ({ page }) => {
  await page.goto('/dev/components/');
  const summary = page.locator('#disclosure-sample summary');
  await summary.focus();
  await page.keyboard.press('Enter');
  await expect(page.locator('#disclosure-sample details')).toHaveAttribute('open', '');
});

test.describe('declutter: hero and match', () => {
  const heroId = fixtureIds('hero')[0];

  test('hero: each trend leads with its chart; the table is behind "Show the table by <unit>"', async ({ page }) => {
    await page.goto(`/hero/${heroId}/`);
    for (const [id, unit] of [
      ['h-patch', 'patch'],
      ['h-event', 'event'],
    ]) {
      const section = page.locator(`section[aria-labelledby="${id}"]`);
      const tags = await section.evaluate((el) => [...el.children].map((c) => c.tagName));
      expect(tags.indexOf('DETAILS'), 'disclosure after heading and chart').toBeGreaterThan(1);
      expect(tags.filter((t) => t === 'DETAILS')).toHaveLength(1);
      const details = section.locator('details');
      await expect(details).not.toHaveAttribute('open', '');
      await expect(details.locator('summary')).toHaveText(`Show the table by ${unit}`);
      const table = section.getByRole('table', { name: `Pick and win rate by ${unit}`, includeHidden: true });
      await expect(table).toBeAttached();
      await expect(table).toBeHidden();
      await details.locator('summary').click();
      await expect(table).toBeVisible();
    }
  });

  test('match: objectives start collapsed behind "Show all N objectives"', async ({ page }) => {
    const n = fixture<{ objectives: unknown[] }>('pages/match/40948993.json').objectives.length;
    await page.goto('/match/40948993/');
    const section = page.locator('section[aria-labelledby="objectives-title"]');
    if (n === 0) {
      await expect(section.locator('details')).toHaveCount(0);
      await expect(section.getByText('No objectives')).toBeVisible();
      return;
    }
    const details = section.locator('details');
    await expect(details).not.toHaveAttribute('open', '');
    await expect(details.locator('summary')).toHaveText(`Show all ${n} objectives`);
    const table = section.getByRole('table', { name: 'Objectives', includeHidden: true });
    await expect(table).toBeAttached();
    await expect(table).toBeHidden();
    await details.locator('summary').click();
    await expect(table).toBeVisible();
  });

  test('match: the opened objectives table is hydrated (sorting works)', async ({ page }) => {
    const n = fixture<{ objectives: unknown[] }>('pages/match/40948993.json').objectives.length;
    test.skip(n === 0, 'fixture match has no objectives');
    await page.goto('/match/40948993/');
    const section = page.locator('section[aria-labelledby="objectives-title"]');
    await section.locator('summary').click();
    const header = section.getByRole('columnheader', { name: /^Objective/ });
    await expect(header).toBeVisible();
    // The table hydrates once it is shown; a click before that does nothing, so retry it.
    await expect(async () => {
      await header.getByRole('button').click();
      await expect(header).toHaveAttribute('aria-sort', 'ascending', { timeout: 1000 });
    }).toPass({ timeout: 10_000 });
  });
});

// Home: one tile per stat, no low-sample note, quiet "won" lines.
interface HomeFile {
  top_performers: { metric_id: string; player: { account_id: number }; stat: { n: number; value: number | null } }[];
  hero_pick_leaders: { hero: { name: string }; pick_rate: { value: number | null } }[];
  latest_series: { series_id: string; winner: unknown; result_source: string }[];
}
const home = fixture<HomeFile>('pages/home.json');
const metricIds = [...new Set(home.top_performers.map((t) => t.metric_id))];

test.describe('declutter: home', () => {
  test('home: one tile per stat with up to 3 players', async ({ page }) => {
    await page.goto('/');
    const tiles = page.locator('section[aria-labelledby="top-title"] li.performer');
    await expect(tiles).toHaveCount(metricIds.length);
    for (let i = 0; i < metricIds.length; i++) {
      const tile = tiles.nth(i);
      expect(await tile.locator('a.entity').count()).toBeLessThanOrEqual(3);
      await expect(tile.locator('.value')).toHaveCount(1);
      await expect(tile.locator('.value')).toBeVisible();
    }
  });

  // Owner decision 2026-12-20: top performers cover one event, so a low-sample warning says nothing.
  test('home: top performers show no low-sample note or badges', async ({ page }) => {
    await page.goto('/');
    const section = page.locator('section[aria-labelledby="top-title"]');
    await expect(section.locator('[title^="Low sample"]')).toHaveCount(0);
    await expect(section.getByText(/Every player here has under/)).toHaveCount(0);
    await expect(section.getByText(/^\s*\d+ games?\s*$/).first()).toBeVisible();
  });

  // Owner 2026-12-21: "clean up the randomly scattered metadata". Each fact shows once.
  const TIDY = [
    '/', '/players/', '/teams/', '/heroes/', '/matches/', '/events/', '/leaderboards/', '/event/ns-week-04/', '/team/cloud9/',
    '/series/ns-week-04-eu-finals/',
    `/player/${fixtureIds('player')[0]}/`, `/hero/${fixtureIds('hero')[0]}/`, `/match/${fixtureIds('match')[0]}/`,
  ];
  for (const path of TIDY) {
    test(`no repeated sample or interval text on ${path}`, async ({ page }) => {
      await page.goto(path);
      await waitForIslands(page);
      const main = page.locator('main');
      await expect(main.locator('h1')).toHaveCount(1);
      // A repeated id gives a section another section's name for screen readers.
      const ids = await page.locator('[id]').evaluateAll((els) => els.filter((e) => !e.closest('svg')).map((e) => e.id));
      expect(ids.filter((id, i) => ids.indexOf(id) !== i)).toEqual([]);
      await expect(main.getByText(/\bCI \d|\bn ?= ?\d/)).toHaveCount(0);
      // A single-page table does not count its own rows, and an unfiltered one does not say "N of N".
      await expect(main.getByText(/^\s*(\d+) of \1 rows/)).toHaveCount(0);
      for (const text of await main.locator('.pager').allInnerTexts()) expect(text).toContain('Next');
    });
  }

  // The strip only draws two or more games, so a one-game series needs its link in the header.
  test('a match always links its series and says which game it was', async ({ page }) => {
    const matches = fixtureIds('match').map((id) => fixture<PageMatch>(`pages/match/${id}.json`)).filter((m) => m.header.series_id !== null);
    const single = matches.find((m) => m.series_strip.length === 1);
    const several = matches.find((m) => m.series_strip.length > 1);
    if (!single || !several) throw new Error('fixture needs a one-game and a longer series');
    for (const m of [single, several]) {
      await page.goto(`/match/${m.header.match_id}/`);
      const main = page.locator('main');
      await expect(main.locator(`a[href$="/series/${m.header.series_id}/"]`)).toHaveCount(1);
      await expect(page.getByTestId('series-game')).toHaveCount(m === single ? 1 : 0);
      await expect(main.getByText(`Game ${m.header.game_number}`, { exact: true }).first()).toBeVisible();
    }
  });

  test('home: a runner-up says its own sample when it is not the leader\'s', async ({ page }) => {
    const performers = fixture<PageHome>('pages/home.json').top_performers;
    const leaders = new Map<string, number>();
    const differing = performers.filter((t) => {
      if (!leaders.has(t.metric_id)) leaders.set(t.metric_id, t.stat.n);
      return leaders.get(t.metric_id) !== t.stat.n;
    });
    await page.goto('/');
    await expect(page.locator('.runner-n')).toHaveText(differing.map((t) => `from ${t.stat.n} ${t.stat.n === 1 ? 'game' : 'games'}`));
  });

  test('comparisons keep the interval and the sample', async ({ page }) => {
    await page.goto('/h2h/cloud9--lil-troops/');
    await waitForIslands(page);
    await expect(page.locator('main').getByText(/CI \d+–\d+% · n = \d+/).first()).toBeVisible();
  });

  test('result cards: "X won" is visually hidden for counted winners but stays in the accessibility tree', async ({ page }) => {
    await page.goto('/');
    const section = page.locator('section[aria-labelledby="latest-title"]');
    for (const s of home.latest_series) {
      const result = section.locator(`li.series[data-series="${s.series_id}"] .result`);
      if (s.winner && s.result_source !== 'none') {
        await expect(result).toHaveClass(/visually-hidden/);
        await expect(result).toHaveText(/ won$/);
        await expect(result).toBeAttached();
      } else {
        await expect(result).not.toHaveClass(/visually-hidden/);
        await expect(result).toBeVisible();
      }
    }
  });

  test('home: top performer tiles do not overflow at 375px', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 800 });
    await page.goto('/');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  });
});

// Closed disclosures are skipped by waitForIslands, so axe never sees their content; open them all first.
test.describe('declutter: axe with every disclosure open', () => {
  const open = async (page: Page) => {
    await page.evaluate(() => document.querySelectorAll('details').forEach((d) => d.setAttribute('open', '')));
    await waitForIslands(page);
  };
  for (const [name, path] of [
    ['team', `/team/${longest.id}/`],
    ['hero', `/hero/${fixtureIds('hero')[0]}/`],
    ['match', '/match/40948993/'],
  ] as const) {
    test(`${name}: no serious axe violations with all details open`, async ({ page }) => {
      await page.goto(path);
      await waitForIslands(page);
      await open(page);
      await expectNoSeriousA11yViolations(page);
    });
  }
});

// Vibrancy: logos, hero colours and ranks reuse the site's own assets.
interface HomeLogoFile {
  latest_series: { series_id: string; team_a: { name: string; logo: string | null }; team_b: { name: string; logo: string | null } }[];
}
test.describe('vibrancy', () => {
  test('vibrancy: result cards show team logos', async ({ page }) => {
    const home = fixture<HomeLogoFile>('pages/home.json');
    await page.goto('/');
    let withLogo = 0;
    for (const s of home.latest_series) {
      const card = page.locator(`section[aria-labelledby="latest-title"] li.series[data-series="${s.series_id}"]`);
      for (const team of [s.team_a, s.team_b]) {
        const cell = card.locator('.team-cell').filter({ has: page.getByRole('link', { name: team.name, exact: true }) });
        const imgs = cell.locator('img[alt=""]');
        if (team.logo) {
          withLogo += 1;
          await expect(cell).toHaveCount(1);
          await expect(imgs).toHaveCount(1);
        } else {
          await expect(cell).toHaveCount(1);
          await expect(imgs).toHaveCount(0);
        }
      }
    }
    expect(withLogo).toBeGreaterThan(0);
  });

  test('vibrancy: hero pick leaders carry hero colours', async ({ page }) => {
    await page.goto('/');
    const table = page.locator('#hero-leaders-scroll table');
    await waitForIslands(page);
    const rows = table.locator('tbody tr');
    const n = await rows.count();
    expect(n).toBeGreaterThan(0);
    for (let i = 0; i < n; i++) {
      const hue = await rows.nth(i).evaluate((el) => (el as HTMLElement).style.getPropertyValue('--row-hue'));
      expect(hue.trim()).not.toBe('');
    }
    const headers = await table.locator('thead th').allTextContents();
    const pickCol = headers.findIndex((h) => h.includes('Pick rate'));
    expect(pickCol).toBeGreaterThanOrEqual(0);
    const pickRates = new Map(home.hero_pick_leaders.map((h) => [h.hero.name, h.pick_rate.value ?? 0]));
    const maxPick = Math.max(...pickRates.values());
    for (let i = 0; i < n; i++) {
      const row = rows.nth(i);
      const rowHue = (await row.evaluate((el) => (el as HTMLElement).style.getPropertyValue('--row-hue'))).trim();
      const ring = (await row.locator('.portrait').first().evaluate((el) => (el as HTMLElement).style.getPropertyValue('--ring'))).trim();
      expect(ring).toBe(rowHue);
      const cell = row.locator('th, td').nth(pickCol);
      const bar = cell.locator('.bar.row-hue');
      await expect(bar).toHaveCount(1);
      await expect(row.locator('td .bar')).toHaveCount(1);
      const barHue = await bar.evaluate((el) => (el.closest('tr') as HTMLElement).style.getPropertyValue('--row-hue').trim());
      expect(barHue).toBe(rowHue);
      const heroName = (await row.locator('th, td').first().innerText()).trim().split('\n')[0]?.trim() ?? '';
      const value = pickRates.get(heroName);
      if (value !== undefined && maxPick > 0) {
        const w = Number.parseFloat((await bar.evaluate((el) => (el as HTMLElement).style.getPropertyValue('--w'))).replace('%', ''));
        expect(w).toBeCloseTo((value / maxPick) * 100, 1);
      }
    }
  });

  test('vibrancy: top performer tiles show ranks', async ({ page }) => {
    await page.goto('/');
    // Expected groups come from the fixture: per metric, rows in file order, capped at three.
    const groups = new Map<string, HomeFile['top_performers']>();
    for (const t of home.top_performers) {
      const g = groups.get(t.metric_id) ?? [];
      if (g.length < 3) g.push(t);
      groups.set(t.metric_id, g);
    }
    const tiles = page.locator('li.performer');
    await expect(tiles).toHaveCount(groups.size);
    for (const [metricId, rows] of groups) {
      const tile = page.locator(`li.performer[data-metric="${metricId}"]`);
      await expect(tile).toHaveCount(1);
      await expect(tile.locator('.performer-rank')).toHaveText(rows.map((_, i) => String(i + 1)));
      await expect(tile.locator('.performer-lead .performer-rank')).toHaveText('1');
      await expect(tile.locator('.performer-lead .visually-hidden')).toHaveText('Rank 1:');
      // The leader's value is its own element, with no rank digit glued on.
      const lead = rows[0];
      if (!lead) continue;
      const valueText = (await tile.locator('.performer-lead .stat-value').innerText()).trim();
      if (lead.stat.value !== null) {
        // Rendered with the metric's digits: the text must be exactly the fixture value rounded to them.
        expect(valueText).toMatch(/^\d{1,3}(,\d{3})*(\.\d+)?$/);
        const digits = valueText.includes('.') ? (valueText.split('.')[1] ?? '').length : 0;
        expect(valueText.replace(/,/g, '')).toBe(lead.stat.value.toFixed(digits));
      }
      const leadHref = await tile.locator('.performer-lead a.entity').getAttribute('href');
      expect(leadHref).toContain(`/player/${lead.player.account_id}/`);
      const runners = tile.locator('.runners > li');
      await expect(runners).toHaveCount(rows.length - 1);
      for (let r = 1; r < rows.length; r++) {
        const runner = rows[r];
        if (!runner) continue;
        const li = runners.nth(r - 1);
        await expect(li.locator('.performer-rank')).toHaveText(String(r + 1));
        await expect(li.locator('.runner-who > .performer-rank + .visually-hidden')).toHaveText(`Rank ${r + 1}:`);
        expect(await li.locator('a.entity').getAttribute('href')).toContain(`/player/${runner.player.account_id}/`);
      }
      const bg = await tile.locator('.performer-lead').evaluate((el) => getComputedStyle(el).backgroundColor);
      expect(bg).not.toBe('rgba(0, 0, 0, 0)');
      expect(bg).not.toBe('transparent');
    }
  });

  test('vibrancy: gallery series list shows logos only for teams that have one', async ({ page }) => {
    await page.goto('/dev/components');
    const cards = page.locator('ul[aria-label="Sample series"] > li');
    const n = await cards.count();
    expect(n).toBeGreaterThan(0);
    for (let i = 0; i < n; i++) {
      const card = cards.nth(i);
      const auskr = card.locator('.team-cell').filter({ has: page.getByRole('link', { name: 'AUSKR', exact: true }) });
      const focus = card.locator('.team-cell').filter({ has: page.getByRole('link', { name: 'Team Focus', exact: true }) });
      await expect(auskr.locator('img[alt=""]')).toHaveCount(1);
      await expect(focus.locator('img')).toHaveCount(0);
    }
    await expect(page.getByTestId('ranked-tile').locator('.performer-lead')).toBeVisible();
  });

  test('vibrancy: no horizontal overflow at 375px', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 800 });
    await page.goto('/');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  });
});

test.describe('vibrancy: tiles, marks, hover', () => {
  test('vibrancy: hero stat tiles use the hero colour', async ({ page }) => {
    const id = fixtureIds('hero').find((i) => fixture<{ art?: { accent?: string } }>(`pages/hero/${i}.json`).art?.accent);
    test.skip(id === undefined, 'no fixture hero with art.accent');
    await page.goto(`/hero/${id}/`);
    const wrap = page.getByTestId('record-tiles');
    expect(await wrap.getAttribute('style')).toContain('--tile-hue');
    const tile = wrap.locator('.tile').first();
    const top = await tile.evaluate((el) => getComputedStyle(el).borderTopColor);
    const side = await tile.evaluate((el) => getComputedStyle(el).borderLeftColor);
    expect(top).not.toBe(side);
  });

  test('vibrancy: section headings carry the accent mark', async ({ page }) => {
    await page.goto('/');
    const headings = page.locator('main section > h2:not(.visually-hidden)');
    const n = await headings.count();
    expect(n).toBeGreaterThan(0);
    for (let i = 0; i < n; i++) {
      const m = await headings.nth(i).evaluate((el) => {
        const cs = getComputedStyle(el, '::before');
        return { content: cs.content, width: cs.width };
      });
      expect(m.content).not.toBe('none');
      expect(parseFloat(m.width)).toBeGreaterThan(0);
    }
    const foot = await page.locator('footer h2, footer h3').evaluateAll((els) =>
      els.map((el) => getComputedStyle(el, '::before').content),
    );
    for (const c of foot) expect(c === 'none' || c === 'normal').toBe(true);
    // Card titles (ChartFrame etc.) are not section headings and carry no mark.
    await page.goto('/team/cloud9/');
    const cardTitles = page.locator('.card :is(h2, h3)');
    expect(await cardTitles.count()).toBeGreaterThan(0);
    const cardMarks = await cardTitles.evaluateAll((els) => els.map((el) => getComputedStyle(el, '::before').content));
    for (const c of cardMarks) expect(c).toBe('none');
    // The match page "Series" strip heading sits in its own head row and still gets the mark.
    await page.goto('/dev/components/');
    const strip = page.locator('.strip-head > h2').first();
    await expect(strip).toBeAttached();
    expect(await strip.evaluate((el) => getComputedStyle(el, '::before').content)).not.toBe('none');
  });

  test('vibrancy: the page header title block is not styled as a ranked tile', async ({ page }) => {
    await page.goto('/team/cloud9/');
    const lead = page.locator('.page-header .lead');
    await expect(lead).toBeVisible();
    const cs = await lead.evaluate((el) => {
      const c = getComputedStyle(el);
      return { dir: c.flexDirection, bg: c.backgroundColor };
    });
    expect(cs.dir).toBe('row');
    expect(['rgba(0, 0, 0, 0)', 'transparent']).toContain(cs.bg);
  });

  test('vibrancy: hovering a result card adds a glow and keeps the green and red edges', async ({ page }) => {
    await page.goto('/');
    const cards = page.locator('li.result-card[data-winner-side]');
    expect(await cards.count()).toBeGreaterThan(0);
    const card = cards.first();
    await card.scrollIntoViewIfNeeded();
    const side = await card.getAttribute('data-winner-side');
    const shadow = () => card.evaluate((el) => getComputedStyle(el).boxShadow);
    const before = await shadow();
    const canHover = await page.evaluate(() => matchMedia('(hover: hover)').matches);
    await card.hover({ position: { x: 4, y: 4 } });
    if (canHover) await expect.poll(shadow).not.toBe(before);
    else {
      await page.waitForTimeout(400);
      expect(await shadow()).toBe(before);
    }
    // Computed form: "<colour> 4px 0px 0px 0px inset" (left edge) and "<colour> -4px 0px 0px 0px inset" (right).
    for (const edge of [/(^|\s)4px 0px 0px 0px inset/, /-4px 0px 0px 0px inset/]) {
      await expect.poll(shadow).toMatch(edge);
      expect(before).toMatch(edge);
    }
    // The winner's edge is green (--win) and the loser's red (--loss).
    const [win, loss] = await card.evaluate((el) => {
      const colours = ['--win', '--loss'].map((v) => {
        const probe = document.createElement('span');
        probe.style.color = `var(${v})`;
        el.appendChild(probe);
        const c = getComputedStyle(probe).color;
        probe.remove();
        return c;
      });
      return colours;
    });
    const s = await shadow();
    const leftEdge = s.match(/(rgba?\([^)]*\)) 4px 0px 0px 0px inset/)?.[1];
    const rightEdge = s.match(/(rgba?\([^)]*\)) -4px 0px 0px 0px inset/)?.[1];
    expect(leftEdge).toBe(side === 'a' ? win : loss);
    expect(rightEdge).toBe(side === 'a' ? loss : win);
  });

  test('vibrancy: hovering a linked card that is not opted in does not glow', async ({ page }) => {
    await page.goto('/');
    // A linked card that is not opted in (top performer tile) must not glow.
    const card = page.locator('li.performer.card:has(a)').first();
    await card.scrollIntoViewIfNeeded();
    const shadow = () => card.evaluate((el) => getComputedStyle(el).boxShadow);
    const before = await shadow();
    await card.hover({ position: { x: 4, y: 4 } });
    await page.waitForTimeout(400);
    expect(await shadow()).toBe(before);
  });

  test('vibrancy: gallery shows a hue-tinted tile and a hoverable card', async ({ page }) => {
    await page.goto('/dev/components');
    await expect(page.getByTestId('hue-tiles').locator('.tile')).toHaveCount(1);
    const card = page.getByTestId('hover-card');
    const before = await card.evaluate((el) => getComputedStyle(el).boxShadow);
    const canHover = await page.evaluate(() => matchMedia('(hover: hover)').matches);
    await card.hover({ position: { x: 4, y: 4 } });
    if (canHover) await expect.poll(() => card.evaluate((el) => getComputedStyle(el).boxShadow)).not.toBe(before);
    else {
      await page.waitForTimeout(400);
      expect(await card.evaluate((el) => getComputedStyle(el).boxShadow)).toBe(before);
    }
  });
});
