import { expect, test } from '@playwright/test';
import type { FactsHeroMatch } from '../src/lib/contracts.gen';
import { fixture, waitForIslands } from './journey-utils';

// SLMN.GG bans on the heroes list: a Ban rate column and a note naming the drafted games in
// scope. The fixture's matches are all drafted, so the zero-draft path is covered in Vitest
// (metrics.test.ts) with hand-built facts, not here.
const facts = fixture<FactsHeroMatch>('facts/hero_match.json');
const draftedBy = (eventId?: string) =>
  facts.scope_matches.filter((m) => m.drafted === 1 && (eventId === undefined || m.event_id === eventId)).length;
const eventIds = [...new Set(facts.scope_matches.map((m) => m.event_id))];
const drafted = eventIds.filter((id) => draftedBy(id) > 0);
const eventA = drafted[0];
const eventB = drafted.find((id) => eventA !== undefined && draftedBy(id) !== draftedBy(eventA));

test.describe('heroes: ban rate', () => {
  test('shows the Ban rate column and a drafted-games note that follows the event filter', async ({ page }) => {
    expect(eventA && eventB && draftedBy(eventA) !== draftedBy(eventB), 'fixture has two events with different drafted counts').toBe(true);
    await page.goto('/heroes/');
    await waitForIslands(page);
    await expect(page.getByRole('columnheader', { name: /Ban rate/ })).toBeVisible();
    const note = page.locator('#heroes-ban-note');
    await expect(note).toHaveText(`Ban rate: share of games with a recorded draft (${draftedBy()})`);

    for (const eventId of [eventA, eventB]) {
      await page.goto(`/heroes/?event=${eventId}`);
      await waitForIslands(page);
      await expect(note).toHaveText(`Ban rate: share of games with a recorded draft (${draftedBy(eventId)})`);
    }
  });
});

// Pages: the draft strip, hero ban rate and "Banned most by", team bans, coverage line, credits.
const ORDERED_MATCH = 152324662;
const UNORDERED_MATCH = 39915107;
const BANNED_HERO = 6; // fixture hero with bans and banned_by rows
const BANS_TEAM = 'cloud9';

test.describe('match: draft strip', () => {
  test('a null draft shows the neutral empty state (gallery example)', async ({ page }) => {
    await page.goto('/dev/components/');
    const empty = page.getByText('No draft recorded', { exact: true });
    await expect(empty).toBeVisible();
    await expect(page.getByText('This game has no recorded draft.')).toBeVisible();
    await expect(page.getByText(/SLMN\.GG matches/)).toHaveCount(0);
  });

  test('an ordered draft shows banned heroes per team and numbered steps', async ({ page }) => {
    await page.goto(`/match/${ORDERED_MATCH}/`);
    const strip = page.getByRole('region', { name: 'Draft' });
    await expect(strip).toBeVisible();
    const rows = strip.locator('.row');
    await expect(rows).toHaveCount(2);
    for (let i = 0; i < 2; i++) {
      expect(await rows.nth(i).getByRole('link', { name: /^\d+\. Banned: / }).count()).toBeGreaterThanOrEqual(2);
    }
    await expect(rows.first().locator('.step').first().locator('.order')).toHaveText('1');
  });

  test('an unordered draft groups bans and picks with no step numbers', async ({ page }) => {
    await page.goto(`/match/${UNORDERED_MATCH}/`);
    const strip = page.getByRole('region', { name: 'Draft' });
    await expect(strip.getByRole('link', { name: /^Banned: / }).first()).toBeVisible();
    await expect(strip.getByRole('link', { name: /^Picked: / }).first()).toBeVisible();
    await expect(strip.locator('.order')).toHaveCount(0);
  });

  test('has no horizontal scroll at 375px', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 800 });
    for (const id of [ORDERED_MATCH, UNORDERED_MATCH]) {
      await page.goto(`/match/${id}/`);
      await expect(page.getByRole('region', { name: 'Draft' })).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    }
  });
});

test.describe('hero, team, coverage, glossary, credits', () => {
  test('hero page shows Ban rate and who banned the hero most', async ({ page }) => {
    await page.goto(`/hero/${BANNED_HERO}/`);
    await expect(page.getByText('Ban rate', { exact: true }).first()).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Banned most by' })).toBeVisible();
    await expect(page.getByText('Ban rate is not available')).toHaveCount(0);
  });

  test('team page shows the Bans section', async ({ page }) => {
    await page.goto(`/team/${BANS_TEAM}/`);
    await expect(page.getByRole('heading', { name: 'Bans', exact: true })).toBeVisible();
    await expect(page.getByRole('heading', { name: /^Bans by / })).toBeVisible();
    await expect(page.getByRole('heading', { name: /^Bans against / })).toBeVisible();
    await expect(page.getByText(/out of \d+ drafted games?/).first()).toBeVisible();
  });

  test('coverage shows the Drafts line', async ({ page }) => {
    await page.goto('/coverage/');
    await expect(page.getByText(/Drafts: \d+ of \d+ games, from SLMN\.GG/)).toBeVisible();
  });

  test('glossary lists Ban rate as available', async ({ page }) => {
    await page.goto('/glossary/');
    const entry = page.locator('#ban_rate');
    await expect(entry).toBeVisible();
    await expect(entry.getByText(/Unavailable/)).toHaveCount(0);
  });

  test('the footer and Data page credit SLMN.GG', async ({ page }) => {
    for (const path of ['/', '/data/']) {
      await page.goto(path);
      await expect(page.locator('footer a[href="https://dlns.slmn.gg"]').first()).toBeVisible();
    }
    // Credited twice: games dlns-stats does not list, and drafts.
    await expect(page.getByRole('main').getByRole('link', { name: 'SLMN.GG' })).toHaveCount(2);
  });
});
