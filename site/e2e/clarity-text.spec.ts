import { expect, test } from '@playwright/test';
import type { PageSeries } from '../src/lib/contracts.gen';
import { FULL_DATA, expectNoSeriousA11yViolations, fixture, fixtureIds, waitForIslands } from './journey-utils';

// Clarity (2026-12-20): short subtitles, one "How it's counted" link per affected page, a hero
// pool that shows five heroes then "+N more", the series empty-state collapse, no week strip.

const SUBTITLES: [string, string][] = [
  ['/matches/', 'Every counted game.'],
  ['/events/', 'Every Night Shift event, newest first.'],
  ['/heroes/', 'Every hero picked or banned.'],
  ['/players/', 'Every player with a counted game.'],
  ['/teams/', 'Every team with a counted game.'],
  ['/leaderboards/', 'Top players per stat.'],
  ['/compare/', 'Two players side by side.'],
];

test.describe('clarity: less text', () => {
  for (const [path, text] of SUBTITLES) {
    test(`short subtitle on ${path}`, async ({ page }) => {
      await page.goto(path);
      const subtitle = page.locator('header.page-header .subtitle');
      await expect(subtitle).toHaveText(text);
      expect(text.split(' ').length).toBeLessThanOrEqual(8);
    });
  }

  test('the home page has no week strip', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByRole('navigation', { name: 'Recent weeks' })).toHaveCount(0);
    await expect(page.locator('.week-strip')).toHaveCount(0);
  });

  const PAGES = [
    '/',
    '/matches/',
    '/players/',
    '/heroes/',
    '/leaderboards/',
    '/compare/',
    '/teams/',
    '/event/ns-week-04/',
    '/team/cloud9/',
    '/h2h/cloud9--lil-troops/',
    '/series/ns-week-04-eu-finals/',
  ];
  for (const path of PAGES) {
    test(`one "How it's counted" link on ${path}`, async ({ page }) => {
      await page.goto(path);
      await waitForIslands(page);
      const links = page.getByRole('link', { name: "How it's counted" });
      await expect(links).toHaveCount(1);
      await expect(links).toHaveAttribute('href', /glossary\/#[a-z_]+$/);
      // No method sentence in captions, notes, scope lines or subtitles (column tooltips keep theirs).
      await expect(page.locator('.dt-note, .subtitle, .sample, .summary, figcaption').filter({ hasText: /Wilson|are flagged|address bar/ })).toHaveCount(0);
    });
  }

  test('leaderboards: the link follows the selected board', async ({ page }) => {
    await page.goto('/leaderboards/?stat=kda');
    await waitForIslands(page);
    await expect(page.getByRole('link', { name: "How it's counted" })).toHaveAttribute('href', /glossary\/#kda$/);
    await page.goto('/leaderboards/?stat=biggest_comeback');
    await waitForIslands(page);
    await expect(page.getByRole('link', { name: "How it's counted" })).toHaveAttribute('href', /glossary\/#comeback$/);
  });

  test('leaderboards: total mode links to the total rule, average mode to the metric', async ({ page }) => {
    const link = page.getByRole('link', { name: "How it's counted" });
    for (const metric of ['win_rate', 'souls_per_min']) {
      await page.goto(`/leaderboards/?stat=${metric}&mode=total`);
      await waitForIslands(page);
      await expect(link).toHaveAttribute('href', /glossary\/#leaderboard_total$/);
      await page.goto(`/leaderboards/?stat=${metric}&mode=average`);
      await waitForIslands(page);
      await expect(link).toHaveAttribute('href', new RegExp(`glossary/#${metric}$`));
    }
    await page.goto('/glossary/#leaderboard_total');
    await expect(page.locator('#leaderboard_total')).toHaveCount(1);
  });

  test('event page: the link goes to the standings rule, which names the tiebreakers', async ({ page }) => {
    await page.goto('/event/ns-week-04/');
    await waitForIslands(page);
    await expect(page.getByRole('link', { name: "How it's counted" })).toHaveAttribute('href', /glossary\/#standings$/);
    await page.goto('/glossary/');
    const entry = page.locator('#standings').first();
    await expect(entry).toContainText('series wins, then game difference');
    await expect(entry).toContainText('then game wins');
    await expect(entry).toContainText('share a rank (1, 1, 3)');
  });

  test('glossary: the leaderboard total rule says it has no minimum', async ({ page }) => {
    await page.goto('/glossary/');
    const entry = page.locator('#leaderboard_total').first();
    await expect(entry).toContainText('every player with a recorded value, with no minimum-games requirement');
  });

  test('leaderboards: average boards at min=1 link to their own entry', async ({ page }) => {
    for (const metric of ['kda', 'souls_per_min', 'damage_per_min', 'healing_per_min']) {
      await page.goto(`/leaderboards/?stat=${metric}&min=1`);
      await expect(page.getByRole('link', { name: "How it's counted" })).toHaveAttribute('href', new RegExp(`glossary/#${metric}$`));
    }
  });

  // Owner decision 2026-12-21: no low-sample marker anywhere; sample sizes stay.
  for (const path of [...PAGES, '/players/?min=1', '/matches/?event=ns-week-04', '/leaderboards/?min=1', '/player/PLAYER/', '/glossary/', '/dev/components/']) {
    test(`no low-sample marker on ${path}`, async ({ page }) => {
      await page.goto(path.replace('PLAYER', String(fixtureIds('player')[0])));
      await waitForIslands(page);
      await expect(page.locator('main').getByText(/low sample|low n\b/i)).toHaveCount(0);
      await expect(page.locator('[title^="Low sample"]')).toHaveCount(0);
    });
  }

  for (const [path, rule] of [
    ['/teams/', 'Records count games with both sides known.'],
    ['/team/cloud9/', /\d+ games? with known sides/],
  ] as const) {
    test(`${path}: records name the known-sides rule and link to the series rule`, async ({ page }) => {
      await page.goto(path);
      await waitForIslands(page);
      await expect(page.getByText(rule)).toHaveCount(1);
      await expect(page.getByRole('link', { name: "How it's counted" })).toHaveAttribute('href', /glossary\/#series_result$/);
    });
  }

  test('the glossary anchors exist', async ({ page }) => {
    await page.goto('/glossary/');
    for (const id of ['win_rate', 'pick_rate', 'series_result', 'percentile', 'games']) {
      await expect(page.locator(`#${id}`), id).toHaveCount(1);
    }
  });

  test('events: one line with a link to coverage', async ({ page }) => {
    await page.goto('/events/');
    const note = page.locator('#not-counted-note');
    await expect(note).toHaveText(
      /^\s*Games without sides count for players and heroes only\. Pending, forfeit, unavailable and rejected games are not counted\. See coverage\.\s*$/,
    );
    await expect(note.getByRole('link', { name: 'See coverage' })).toHaveAttribute('href', /coverage\/$/);
  });
});

test.describe('clarity: hero pool', () => {
  test('gallery: five heroes, then a "+N more" disclosure', async ({ page }) => {
    await page.goto('/dev/components/');
    await waitForIslands(page);
    const table = page.locator('#hero-pool-sample-table-scroll, #hero-pool-sample').first();
    const rows = page.locator('#hero-pool-sample tbody tr');
    await expect(rows).toHaveCount(2);
    const long = rows.nth(0);
    await expect(long.locator('td > ul.items > li.first')).toHaveCount(5);
    const summary = long.locator('summary');
    await expect(summary).toHaveText('+2 more');
    await expect(long.locator('details')).not.toHaveAttribute('open', '');
    await summary.focus();
    await expect(summary).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(long.locator('details')).toHaveAttribute('open', '');
    await expect(long.locator('details li.first')).toHaveCount(2);
    await expect(rows.nth(1).locator('summary')).toHaveCount(0);
    await expect(table).toBeVisible();
  });

  test('series rosters never show more than five heroes outside the disclosure', async ({ page }) => {
    await page.goto('/series/ns-week-04-eu-finals/');
    await waitForIslands(page);
    const pools = page.locator('td ul.items');
    const count = await pools.count();
    for (let i = 0; i < count; i++) {
      expect(await pools.nth(i).locator(':scope > li.first').count()).toBeLessThanOrEqual(5);
    }
  });
});

test.describe('clarity: series empty states collapse', () => {
  const load = (id: string) => fixture<PageSeries>(`pages/series/${id}.json`);

  test('first meeting, neither team had an earlier series: one line', async ({ page }) => {
    test.skip(FULL_DATA, 'asserts the committed fixture slice');
    const s = load('ns-week-03-eu-challenger');
    expect(s.head_to_head.series).toHaveLength(0);
    expect(s.team_a.recent_form.length + s.team_b.recent_form.length).toBe(0);
    await page.goto('/series/ns-week-03-eu-challenger/');
    await waitForIslands(page);
    await expect(page.getByTestId('series-first-meeting')).toHaveText('First meeting. Neither team had an earlier series.');
    // No earlier series, so no line about what head-to-head and form count.
    await expect(page.getByTestId('series-scope')).toHaveCount(0);
    await expect(page.getByRole('heading', { name: 'Recent form' })).toHaveCount(0);
    await expect(page.getByText('These teams had not met in a series before.')).toHaveCount(0);
    await expect(page.getByText('No earlier series', { exact: true })).toHaveCount(0);
    await expectNoSeriousA11yViolations(page);
  });

  test('first meeting, only one team had earlier form: a per-team line and one table', async ({ page }) => {
    const s = load('ns-week-03-eu-finals');
    const [withForm, without] = s.team_a.recent_form.length > 0 ? [s.team_a, s.team_b] : [s.team_b, s.team_a];
    expect(withForm.recent_form.length).toBeGreaterThan(0);
    expect(without.recent_form).toHaveLength(0);
    await page.goto('/series/ns-week-03-eu-finals/');
    await waitForIslands(page);
    await expect(page.getByTestId('series-first-meeting')).toHaveText('First meeting.');
    await expect(page.getByTestId('series-scope')).toHaveCount(1);
    await expect(page.getByTestId('series-no-form')).toHaveText(`${without.team.name} had no earlier series.`);
    await expect(page.getByRole('table', { name: `${withForm.team.name}: last ${withForm.recent_form.length} series` })).toBeVisible();
    await expect(page.getByRole('table', { name: new RegExp(`^${without.team.name}: last`) })).toHaveCount(0);
  });

  test('a series with history keeps its head-to-head and form tables', async ({ page }) => {
    await page.goto('/series/ns-week-04-eu-finals/');
    await waitForIslands(page);
    await expect(page.getByTestId('series-first-meeting')).toHaveCount(0);
    await expect(page.getByRole('heading', { name: 'Head-to-head' })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Recent form' })).toBeVisible();
  });
});
