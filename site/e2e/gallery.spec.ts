import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const GALLERY = '/dev/components/';

/** Wait until client:load islands have hydrated (Astro drops the `ssr` attribute). */
async function waitForIslands(page: Page, all = false) {
  if (all) {
    // client:visible islands hydrate once seen, and never inside a closed disclosure: open them all, then walk the page.
    await page.evaluate(async () => {
      document.querySelectorAll('details').forEach((d) => d.setAttribute('open', ''));
      // Tables above shrink as they hydrate, which can pull an island past the viewport between two
      // steps: walk again until every island was seen (the check below fails if one never hydrates).
      for (let walk = 0; walk < 5 && document.querySelector('astro-island[ssr]'); walk += 1) {
        for (let y = 0; y < document.body.scrollHeight; y += 600) {
          window.scrollTo(0, y);
          await new Promise((r) => setTimeout(r, 50));
        }
      }
      window.scrollTo(0, 0);
    });
  }
  const selector = all ? 'astro-island[ssr]' : 'astro-island[client="load"][ssr]';
  await page.waitForFunction((sel) => document.querySelectorAll(sel).length === 0, selector, { timeout: 15_000 });
}

async function seriousViolations(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  return results.violations
    .filter((v) => v.impact === 'serious' || v.impact === 'critical')
    .map((v) => ({ id: v.id, help: v.help, targets: v.nodes.map((n) => n.target.join(' ')) }));
}

test.describe('component gallery', () => {
  test('renders key components', async ({ page }) => {
    await page.goto(GALLERY);
    await expect(page).toHaveTitle(/Component gallery/);
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute('content', /noindex/);
    await expect(page.getByRole('heading', { level: 1, name: 'Component Gallery' })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Skip to content' })).toBeAttached();
    await expect(page.getByRole('navigation', { name: 'Main' })).toBeVisible();

    // Scoreboards (symmetric sides) with sample match data.
    await expect(page.getByRole('table', { name: /Amber scoreboard: AUSKR/ })).toBeVisible();
    await expect(page.getByRole('table', { name: /Sapphire scoreboard: Team Focus, winner/ })).toBeVisible();
    await expect(page.getByText('Duration 43:11')).toBeVisible();
    await expect(page.getByText('First guardian 7:22')).toBeVisible();

    // Stat tiles: zero vs unavailable.
    await expect(page.locator('.tile[data-state="unavailable"]')).toHaveCount(1);

    // Data table, tabs, filter bar.
    await expect(page.getByRole('table', { name: 'Players · sample data' })).toBeVisible();
    await expect(page.getByText('No matches in this scope')).toBeVisible();
    await expect(page.getByRole('tablist', { name: 'Team sections' })).toBeVisible();
    await expect(page.getByRole('search', { name: 'Player filters' })).toBeVisible();

    // Chart draws once scrolled into view, and has a table alternative.
    await page.locator('#match').scrollIntoViewIfNeeded();
    const souls = page.locator('#match').getByRole('figure', { name: /Souls lead/ });
    await expect(souls.locator('.plot svg')).toBeVisible();
    await souls.getByRole('button', { name: 'Show as table' }).click();
    await expect(page.getByRole('table', { name: /Souls lead/ })).toBeVisible();
    await expect(page.getByRole('cell', { name: /First guardian \(yellow\): taken by AUSKR/ })).toBeVisible();
    // And back: the chart is drawn again, not left blank.
    await souls.getByRole('button', { name: 'Show as chart' }).click();
    await expect(souls.locator('.plot svg')).toBeVisible();
    // The chart redraws on the next animation frame after it is shown again: poll, don't read once.
    await expect.poll(() => souls.locator('.plot svg').evaluate((el) => el.getBoundingClientRect().width)).toBeGreaterThan(100);
    // The win-probability chart (F18) draws beside it, with its key moments.
    await page.locator('#win-probability-sample').scrollIntoViewIfNeeded();
    await expect(page.locator('#win-probability-sample .plot svg')).toBeVisible();
    await expect(page.locator('#win-probability-sample').getByTestId('key-moment')).toHaveCount(3);
  });

  test('a page header with an empty label slot draws no label paragraph', async ({ page }) => {
    await page.goto(GALLERY);
    const titles = page.locator('.page-header .titles').filter({ hasText: 'Header without a label' });
    await expect(titles).toHaveCount(1);
    await expect(titles.locator('.eyebrow')).toHaveCount(0);
  });

  test('tooltip stays open while the pointer moves onto it, and Escape closes it', async ({ page }) => {
    await page.goto(GALLERY);
    // The tooltip is a client:visible island: hovering before it hydrates does nothing.
    await waitForIslands(page, true);
    const trigger = page.getByRole('button', { name: /first guardian rate/ });
    const bubble = page.getByRole('tooltip');
    await trigger.hover();
    await expect(bubble).toBeVisible();
    const t = await trigger.boundingBox();
    const b = await bubble.boundingBox();
    if (!t || !b) throw new Error('tooltip trigger or bubble has no layout box');
    // Walk straight up from the trigger, across the gap, into the bubble.
    const x = t.x + t.width / 2;
    for (let y = t.y; y >= b.y + b.height / 2; y -= 2) await page.mouse.move(x, y);
    await expect(bubble).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(bubble).toBeHidden();
  });

  test('has no serious or critical axe violations', async ({ page }) => {
    await page.goto(GALLERY);
    await waitForIslands(page, true);
    await expect(page.locator('#match .plot svg')).toHaveCount(2);
    expect(await seriousViolations(page)).toEqual([]);
  });

  test('home page has no serious or critical axe violations', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    expect(await seriousViolations(page)).toEqual([]);
  });

  test('table sorts from the keyboard and updates aria-sort', async ({ page }) => {
    await page.goto(GALLERY);
    await waitForIslands(page);
    const table = page.getByRole('table', { name: 'Players · sample data' });
    const gamesHeader = table.getByRole('columnheader', { name: /Games/ });
    await expect(gamesHeader).toHaveAttribute('aria-sort', 'none');
    await expect(table.getByRole('columnheader', { name: /Souls\/min/ })).toHaveAttribute('aria-sort', 'descending');

    // On a phone the secondary columns (Main hero) are behind "More columns".
    const more = page.locator('#players-scroll').locator('xpath=..').getByRole('button', { name: 'More columns' });
    if (await more.isVisible()) await more.click();
    // Tab from the element before the table until the Games sort button has focus.
    const button = gamesHeader.getByRole('button');
    await table.getByRole('columnheader', { name: /Main hero/ }).getByRole('button').focus();
    await page.keyboard.press('Tab');
    await expect(button).toBeFocused();

    await page.keyboard.press('Enter');
    await expect(gamesHeader).toHaveAttribute('aria-sort', 'descending');
    await expect(table.getByRole('columnheader', { name: /Souls\/min/ })).toHaveAttribute('aria-sort', 'none');
    const first = table.locator('tbody tr').first().locator('th');
    await expect(first).toContainText('Kestrel');

    await page.keyboard.press('Space');
    await expect(gamesHeader).toHaveAttribute('aria-sort', 'ascending');
    await expect(first).toContainText('Wren');
  });

  test('events table merges the not-counted games into one sortable, linked column', async ({ page }) => {
    await page.goto(GALLERY);
    await waitForIslands(page);
    const table = page.getByRole('table', { name: 'Events · sample data' });
    // On a phone the column is secondary: behind "More columns".
    const more = page.locator('#events-table').getByRole('button', { name: 'More columns' });
    if (await more.isVisible()) await more.click();
    const cells = table.locator('tbody tr td:last-child');
    // Newest first: none, one part, one part (plural count), two parts, all three, not available.
    await expect(cells).toHaveText([
      '—',
      '1 pending',
      '48 without sides',
      '1 pending · 2 not in stats',
      '1 without sides · 2 pending · 1 not in stats',
      /^—\s*not available$/,
    ]);
    // Only a cell with something to explain links to the coverage page's per-event table.
    await expect(table.locator('tbody td:last-child a')).toHaveCount(4);
    await expect(table.getByRole('link', { name: '48 without sides' })).toHaveAttribute('href', /\/coverage\/#events-title$/);

    // Numeric sort by the total (48, 4, 3, 1, 0), not by the text; "not available" stays last.
    const header = table.getByRole('columnheader', { name: /^Not counted/ });
    await header.getByRole('button').click();
    await expect(header).toHaveAttribute('aria-sort', 'descending');
    await expect(table.locator('tbody tr th')).toContainText(['#04', '#02', '#03', '#05', '#06', '#01']);
    await header.getByRole('button').click();
    await expect(header).toHaveAttribute('aria-sort', 'ascending');
    await expect(table.locator('tbody tr th')).toContainText(['#06', '#05', '#03', '#02', '#04', '#01']);
  });

  test('keyboard reaches the first sort header from the top of the page', async ({ page }) => {
    await page.goto(GALLERY);
    await waitForIslands(page);
    const target = page.getByRole('table', { name: 'Players · sample data' }).getByRole('button', { name: 'Player', exact: true });
    let reached = false;
    for (let i = 0; i < 120 && !reached; i++) {
      await page.keyboard.press('Tab');
      reached = await target.evaluate((el) => el === document.activeElement);
    }
    expect(reached).toBe(true);
    await page.keyboard.press('Enter');
    await expect(page.getByRole('table', { name: 'Players · sample data' }).getByRole('columnheader', { name: 'Player', exact: true })).toHaveAttribute('aria-sort', 'ascending');
  });

  test('filter bar state survives reload', async ({ page }) => {
    await page.goto(`${GALLERY}?side=sapphire&unknown=1`);
    await waitForIslands(page);
    const side = page.locator('#tables').getByLabel('Side', { exact: true });
    await expect(side).toHaveValue('sapphire');
    await page.locator('#tables').getByLabel('Region', { exact: true }).selectOption('eu');
    await expect(page).toHaveURL(/region=eu/);
    await expect(page).toHaveURL(/unknown=1/);
    await page.reload();
    await waitForIslands(page);
    await expect(page.locator('#tables').getByLabel('Region', { exact: true })).toHaveValue('eu');
    await expect(page.locator('#tables').getByLabel('Side', { exact: true })).toHaveValue('sapphire');
    await page.locator('#tables').getByRole('button', { name: 'Reset' }).click();
    await expect(page).not.toHaveURL(/region=/);
  });

  test('tabs follow the ARIA keyboard pattern', async ({ page }) => {
    await page.goto(GALLERY);
    await waitForIslands(page);
    const overview = page.getByRole('tab', { name: 'Overview' });
    await overview.focus();
    await page.keyboard.press('ArrowRight');
    const roster = page.getByRole('tab', { name: /Roster/ });
    await expect(roster).toBeFocused();
    await expect(roster).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByRole('tabpanel', { name: /Roster/ })).toBeVisible();
    await page.keyboard.press('End');
    await expect(page.getByRole('tab', { name: /Series/ })).toHaveAttribute('aria-selected', 'true');
  });
});

test.describe('reduced motion', () => {
  test.use({ colorScheme: 'dark', reducedMotion: 'reduce' });
  test('rune ring does not spin', async ({ page }) => {
    await page.goto(GALLERY);
    const anim = await page.locator('.ring.spin .arc').first().evaluate((el) => getComputedStyle(el).animationName);
    expect(anim).toBe('none');
  });
});
