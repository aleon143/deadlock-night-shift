import { expect, test } from '@playwright/test';
import { readdirSync } from 'node:fs';

// Playwright builds with DLNS_DATA_DIR=tests/fixtures/data. The served data must be exactly the
// fixture, even when a full export sits in public/data (Codex phase 3 r1).
test('the build serves only the fixture data', async ({ request }) => {
  const fixtureMatches = new Set(readdirSync('tests/fixtures/data/pages/match'));
  expect(fixtureMatches.has('100459284.json')).toBe(false);
  const outside = await request.get('/data/pages/match/100459284.json');
  expect(outside.status()).toBe(404);
  const inside = await request.get(`/data/pages/match/${[...fixtureMatches][0]}`);
  expect(inside.ok()).toBe(true);
});
