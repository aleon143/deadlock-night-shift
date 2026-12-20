import AxeBuilder from '@axe-core/playwright';
import { existsSync, readdirSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { expect, type Page } from '@playwright/test';

/** The data directory the preview server was built from (playwright.config.ts uses the fixture). */
export const DATA_DIR = resolve(process.cwd(), process.env.DLNS_DATA_DIR ?? 'tests/fixtures/data');

/** Whether the export wrote this page file or folder into the data directory. */
export const hasPages = (relative: string): boolean => existsSync(join(DATA_DIR, 'pages', relative));

/** Ids of the per-entity files in pages/<kind>/, sorted. */
export function idsOf(kind: string): string[] {
  const dir = join(DATA_DIR, 'pages', kind);
  if (!existsSync(dir)) return [];
  return readdirSync(dir)
    .filter((f) => f.endsWith('.json'))
    .map((f) => f.slice(0, -5))
    .sort();
}

/** Wait until every island on the page has hydrated (client:visible ones once scrolled to).
 *  Islands inside a closed disclosure are not visible and hydrate when it opens, so skip them. */
export async function waitForIslands(page: Page) {
  await page.evaluate(async () => {
    for (let y = 0; y < document.body.scrollHeight; y += 600) {
      window.scrollTo(0, y);
      await new Promise((r) => setTimeout(r, 50));
    }
    window.scrollTo(0, 0);
  });
  await page.waitForFunction(() => document.querySelectorAll('astro-island[ssr]:not(details:not([open]) astro-island)').length === 0, null, { timeout: 15_000 });
}

/** Fails on axe violations of serious or critical impact (WCAG 2.2 AA tags). */
export async function expectNoSeriousViolations(page: Page) {
  await waitForIslands(page);
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  const serious = results.violations
    .filter((v) => v.impact === 'serious' || v.impact === 'critical')
    .map((v) => ({ id: v.id, help: v.help, targets: v.nodes.map((n) => n.target.join(' ')) }));
  expect(serious).toEqual([]);
}
