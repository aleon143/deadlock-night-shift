import { expect, test } from '@playwright/test';
import { fixture } from './journey-utils';

type Side = 'amber' | 'sapphire';
interface MatchFile {
  sides: { side: Side; team: { name: string; team_id: string } | null }[];
  objectives: { name: string; lost_by_side: Side; taken_by_side: Side; destroyed_s: { value: number | null } }[];
}

const m = fixture<MatchFile>('pages/match/40948993.json');
const team = (side: Side) => m.sides.find((s) => s.side === side)?.team ?? null;
const label = (side: Side) => `${team(side)?.name ?? ''} ${side === 'amber' ? 'Amber' : 'Sapphire'}`.trim();
const flat = (s: string) => s.replace(/\s+/g, ' ').trim();

test('match: the objectives table names the team that took each objective', async ({ page }) => {
  test.skip(m.objectives.length === 0, 'fixture match has no objectives');
  await page.goto('/match/40948993/');
  const section = page.locator('section[aria-labelledby="objectives-title"]');
  await section.locator('summary').click();
  const table = section.getByRole('table', { name: 'Objectives' });
  const headers = (await table.locator('thead th').allInnerTexts()).map((h) => h.toLowerCase());
  const at = (name: string) => headers.findIndex((h) => h.startsWith(name)) + 1;
  const [objCol, takenCol, ownerCol] = [at('objective'), at('taken by'), at('owner')];
  expect(Math.min(objCol, takenCol, ownerCol)).toBeGreaterThan(0);

  // Whole rows: objective name, owner and taker together, so a taker on the wrong row fails.
  const rows = table.locator('tbody tr');
  const seen: string[] = [];
  for (let i = 0; i < (await rows.count()); i++) {
    const r = rows.nth(i);
    const cell = (c: number) => r.locator(`> :nth-child(${c})`);
    seen.push(
      [flat(await cell(objCol).innerText()).split(' ').pop(), flat(await cell(ownerCol).innerText()), flat(await cell(takenCol).innerText())].join(' | '),
    );
    // Destroyed objectives link the taking team to its page; standing ones read "Still standing".
    const taken = flat(await cell(takenCol).innerText());
    if (taken !== 'Still standing') await expect(cell(takenCol).getByRole('link')).toHaveCount(1);
  }
  const expected = m.objectives.map((o) =>
    [o.name, label(o.lost_by_side), o.destroyed_s.value === null ? 'Still standing' : label(o.taken_by_side)].join(' | '),
  );
  expect(seen.sort()).toEqual(expected.sort());
  await expect(table.getByRole('columnheader', { name: /^Lost by/i })).toHaveCount(0);
});
