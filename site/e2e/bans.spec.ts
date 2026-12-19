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
const [eventA, eventB] = eventIds.filter((id) => draftedBy(id) > 0).sort((a, b) => draftedBy(b) - draftedBy(a));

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
