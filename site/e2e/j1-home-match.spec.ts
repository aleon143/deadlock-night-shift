/**
 * J1, home → match leg (plan §17), plus the reference pages the shell links to.
 * The match → player → team leg is in Task 3's j1 spec.
 */
import { expect, test } from '@playwright/test';
import type { PageCoverage, PageEvent, PageGlossary, PageHome, PageMatch } from '../src/lib/contracts.gen';
import { isRatingTerm } from '../src/lib/glossary-filter';
import { expectNoSeriousA11yViolations, fixture, fixtureIds } from './journey-utils';

test.describe('J1 home → match', () => {
  test('the latest event panel links the event, names each region leader and the top heroes', async ({ page }) => {
    const home = fixture<PageHome>('pages/home.json');
    const eventId = home.current_event?.event.event_id;
    test.skip(eventId === undefined, 'no current event in the fixture');
    const event = fixture<PageEvent>(`pages/event/${eventId}.json`);
    await page.goto('/');
    const panel = page.getByTestId('latest-event');
    const heading = panel.getByRole('heading', { level: 2 });
    await expect(heading).toHaveText(event.event.name);
    await expect(heading.getByRole('link')).toHaveAttribute('href', new RegExp(`/event/${eventId}/$`));
    for (const group of event.standings) {
      // Every team sharing rank 1 is named (joint leaders).
      const top = group.rows.filter((r) => r.rank === 1);
      for (const leader of top.length > 0 ? top : group.rows.slice(0, 1)) {
        await expect(panel.getByText(leader.team.name, { exact: true }).first()).toBeVisible();
      }
    }
    const top = [...event.hero_picks]
      .sort((a, b) => b.pick_rate.numerator - a.pick_rate.numerator || a.hero.hero_id - b.hero.hero_id)
      .slice(0, 3);
    for (const h of top) await expect(panel.getByText(h.hero.name, { exact: true })).toBeVisible();
    // Inline pieces keep their spaces: "Leader Team 1–0", never "Leader Team1–0".
    const text = ((await panel.textContent()) ?? '').replace(/\s+/g, ' ');
    expect(text).toMatch(/Leader .+? \d+–\d+/);
    expect(text).not.toMatch(/[A-Za-z]\d+–\d+|\d–\d+against/);
    await expectNoSeriousA11yViolations(page);
  });

  test('a match linked from home opens its scoreboard', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1, name: 'Night Shift Stats' })).toBeVisible();
    await expectNoSeriousA11yViolations(page);

    const link = page.locator('main a[href*="/match/"]').first();
    const target = await link.getAttribute('href');
    const id = /\/match\/(\d+)\/?$/.exec(target ?? '')?.[1];
    expect(id, `home links a match: ${target}`).toBeDefined();
    expect(fixtureIds('match')).toContain(id);
    const match = fixture<PageMatch>(`pages/match/${id}.json`);

    await link.click();
    await expect(page).toHaveURL(new RegExp(`/match/${id}/$`));
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    await expect(page.getByRole('navigation', { name: 'Breadcrumb' })).toContainText(match.header.event.name);
    for (const side of match.sides) {
      const name = side.side === 'amber' ? 'Amber' : 'Sapphire';
      const board = page.getByRole('table', { name: new RegExp(`^${name} scoreboard`) });
      await expect(board).toBeVisible();
      await expect(board.locator('tbody tr')).toHaveCount(side.players.length);
    }
    // The chart is drawn once scrolled into view and has its table alternative.
    await page.getByRole('heading', { name: 'Objectives by lane' }).scrollIntoViewIfNeeded();
    await expect(page.getByRole('figure', { name: 'Souls lead' }).getByRole('button', { name: 'Show as table' })).toBeVisible();
    await expectNoSeriousA11yViolations(page);
  });

  test('the series strip links the other games of the series', async ({ page }) => {
    const id = fixtureIds('match').find((m) => fixture<PageMatch>(`pages/match/${m}.json`).series_strip.length > 1);
    test.skip(id === undefined, 'no multi-game series in the fixture');
    const match = fixture<PageMatch>(`pages/match/${id}.json`);
    await page.goto(`/match/${id}/`);
    const strip = page.getByRole('navigation', { name: 'Games in this series' });
    await expect(strip.locator('[aria-current="page"]')).toHaveCount(1);
    const other = match.series_strip.find((g) => g.match_id !== null && g.match_id !== match.header.match_id);
    if (other) await expect(strip.locator(`a[href$="/match/${other.match_id}/"]`)).toBeVisible();
  });
});

test.describe('reference pages from the shell', () => {
  test('glossary and coverage are reachable from the nav (About the data) and render their payloads', async ({ page }) => {
    const glossary = fixture<PageGlossary>('pages/glossary.json');
    const coverage = fixture<PageCoverage>('pages/coverage.json');

    await page.goto('/');
    await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'About the data' }).click();
    await expect(page.getByRole('heading', { level: 1, name: "How it's counted" })).toBeVisible();
    await expect(page.locator('article.entry')).toHaveCount(
      glossary.entries.filter((e) => !isRatingTerm({ term: e.name, id: e.metric_id })).length,
    );
    const unavailable = glossary.entries.find((e) => !e.available);
    if (unavailable) await expect(page.locator(`#${unavailable.metric_id}`)).toContainText('Unavailable');
    await expectNoSeriousA11yViolations(page);

    await page.getByRole('navigation', { name: 'About the data' }).getByRole('link', { name: 'Coverage' }).click();
    await expect(page.getByRole('heading', { level: 1, name: 'Coverage' })).toBeVisible();
    await expect(page.getByRole('table', { name: 'Games per status, per event' }).locator('tbody tr')).toHaveCount(
      coverage.events.length,
    );
    await expectNoSeriousA11yViolations(page);

    // Footer credits (plan §12 About).
    const footer = page.getByRole('contentinfo');
    await expect(footer.getByRole('link', { name: 'deadlock-api.com' })).toBeVisible();
    await expect(footer.getByRole('link', { name: 'dlns-stats' }).first()).toBeVisible();
    await expect(footer).toContainText('not affiliated with or endorsed by Valve');
  });
});
