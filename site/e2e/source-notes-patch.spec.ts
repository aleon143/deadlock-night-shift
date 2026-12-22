import { expect, test } from '@playwright/test';
import type { PagePlayer, PageSeries, SourceNotes } from '../src/lib/contracts.gen';
import { expectNoSeriousViolations, waitForIslands } from './entity-helpers';
import { FULL_DATA, fixture, fixtureIds } from './journey-utils';

// Phase 5 task 3: a disputed match shows its source note, coverage lists every note, a player's
// and a team's "By patch" table renders, and a first series' roster falls back to all games.
const notes = fixture<SourceNotes>('pages/source_notes.json').notes;
const DISPUTED = 40948993; // Week 4 EU finals g2: dlns-stats shows the sides reversed.

test.describe('source notes and per-patch trends', () => {
  test('coverage lists every note → the match page shows it', async ({ page }) => {
    const note = notes.find((n) => n.match_id === DISPUTED);
    if (!note) throw new Error('fixture lacks the disputed match');
    await page.goto('/coverage/');
    await waitForIslands(page);
    await expect(page.getByRole('heading', { level: 2, name: 'Where sources differ' })).toBeVisible();
    const table = page.getByRole('table', { name: 'Matches where dlns-stats differs' });
    await expect(table.locator('tbody tr')).toHaveCount(notes.length);
    for (const n of notes) {
      await expect(table.getByRole('link', { name: `Match ${n.match_id} on dlns-stats` })).toHaveAttribute('href', n.source_url);
    }
    await expectNoSeriousViolations(page);

    await expect(table.getByRole('row').filter({ hasText: `Match ${DISPUTED}` })).toContainText(`${note.amber_team?.name} vs ${note.sapphire_team?.name}`);
    await table.getByRole('link', { name: `Match ${DISPUTED}`, exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`/match/${DISPUTED}/$`));
    const shown = page.getByTestId('source-notes');
    await expect(shown.getByRole('note')).toContainText('dlns-stats differs');
    await expect(shown.getByRole('note')).toContainText(note.note);
    await expect(shown.getByRole('link', { name: `Match ${DISPUTED} on dlns-stats` })).toHaveAttribute('href', note.source_url);
    await expectNoSeriousViolations(page);

    await shown.getByRole('link', { name: 'Every match where sources differ' }).click();
    await expect(page).toHaveURL(/\/coverage\/#source-notes-title$/);
  });

  test('a match without a note shows none', async ({ page }) => {
    const other = fixtureIds('match').find((id) => !notes.some((n) => String(n.match_id) === id));
    await page.goto(`/match/${other}/`);
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    await expect(page.getByTestId('source-notes')).toHaveCount(0);
  });

  test("a player's and a team's By patch table renders", async ({ page }) => {
    const players = fixtureIds('player').map((id) => fixture<PagePlayer>(`pages/player/${id}.json`));
    const player = players.sort((a, b) => b.record.games - a.record.games)[0];
    if (!player) throw new Error('fixture has no player');
    await page.goto(`/player/${player.player.account_id}/`);
    await waitForIslands(page);
    await expect(page.getByRole('heading', { level: 2, name: 'By patch' })).toBeVisible();
    const table = page.getByRole('table', { name: 'By patch' });
    await expect(table.locator('tbody tr').first()).toBeVisible();
    const games = await table.locator('tbody tr td:nth-child(2)').allInnerTexts();
    expect(games.reduce((n, t) => n + Number(t.replace(/\D/g, '')), 0)).toBe(player.record.games);
    await expectNoSeriousViolations(page);

    const team = player.current_team;
    if (!team) throw new Error('fixture player has no team');
    await page.getByRole('link', { name: team.name }).first().click();
    await expect(page).toHaveURL(new RegExp(`/team/${team.team_id}/$`));
    await waitForIslands(page);
    await expect(page.getByRole('table', { name: 'By patch' }).locator('tbody tr').first()).toBeVisible();
    await expectNoSeriousViolations(page);
  });

  test("a first series' roster shows all counted games and says so", async ({ page }) => {
    test.skip(FULL_DATA, 'asserts the committed fixture slice');
    const series = fixture<PageSeries>('pages/series/shift06-apac-finals.json');
    await page.goto('/series/shift06-apac-finals/');
    await waitForIslands(page);
    const side = series.team_a;
    const roster = page.getByRole('table', { name: `${side.team.name} roster` });
    await expect(roster.locator('tbody tr')).toHaveCount(side.roster.length);
    await expect(roster).not.toContainText('No games in window');
    // The intro is one short line (the cutoff covers head-to-head and form only); each roster
    // caption says "all counted games" for a roster on the all-games fallback.
    const intro = page.getByTestId('series-scope');
    await expect(intro).toContainText('Head-to-head and form count only what started before');
    await expect(intro).not.toContainText('roster stats count only');
    await expect(intro.getByRole('link', { name: "How it's counted" })).toHaveAttribute('href', /glossary\/#series_result$/);
    await expect(roster).toHaveAccessibleDescription(/all counted games/);
    // The opponent came through the challenger the same night: the day is named once.
    await expect(page.getByRole('table', { name: `${series.team_b.team.name} roster` })).toHaveAccessibleDescription('Series players · earlier on 11 Dec 2026');
    await expectNoSeriousViolations(page);
  });
});
