import { expect, test } from '@playwright/test';
import { fixture, fixtureIds } from './journey-utils';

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
      total = await page.locator('#by-patch tbody tr').count();
      if (total > 5) {
        withMore = t.id;
        break;
      }
    }
    if (withMore === null) {
      // No fixture team has more than 5 patches: one table, no disclosure.
      await page.goto(`/team/${longest.id}/`);
      await expect(page.locator('section[aria-labelledby="h-by-patch"] details')).toHaveCount(0);
      await expect(page.locator('#by-patch-recent')).toHaveCount(0);
      test.skip(true, 'fixture has no team with more than 5 patches');
      return;
    }
    const section = page.locator('section[aria-labelledby="h-by-patch"]');
    await expect(section.locator('#by-patch-recent tbody tr')).toHaveCount(5);
    await expect(section.locator('summary')).toHaveText(`Show all ${total} patches`);
    await expect(section.locator('details #by-patch tbody tr')).toHaveCount(total);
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

test('gallery: disclosure opens with the keyboard', async ({ page }) => {
  await page.goto('/dev/components/');
  const summary = page.locator('#disclosure-sample summary');
  await summary.focus();
  await page.keyboard.press('Enter');
  await expect(page.locator('#disclosure-sample details')).toHaveAttribute('open', '');
});

test.describe('declutter: hero and match', () => {
  const heroId = fixtureIds('hero')[0];

  test('hero: each trend leads with its chart; the table is behind "Show the table"', async ({ page }) => {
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
      await expect(details.locator('summary')).toHaveText('Show the table');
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
    await header.getByRole('button').click();
    await expect(header).toHaveAttribute('aria-sort', 'ascending');
  });
});
