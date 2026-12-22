import { expect, test, type Page } from '@playwright/test';
import type { SearchIndex } from '../src/lib/contracts.gen';
import { expectNoSeriousA11yViolations, fixture, openFilters, waitForIslands } from './journey-utils';

// J5 (plan §17): global search finds a player alias, a team alias and a match id. Every id and
// name is read from the committed fixture's search index.
const index = fixture<SearchIndex>('search/index.json');
const teamWithAlias = index.entries.find((e) => e.kind === 'team' && e.aliases.length > 0);
// Fixture players have no curated handle or pinned Steam name, so their account id is the name
// they are known by. To exercise a real alias lookup in the browser, the served search index is
// intercepted and one fixture player is given a handle and a punctuation-only alias (Codex
// phase 4 r1: such aliases were unsearchable). The fixture files themselves are unchanged; the
// account-id lookup is covered by tests/leaderboards-search.test.ts.
const fixturePlayer = index.entries.find((e) => e.kind === 'player');
const player = fixturePlayer ? { ...fixturePlayer, name: 'Night Owl', aliases: ['-_-'] } : undefined;
const servedIndex: SearchIndex = {
  ...index,
  entries: index.entries.map((e) => (player && e.kind === 'player' && e.id === player.id ? player : e)),
};
const match = index.entries.find((e) => e.kind === 'match');

/** The shell search box once its island (client:idle) has hydrated. */
async function searchBox(page: Page) {
  await page.waitForFunction(() => document.getElementById('global-search')?.closest('astro-island')?.hasAttribute('ssr') === false, null, {
    timeout: 15_000,
  });
  return page.getByRole('combobox', { name: /Search players, teams/ });
}

test.describe('J5 global search', () => {
  test('a team alias, a player alias and a match id each open their page', async ({ page }) => {
    expect(teamWithAlias, 'fixture team with an alias').toBeDefined();
    expect(player, 'fixture player').toBeDefined();
    expect(match, 'fixture match').toBeDefined();
    if (!teamWithAlias || !player || !match) return;
    const alias = teamWithAlias.aliases[0] ?? '';

    await page.route('**/data/search/index.json', (route) => route.fulfill({ json: servedIndex }));

    // Team alias: the suggestion names the team and the alias that matched.
    await page.goto('/');
    let box = await searchBox(page);
    await box.fill(alias);
    const listbox = page.getByRole('listbox', { name: 'Search suggestions' });
    const teamOption = listbox.getByRole('option', { name: new RegExp(`${teamWithAlias.name}.*also known as ${alias}`) });
    await expect(teamOption).toBeVisible();
    // Each suggestion is a real anchor (an option with an href) (works without JS, middle-click, announced as a link).
    await expect(teamOption).toHaveAttribute('href', new RegExp(`/team/${teamWithAlias.id}/$`));
    await expect(box).toHaveAttribute('aria-expanded', 'true');
    await expectNoSeriousA11yViolations(page);
    // Keyboard: arrow down to the option, Enter opens it.
    await box.press('ArrowDown');
    await expect(teamOption).toHaveAttribute('aria-selected', 'true');
    await box.press('Enter');
    await expect(page).toHaveURL(new RegExp(`/team/${teamWithAlias.id}/$`));
    await expect(page.getByRole('heading', { level: 1, name: teamWithAlias.name })).toBeVisible();

    // Player: by the alias alone, from the team page's shell.
    box = await searchBox(page);
    await box.fill('-_-');
    await listbox.getByRole('option', { name: /Night Owl.*also known as -_-/ }).click();
    await expect(page).toHaveURL(new RegExp(`/player/${player.id}/$`));

    // Match id: Escape closes the list; Enter with no option chosen opens the results page.
    box = await searchBox(page);
    await box.fill(match.id);
    await expect(listbox.getByRole('option', { name: new RegExp(`Match ${match.id}`) })).toBeVisible();
    await box.press('Escape');
    await expect(box).toHaveAttribute('aria-expanded', 'false');
    await box.press('Enter');
    await expect(page).toHaveURL(new RegExp(`/search/\\?q=${match.id}$`));
    await expect(page.getByRole('heading', { level: 2, name: `Results for “${match.id}”` })).toBeVisible();
    await expectNoSeriousA11yViolations(page);
    await page.getByRole('link', { name: `Match ${match.id}` }).click();
    await expect(page).toHaveURL(new RegExp(`/match/${match.id}/$`));
  });
});

test.describe('leaderboards, records and data exports', () => {
  test('metric picker, threshold and scope recompute the board; records link to matches', async ({ page }) => {
    await page.goto('/leaderboards/');
    await expect(page.getByRole('heading', { level: 1, name: 'Leaderboards and records' })).toBeVisible();
    await page.waitForFunction(() => document.querySelectorAll('astro-island[ssr]').length === 0, null, { timeout: 15_000 });
    const filters = page.getByRole('search', { name: 'Leaderboard filters' });
    await filters.getByLabel('Statistic').selectOption('kda');
    await openFilters(page);
    await filters.getByLabel('Min games').selectOption('1');
    await expect(page).toHaveURL(/stat=kda/);
    const board = page.getByRole('table', { name: 'KDA leaderboard' });
    await expect(board.getByRole('row')).toHaveCount(26); // header + top 25
    await expect(board.locator('a[href*="/player/"]').first()).toBeVisible();

    const fewer = page.getByRole('button', { name: 'Fewer filters' });
    if (await fewer.isVisible()) await fewer.click();

    // The reported bug: picking a record changed a table far below the fold. One table shows, and
    // the pick is on screen without scrolling.
    await filters.getByLabel('Statistic').selectOption('duration');
    await expect(page.locator('main table')).toHaveCount(1);
    await expect(page.getByRole('heading', { name: 'Longest match · single game' })).toBeInViewport();
    await expect(page.locator('main tbody tr').first()).toBeInViewport();
    await expect(filters.getByLabel('Rank by')).toHaveCount(0);
    await expect(filters.getByLabel('Min games')).toHaveCount(0);
    const record = page.getByRole('table', { name: 'Longest match record' });
    await expect(record.getByRole('cell', { name: 'Whole match' }).first()).toBeVisible();
    await expectNoSeriousA11yViolations(page);
    await record.locator('a[href*="/match/"]').first().click();
    await expect(page).toHaveURL(/\/match\/\d+\/$/);
  });

  test('the page opens on a statistic, without a Games board', async ({ page }) => {
    await page.goto('/leaderboards/');
    await waitForIslands(page);
    await expect(page.getByRole('table', { name: 'Win rate leaderboard' })).toBeVisible();
    await expect(page.locator('main table')).toHaveCount(1);
    await expect(page.getByLabel('Statistic').locator('option[value="games"]')).toHaveCount(0);
  });

  test('phone: the picked statistic is on screen, scope filters open on demand', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 800 });
    await page.goto('/leaderboards/');
    await waitForIslands(page);
    await page.getByLabel('Statistic').selectOption('kills');
    await expect(page.getByRole('table', { name: 'Most kills record' }).locator('tbody tr').first()).toBeInViewport();
    await expect(page.getByLabel('Region')).toBeHidden();
    // Tab goes from the button to the first control it opened (Codex r1 F2).
    await page.getByRole('button', { name: 'More filters' }).press('Enter');
    await page.keyboard.press('Tab');
    await expect(page.getByLabel('Event', { exact: true })).toBeFocused();
    await page.getByLabel('Region').selectOption('APAC');
    await expect(page).toHaveURL(/stat=kills&region=APAC/);
    await expect(page.getByRole('button', { name: 'Fewer filters' })).toHaveAttribute('aria-expanded', 'true');
    await expectNoSeriousA11yViolations(page);
  });

  test('a link from before the single menu opens its record on screen', async ({ page }) => {
    await page.goto('/leaderboards/?record=biggest_comeback');
    await waitForIslands(page);
    await expect(page).toHaveURL(/\?stat=biggest_comeback$/);
    await expect(page.getByLabel('Statistic')).toHaveValue('biggest_comeback');
    await expect(page.getByRole('table', { name: 'Biggest comeback record' }).locator('tbody tr').first()).toBeInViewport();
  });

  test('data page lists the exports and links their schemas', async ({ page, request }) => {
    await page.goto('/data/');
    await expect(page.getByRole('heading', { level: 1, name: 'Data exports' })).toBeVisible();
    const files = page.getByRole('table', { name: 'Exported files by contract' });
    await expect(files.getByRole('link', { name: 'page-leaderboards' })).toHaveAttribute('href', '/contracts/page-leaderboards.schema.json');
    await expect(page.getByRole('link', { name: 'dlns-stats' }).first()).toBeVisible();
    await expectNoSeriousA11yViolations(page);

    const schema = await request.get('/contracts/search-index.schema.json');
    expect(schema.ok()).toBe(true);
    expect((await schema.json()).$id).toMatch(/contracts\/search-index\.schema\.json$/);
    const catalogue = await request.get('/data/index.json');
    expect((await catalogue.json()).kind).toBe('exports_index');
  });
});
