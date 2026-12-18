/** Shared helpers for the journey specs (plan §17): fixture access, island hydration, axe. */
import { readFileSync, readdirSync } from 'node:fs';
import { resolve } from 'node:path';
import AxeBuilder from '@axe-core/playwright';
import { expect, type Page } from '@playwright/test';

/**
 * The data the preview server was built from: the committed fixture slice (playwright.config.ts),
 * or a full export when the QA config builds with DLNS_DATA_DIR (playwright.qa.config.ts).
 */
export const FIXTURE_DIR = resolve(process.cwd(), process.env.DLNS_DATA_DIR ?? 'tests/fixtures/data');

export function fixture<T>(path: string): T {
  return JSON.parse(readFileSync(resolve(FIXTURE_DIR, path), 'utf-8')) as T;
}

/** Ids of the per-entity files in `pages/<kind>/`, e.g. the match ids. */
export function fixtureIds(kind: string): string[] {
  return readdirSync(resolve(FIXTURE_DIR, 'pages', kind))
    .filter((name) => name.endsWith('.json'))
    .map((name) => name.slice(0, -'.json'.length));
}

/** Wait until every client:load island has hydrated (Astro drops the `ssr` attribute). */
export async function waitForIslands(page: Page) {
  await page.waitForFunction(() => document.querySelectorAll('astro-island[client="load"][ssr]').length === 0, null, {
    timeout: 15_000,
  });
}

/** Axe (WCAG 2.2 AA tags): no serious or critical violations on the current page. */
export async function expectNoSeriousA11yViolations(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
    .analyze();
  const serious = results.violations
    .filter((v) => v.impact === 'serious' || v.impact === 'critical')
    .map((v) => ({ id: v.id, help: v.help, targets: v.nodes.map((n) => n.target.join(' ')) }));
  expect(serious, `axe violations on ${page.url()}`).toEqual([]);
}
