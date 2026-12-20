import { expect, test, type Page } from '@playwright/test';
import type { FactsPlayerMatch, PagePlayers } from '../src/lib/contracts.gen';
import { expectNoSeriousA11yViolations, fixture, waitForIslands } from './journey-utils';

// J8 (plan §17): open a player, compare with a second player, change the scope, copy the URL,
// reload it in a new page: same players, scope and numbers.
const facts = fixture<FactsPlayerMatch>('facts/player_match.json');
const players = fixture<PagePlayers>('pages/players.json').rows;
const byGames = [...players].sort((x, y) => y.games - x.games || x.player.account_id - y.player.account_id);
const eventsOf = (id: number) => new Set(facts.rows.filter((row) => row.account_id === id).map((row) => row.event_id));

/** The busiest player, and a second player sharing an event with them, so both have games in it. */
function pickPair() {
  const [first, ...rest] = byGames;
  if (!first) throw new Error('fixture has no players');
  const mine = eventsOf(first.player.account_id);
  for (const row of rest) {
    const event = facts.dimensions.events.find((e) => mine.has(e.event_id) && eventsOf(row.player.account_id).has(e.event_id));
    if (event) return { A: first.player, B: row.player, sharedEvent: event };
  }
  throw new Error('no two fixture players share an event');
}
const { A, B, sharedEvent } = pickPair();

/** Everything the comparison shows that must survive a reload. */
async function snapshot(page: Page) {
  const table = page.getByRole('table', { name: `${A.name} vs ${B.name}` });
  await expect(table).toBeVisible();
  return {
    table: await table.locator('tbody').innerText(),
    bars: await page.getByTestId('compare-percentiles').innerText(),
    gamesA: await page.getByTestId('compare-games-a').innerText(),
    gamesB: await page.getByTestId('compare-games-b').innerText(),
  };
}

test.describe('J8 compare two players', () => {
  test('the percentile glossary entry calls 10 games the adjustable default, not a fixed rule', async ({ page }) => {
    await page.goto('/glossary/#percentile');
    const entry = page.locator('#percentile').first();
    await expect(entry).toContainText('10 by default, adjustable');
    await expect(entry).not.toContainText('at least 10 games');
    await page.goto('/compare/');
    await waitForIslands(page);
    await expect(page.getByRole('link', { name: "How it's counted" })).toHaveAttribute('href', /glossary\/#percentile$/);
  });


  test('player → compare → second player → scope → shared URL reloads the same view', async ({ page, context }) => {
    await page.goto(`/player/${A.account_id}/`);
    await page.getByRole('link', { name: `Compare ${A.name} with another player` }).click();
    await expect(page).toHaveURL(new RegExp(`/compare/\\?a=${A.account_id}$`));
    await waitForIslands(page);
    await expect(page.getByRole('heading', { level: 1, name: 'Compare players' })).toBeVisible();
    await expect(page.getByText('Choose a second player')).toBeVisible();

    // Pick player B with the keyboard through the search index.
    const picker = page.getByRole('combobox', { name: 'Player B' });
    await picker.fill(String(B.account_id));
    await expect(page.getByRole('listbox', { name: 'Player B suggestions' }).getByRole('option').first()).toBeVisible();
    await picker.press('ArrowDown');
    await picker.press('Enter');
    await expect(page).toHaveURL(new RegExp(`[?&]b=${B.account_id}`));
    await expect(page.getByRole('table', { name: `${A.name} vs ${B.name}` })).toBeVisible();
    // Default pool is 10 games: a player with fewer is not ranked yet (the fixture's players;
    // on a full export both players of the pair have more and are ranked).
    const fewest = Math.min(...[A, B].map((p) => players.find((r) => r.player.account_id === p.account_id)?.games ?? 0));
    // The caption states the threshold only: no player count, since the scope total includes
    // players under the pool (Clarity CLR-1, regression of P5-1).
    const note = page.locator('#compare-stats-note');
    await expect(note).toHaveText('Percentiles need 10+ games');
    await expect(note).not.toContainText(/\d+ players/);
    const unranked = page.getByTestId('compare-percentiles').getByText('Under 10 games');
    if (fewest < 10) await expect(unranked.first()).toBeVisible();
    else await expect(unranked).toHaveCount(0);

    // Change the scope: one shared event and a pool of 1+ games.
    const scope = page.getByRole('search', { name: 'Comparison scope' });
    await scope.getByLabel('Event', { exact: true }).selectOption(sharedEvent.event_id);
    await scope.getByLabel('Percentile pool').selectOption('1');
    await expect(page).toHaveURL(new RegExp(`event=${sharedEvent.event_id}`));
    await expect(page).toHaveURL(/min=1/);
    await expect(page.getByTestId('compare-percentiles').getByText(/\d+(st|nd|rd|th) percentile/).first()).toBeVisible();
    // Ranked with a pool of 1+, yet under 10 games: each value still says "low sample" in text.
    const winRateRow = page.getByRole('table', { name: `${A.name} vs ${B.name}` }).getByRole('row', { name: /^Win rate/ });
    await expect(winRateRow).toContainText('low sample');
    await expect(page.getByTestId('compare-percentiles').getByText(/low sample \(\d+ games?\)/).first()).toBeVisible();
    const scopedGames = facts.rows.filter((row) => row.account_id === A.account_id && row.event_id === sharedEvent.event_id).length;
    await expect(page.getByTestId('compare-games-a')).toHaveText(String(scopedGames));
    const before = await snapshot(page);
    await expectNoSeriousA11yViolations(page);

    // "Copy" the URL and open it in a fresh page.
    const url = page.url();
    const fresh = await context.newPage();
    await fresh.goto(url);
    await waitForIslands(fresh);
    const scopeAgain = fresh.getByRole('search', { name: 'Comparison scope' });
    await expect(scopeAgain.getByLabel('Event', { exact: true })).toHaveValue(sharedEvent.event_id);
    await expect(scopeAgain.getByLabel('Percentile pool')).toHaveValue('1');
    expect(await snapshot(fresh)).toEqual(before);
    await fresh.close();
  });

  test('missing or unknown ids show an empty state, not an error', async ({ page }) => {
    await page.goto('/compare/');
    await waitForIslands(page);
    await expect(page.getByText('Choose two players')).toBeVisible();
    await expectNoSeriousA11yViolations(page);

    await page.goto(`/compare/?a=${A.account_id}&b=4242`);
    await waitForIslands(page);
    await expect(page.getByText('No player with account id 4242')).toBeVisible();
    await expect(page.getByRole('table', { name: /vs/ })).toHaveCount(0);
  });

  test('the nav links to the comparison and the picker clears a player', async ({ page }) => {
    await page.goto(`/compare/?a=${A.account_id}&b=${B.account_id}`);
    await waitForIslands(page);
    await expect(page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Compare' })).toHaveAttribute('aria-current', 'page');
    await page.getByRole('button', { name: 'Clear Player B' }).click();
    await expect(page).toHaveURL(new RegExp(`/compare/\\?a=${A.account_id}$`));
    await expect(page.getByText('Choose a second player')).toBeVisible();
  });

  test('two accounts sharing a handle are told apart by account id', async ({ page }) => {
    // The fixture has no shared handle; the live data has (two "Mayonese"). Rename B to A's
    // handle in the search index the picker loads, then check the suggestions.
    await page.route('**/data/search/index.json', async (route) => {
      const response = await route.fetch();
      const index = (await response.json()) as { entries: { kind: string; id: string; name: string }[] };
      for (const entry of index.entries) if (entry.kind === 'player' && entry.id === String(B.account_id)) entry.name = A.name;
      await route.fulfill({ response, json: index });
    });
    await page.goto(`/compare/?a=${A.account_id}`);
    await waitForIslands(page);
    const picker = page.getByRole('combobox', { name: 'Player B' });
    await picker.fill(A.name);
    const options = page.getByRole('listbox', { name: 'Player B suggestions' }).getByRole('option');
    await expect(options.filter({ hasText: `${A.name} (${A.account_id})` })).toHaveCount(1);
    await expect(options.filter({ hasText: `${A.name} (${B.account_id})` })).toHaveCount(1);

    // The comparison itself, in the gallery state with one handle for both accounts.
    await page.goto('/dev/components/');
    const card = (title: string) => page.locator('.card').filter({ has: page.getByRole('heading', { level: 3, name: title, exact: true }) });
    const twins = card('Compare explorer · two accounts with one handle');
    await twins.scrollIntoViewIfNeeded();
    const table = twins.getByRole('table', { name: /^Sample Twin \(\d+\) vs Sample Twin \(\d+\)$/ });
    await expect(table).toBeVisible();
    const headers = (await table.getByRole('columnheader').allTextContents()).slice(1).map((h) => h.trim());
    expect(headers).toEqual([expect.stringMatching(/^Sample Twin \(\d+\)/), expect.stringMatching(/^Sample Twin \(\d+\)/)]);
    expect(new Set(headers).size).toBe(2);
    const bars = twins.getByRole('list', { name: 'Win rate percentiles' });
    await expect(bars.getByRole('listitem')).toHaveText([/^Sample Twin \(\d+\)/, /^Sample Twin \(\d+\)/]);
    await expect(twins.getByRole('table', { name: /^Sample Twin \(\d+\): hero pool$/ })).toHaveCount(2);

    const twinPicker = card('Player picker · two players with one handle');
    await twinPicker.scrollIntoViewIfNeeded();
    await expect(twinPicker.getByRole('option')).toHaveText([/Sample Twin \(914913299\)/, /Sample Twin \(1217629348\)/]);
  });
});
