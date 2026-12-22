/**
 * Region chips and the grand-final highlight (owner 2026-12-20): each weekly event has, per region,
 * a challenger bo1 and a finals bo3; the finals is the region's grand final, shown gold with a
 * "Grand final" badge. Region chips prefix event names. Fixture data is the real league slice.
 */
import { expect, test } from '@playwright/test';
import type { PageEvent, PageHome, PageMatches } from '../src/lib/contracts.gen';
import { expectNoSeriousA11yViolations, fixture, fixtureIds, waitForIslands } from './journey-utils';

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

    // Header: one chip per region, and no label repeating what the page is.
    const eyebrow = page.locator('header.page-header .eyebrow');
    await expect(eyebrow.locator('.region-chip')).toHaveText(event.regions);
    await expect(eyebrow).not.toContainText(/Event/i);

    await expectNoSeriousA11yViolations(page);
  });

  test('events list: region chips before each event name, the name kept whole', async ({ page }) => {
    await page.goto('/events/');
    await waitForIslands(page);
    const link = page.getByRole('link', { name: 'Night Shift #03', exact: true });
    const row = page.getByRole('row').filter({ has: link });
    const chips = row.locator('th .region-chip');
    await expect(chips).toHaveText(['EU', 'NA']);
    // The chips come before the name: to its left, or on their own line above it on phones.
    const chipBox = await chips.first().boundingBox();
    const linkBox = await link.boundingBox();
    expect(chipBox && linkBox && (chipBox.x < linkBox.x || chipBox.y + chipBox.height <= linkBox.y + 1)).toBe(true);
    // The chips never squeeze the name into an ellipsis (Codex finals r1, phone QA).
    expect(await link.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
    await expectNoSeriousA11yViolations(page);
  });

  test('matches table: finals rows get the Final badge and a gold edge; sorting by stage still works', async ({ page }) => {
    const matches = fixture<PageMatches>('pages/matches.json');
    // One event with both stages, so both rows are on the first page (Codex finals r1).
    const eventId = [...new Set(matches.rows.map((r) => r.event.event_id))].find((id) => {
      const stages = matches.rows.filter((r) => r.event.event_id === id).map((r) => r.stage);
      return stages.includes('finals') && stages.includes('challenger');
    });
    expect(eventId).toBeDefined();
    const inEvent = matches.rows.filter((r) => r.event.event_id === eventId);
    expect(inEvent.length).toBeLessThanOrEqual(25);
    const finalId = inEvent.find((r) => r.stage === 'finals')?.match_id;
    const otherId = inEvent.find((r) => r.stage === 'challenger')?.match_id;

    await page.goto(`/matches/?event=${eventId}`);
    await waitForIslands(page);
    const table = page.getByRole('table', { name: /Matches/ }).first();
    const rowOf = (id: number | undefined) => table.getByRole('row').filter({ has: page.locator(`a[href$="/match/${id}/"]`) });

    // A visible Final badge on every width: in the Stage cell, or in the first cell on phones
    // where Stage is hidden, so the gold edge is never the only cue.
    const finalRow = rowOf(finalId);
    await expect(finalRow.locator('.final-badge:visible')).toHaveCount(1);
    await expect(finalRow.locator('.final-badge:visible')).toHaveText(/Final/i);
    const edge = await finalRow.locator('th').first().evaluate((el) => getComputedStyle(el).boxShadow);
    expect(edge).toContain(WARNING);

    const otherRow = rowOf(otherId);
    await expect(otherRow.locator('.final-badge:visible')).toHaveCount(0);
    const plain = await otherRow.locator('th').first().evaluate((el) => getComputedStyle(el).boxShadow);
    expect(plain).not.toContain(WARNING);

    // Phones hide Stage until "More columns"; then the Stage cell carries the badge, once.
    const more = page.getByRole('button', { name: 'More columns' });
    if (await more.isVisible()) {
      await more.click();
      await expect(finalRow.locator('.final-badge:visible')).toHaveCount(1);
    }
    await expect(otherRow).toContainText('Challenger');

    // Sorting by stage keeps its text order: ascending puts Challenger before Finals.
    const stageSort = table.getByRole('button', { name: /^Stage/ });
    await stageSort.click();
    const direction = await stageSort.locator('xpath=ancestor::th').getAttribute('aria-sort');
    expect(['ascending', 'descending']).toContain(direction);
    const firstRow = table.locator('tbody tr').first();
    if (direction === 'ascending') await expect(firstRow).toContainText('Challenger');
    else await expect(firstRow.locator('.final-badge:visible')).toHaveCount(1);

    await expectNoSeriousA11yViolations(page);
  });

  test('series and match pages of a grand final show the badge; others do not', async ({ page }) => {
    await page.goto('/series/ns-week-03-eu-finals/');
    await waitForIslands(page);
    const eyebrow = page.locator('header.page-header .eyebrow');
    await expect(eyebrow.locator('.final-badge')).toHaveText(/Grand final/i);
    await expect(eyebrow.locator('.region-chip')).toHaveText('EU');
    await expectNoSeriousA11yViolations(page);

    await page.goto('/series/ns-week-03-eu-challenger/');
    await expect(page.locator('header.page-header .final-badge')).toHaveCount(0);

    const built = new Set(fixtureIds('match'));
    const rows = fixture<PageMatches>('pages/matches.json').rows.filter((r) => built.has(String(r.match_id)));
    const final = rows.find((r) => r.stage === 'finals');
    const other = rows.find((r) => r.stage === 'challenger');
    expect(final && other).toBeTruthy();

    await page.goto(`/match/${final?.match_id}/`);
    await waitForIslands(page);
    const stage = page.locator('header.page-header .meta-list div').filter({ has: page.locator('dt', { hasText: 'Stage' }) });
    await expect(stage.locator('.final-badge')).toHaveText(/Grand final/i);
    if (final?.region) await expect(stage.locator('.region-chip')).toHaveText(final.region);
    await expectNoSeriousA11yViolations(page);

    await page.goto(`/match/${other?.match_id}/`);
    const otherStage = page.locator('header.page-header .meta-list div').filter({ has: page.locator('dt', { hasText: 'Stage' }) });
    await expect(otherStage.locator('.final-badge')).toHaveCount(0);
    await expect(otherStage).toContainText('Challenger');
  });

  test('home latest results: grand-final cards are gold with the badge, others are not', async ({ page }) => {
    const home = fixture<PageHome>('pages/home.json');
    const final = home.latest_series.find((s) => s.stage === 'finals');
    const other = home.latest_series.find((s) => s.stage !== 'finals');
    expect(final && other).toBeTruthy();

    await page.goto('/');
    await waitForIslands(page);
    const finalCard = page.locator(`li[data-series="${final?.series_id}"]`);
    await expect(finalCard).toHaveAttribute('data-grand-final', '');
    await expect(finalCard.locator('.final-badge')).toHaveText(/Grand final/i);
    await expect(finalCard).toHaveCSS('border-top-color', WARNING);
    if (final?.region) await expect(finalCard.locator('.series-meta .region-chip')).toHaveText(final.region);

    const otherCard = page.locator(`li[data-series="${other?.series_id}"]`);
    await expect(otherCard.locator('.final-badge')).toHaveCount(0);
    await expect(otherCard).not.toHaveCSS('border-top-color', WARNING);
    await expectNoSeriousA11yViolations(page);
  });
});
