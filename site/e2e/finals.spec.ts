/**
 * Region chips and the grand-final highlight (owner 2026-12-20): each weekly event has, per region,
 * a challenger bo1 and a finals bo3; the finals is the region's grand final, shown gold with a
 * "Grand final" badge. Region chips prefix event names. Fixture data is the real league slice.
 */
import { expect, test } from '@playwright/test';
import type { PageEvent, PageMatches } from '../src/lib/contracts.gen';
import { expectNoSeriousA11yViolations, fixture, waitForIslands } from './journey-utils';

const WARNING = 'rgb(233, 214, 107)';

test.describe('grand finals and region chips', () => {
  test('event page: finals cards are gold with a Grand final badge, challenger cards are not', async ({ page }) => {
    const event = fixture<PageEvent>('pages/event/ns-week-03.json');
    const finals = event.series.filter((s) => s.stage === 'finals');
    const others = event.series.filter((s) => s.stage !== 'finals');
    expect(finals.length).toBeGreaterThan(0);
    expect(others.length).toBeGreaterThan(0);

    await page.goto('/event/ns-week-03/');
    await waitForIslands(page);

    for (const s of finals) {
      const card = page.locator(`li[data-series="${s.series_id}"]`);
      await expect(card).toHaveAttribute('data-grand-final', '');
      const badge = card.locator('.final-badge');
      await expect(badge).toHaveCount(1);
      await expect(badge).toHaveText(/Grand final/i);
      await expect(badge.locator('[aria-hidden="true"]')).toHaveText('★');
      await expect(card).toHaveCSS('border-top-color', WARNING);
      // The win/loss inset edges stay alongside the gold ring.
      const shadow = await card.evaluate((el) => getComputedStyle(el).boxShadow);
      expect(shadow).toContain('inset');
      expect(shadow).toContain(WARNING);
      if (s.region) await expect(card.locator('.meta .region-chip')).toHaveText(s.region);
    }
    for (const s of others) {
      const card = page.locator(`li[data-series="${s.series_id}"]`);
      await expect(card).not.toHaveAttribute('data-grand-final', /.*/);
      await expect(card.locator('.final-badge')).toHaveCount(0);
      await expect(card).not.toHaveCSS('border-top-color', WARNING);
      if (s.region) await expect(card.locator('.meta .region-chip')).toHaveText(s.region);
    }

    // Header: one chip per region before the eyebrow text.
    const eyebrow = page.locator('header.page-header .eyebrow');
    await expect(eyebrow.locator('.region-chip')).toHaveText(event.regions);
    await expect(eyebrow).toContainText(/Event · week/i);

    await expectNoSeriousA11yViolations(page);
  });

  test('events list: region chips before each event name', async ({ page }) => {
    await page.goto('/events/');
    await waitForIslands(page);
    const row = page.getByRole('row').filter({ has: page.getByRole('link', { name: 'Night Shift #03', exact: true }) });
    const chips = row.locator('th .region-chip');
    await expect(chips).toHaveText(['EU', 'NA']);
    // The chips sit before the name.
    const chipBox = await chips.first().boundingBox();
    const linkBox = await row.getByRole('link', { name: 'Night Shift #03', exact: true }).boundingBox();
    expect(chipBox && linkBox && chipBox.x < linkBox.x).toBe(true);
    await expectNoSeriousA11yViolations(page);
  });

  test('matches table: finals rows get the Final badge and a gold edge; sorting by stage still works', async ({ page }) => {
    const matches = fixture<PageMatches>('pages/matches.json');
    const finalId = matches.rows.find((r) => r.stage === 'finals')?.match_id;
    const otherId = matches.rows.find((r) => r.stage === 'challenger')?.match_id;
    expect(finalId).toBeDefined();
    expect(otherId).toBeDefined();

    await page.goto('/matches/');
    await waitForIslands(page);
    const table = page.getByRole('table', { name: /Matches/ }).first();
    const rowOf = (id: number | undefined) => table.getByRole('row').filter({ has: page.locator(`a[href$="/match/${id}/"]`) });

    const finalRow = rowOf(finalId);
    await expect(finalRow.locator('.final-badge')).toHaveText(/Final/i);
    const edge = await finalRow.locator('th').first().evaluate((el) => getComputedStyle(el).boxShadow);
    expect(edge).toContain(WARNING);

    const otherRow = rowOf(otherId);
    await expect(otherRow.locator('.final-badge')).toHaveCount(0);
    await expect(otherRow).toContainText('Challenger');
    const plain = await otherRow.locator('th').first().evaluate((el) => getComputedStyle(el).boxShadow);
    expect(plain).not.toContain(WARNING);

    // Sorting by stage keeps its text order: ascending puts Challenger before Finals.
    await table.getByRole('button', { name: /^Stage/ }).click();
    const firstRow = table.locator('tbody tr').first();
    const lastSorted = await table.getByRole('button', { name: /^Stage/ }).locator('xpath=ancestor::th').getAttribute('aria-sort');
    expect(['ascending', 'descending']).toContain(lastSorted);
    if (lastSorted === 'ascending') await expect(firstRow).toContainText('Challenger');
    else await expect(firstRow.locator('.final-badge')).toHaveCount(1);

    await expectNoSeriousA11yViolations(page);
  });

  test('series and match pages of a grand final show the badge', async ({ page }) => {
    await page.goto('/series/ns-week-03-eu-finals/');
    await waitForIslands(page);
    const eyebrow = page.locator('header.page-header .eyebrow');
    await expect(eyebrow.locator('.final-badge')).toHaveText(/Grand final/i);
    await expect(eyebrow.locator('.region-chip')).toHaveText('EU');
    await expectNoSeriousA11yViolations(page);

    await page.goto('/series/ns-week-03-eu-challenger/');
    await expect(page.locator('header.page-header .final-badge')).toHaveCount(0);
  });
});
