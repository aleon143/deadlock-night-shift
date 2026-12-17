import { expect, test, type Page } from '@playwright/test';
import type { SearchIndex } from '../src/lib/contracts.gen';
import { expectNoSeriousA11yViolations, fixture } from './journey-utils';

// J5 (plan §17): global search finds a player alias, a team alias and a match id. Every id and
// name is read from the committed fixture's search index.
const index = fixture<SearchIndex>('search/index.json');
const teamWithAlias = index.entries.find((e) => e.kind === 'team' && e.aliases.length > 0);
// Fixture players have no curated handle or pinned Steam name, so their account id is the name
// they are known by; a player with an alias (when the fixture has one) is preferred.
const player = index.entries.find((e) => e.kind === 'player' && e.aliases.length > 0) ?? index.entries.find((e) => e.kind === 'player');
const match = index.entries.find((e) => e.kind === 'match');

/** The shell search box once its island (client:idle) has hydrated. */
async function searchBox(page: Page) {
  await page.waitForFunction(() => document.getElementById('global-search')?.closest('astro-island')?.hasAttribute('ssr') === false, null, {
    timeout: 15_000,
  });
  return page.getByRole('combobox', { name: /Search players, teams/ });
}

test.describe('J5 global search', () => {
  test('a team alias, a player and a match id each open their page', async ({ page }) => {
    expect(teamWithAlias, 'fixture team with an alias').toBeDefined();
    expect(player, 'fixture player').toBeDefined();
    expect(match, 'fixture match').toBeDefined();
    if (!teamWithAlias || !player || !match) return;
    const alias = teamWithAlias.aliases[0] ?? '';

    // Team alias: the suggestion names the team and the alias that matched.
    await page.goto('/');
    let box = await searchBox(page);
    await box.fill(alias);
    const listbox = page.getByRole('listbox', { name: 'Search suggestions' });
    const teamOption = listbox.getByRole('option', { name: new RegExp(`${teamWithAlias.name}.*also known as ${alias}`) });
    await expect(teamOption).toBeVisible();
    await expect(box).toHaveAttribute('aria-expanded', 'true');
    await expectNoSeriousA11yViolations(page);
    // Keyboard: arrow down to the option, Enter opens it.
    await box.press('ArrowDown');
    await expect(teamOption).toHaveAttribute('aria-selected', 'true');
    await box.press('Enter');
    await expect(page).toHaveURL(new RegExp(`/team/${teamWithAlias.id}/$`));
    await expect(page.getByRole('heading', { level: 1, name: teamWithAlias.name })).toBeVisible();

    // Player: by alias (or account id) from the team page's shell.
    const term = player.aliases[0] ?? player.name;
    box = await searchBox(page);
    await box.fill(term);
    await listbox.getByRole('option', { name: new RegExp(player.name) }).first().click();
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
    await filters.getByLabel('Metric').selectOption('kda');
    await filters.getByLabel('Min games').selectOption('1');
    await expect(page).toHaveURL(/metric=kda/);
    const board = page.getByRole('table', { name: 'KDA leaderboard' });
    await expect(board.getByRole('row')).toHaveCount(26); // header + top 25
    await expect(board.locator('a[href*="/player/"]').first()).toBeVisible();

    await filters.getByLabel('Record').selectOption('duration');
    const record = page.getByRole('table', { name: 'Longest match record' });
    await expect(record.getByRole('cell', { name: 'Whole match' }).first()).toBeVisible();
    await expectNoSeriousA11yViolations(page);
    await record.locator('a[href*="/match/"]').first().click();
    await expect(page).toHaveURL(/\/match\/\d+\/$/);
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
