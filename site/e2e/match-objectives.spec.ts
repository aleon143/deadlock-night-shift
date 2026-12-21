import { expect, test } from '@playwright/test';
import { fixture } from './journey-utils';

interface MatchFile {
  sides: { side: 'amber' | 'sapphire'; team: { name: string } | null }[];
  objectives: {
    taken_by_side: 'amber' | 'sapphire';
    destroyed_s: { value: number | null };
  }[];
}

test('match: the objectives table names the team that took each objective', async ({
  page,
}) => {
  const m = fixture<MatchFile>('pages/match/40948993.json');
  test.skip(m.objectives.length === 0, 'fixture match has no objectives');
  const name = (side: 'amber' | 'sapphire') =>
    m.sides.find((s) => s.side === side)?.team?.name ??
    (side === 'amber' ? 'Amber' : 'Sapphire');
  await page.goto('/match/40948993/');
  const section = page.locator('section[aria-labelledby="objectives-title"]');
  await section.locator('summary').click();
  const table = section.getByRole('table', { name: 'Objectives' });
  await expect(
    table.getByRole('columnheader', { name: /^Taken by/ }),
  ).toBeVisible();
  await expect(
    table.getByRole('columnheader', { name: /^Lost by/ }),
  ).toBeVisible();
  const headers = await table.locator('thead th').allInnerTexts();
  const col = headers.findIndex((h) => /^taken by/i.test(h));
  const cells = await table
    .locator(`tbody tr > :nth-child(${col + 1})`)
    .allInnerTexts();
  const expected = m.objectives.map((o) =>
    o.destroyed_s.value === null
      ? 'Still standing'
      : `${name(o.taken_by_side)} ${o.taken_by_side === 'amber' ? 'Amber' : 'Sapphire'}`,
  );
  expect(cells.map((c) => c.replace(/\s+/g, ' ').trim()).sort()).toEqual(
    expected.sort(),
  );
});
