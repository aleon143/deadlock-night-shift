/**
 * Performance budget guard (plan §16 phase 6, docs/performance.md): the JS a budgeted template
 * loads before any scrolling stays within 100 KB gzipped, and the Observable Plot chunk (about
 * 90 KB gzipped on its own) is never part of it: charts are `client:visible` islands that import
 * Plot lazily. Lighthouse CI (`npm run lhci`) measures the same budget with mobile emulation; this
 * spec keeps it in the required suite.
 */
import { gzipSync } from 'node:zlib';
import { expect, test } from '@playwright/test';
import { fixtureIds } from './journey-utils';

const BUDGET_BYTES = 100 * 1024;
const MOBILE = { width: 412, height: 823 };

/** The three templates Lighthouse CI audits (lighthouserc.cjs), at fixture ids. */
const pages = [
  { name: 'home', path: '/' },
  { name: 'match', path: `/match/${fixtureIds('match')[0]}/` },
  { name: 'player', path: `/player/${fixtureIds('player')[0]}/` },
];

for (const { name, path } of pages) {
  test(`${name}: initial JS ≤ 100 KB gzipped, no chart library`, async ({ page }) => {
    await page.setViewportSize(MOBILE);
    const scripts = new Map<string, number>();
    page.on('response', async (response) => {
      if (response.request().resourceType() !== 'script') return;
      const body = await response.body().catch(() => null);
      if (body) scripts.set(new URL(response.url()).pathname, gzipSync(body).length);
    });
    await page.goto(path, { waitUntil: 'networkidle' });

    const files = [...scripts.keys()];
    expect(files.length, 'the page loads its islands').toBeGreaterThan(0);
    expect(
      files.filter((f) => /\/plot\.[\w-]+\.js$/.test(f)),
      'Plot loads only when a chart scrolls into view',
    ).toEqual([]);
    const total = [...scripts.values()].reduce((sum, n) => sum + n, 0);
    expect(total, `JS on ${path}: ${files.join(', ')}`).toBeLessThanOrEqual(BUDGET_BYTES);
  });
}
