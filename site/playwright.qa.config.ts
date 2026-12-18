import { defineConfig, devices } from '@playwright/test';

/**
 * Final QA pass (phase 6, Task 3): every journey and the QA sweep at phone, tablet and desktop
 * widths, on the fixture or on a full export.
 *
 *   npx playwright test -c playwright.qa.config.ts                          # fixture
 *   DLNS_DATA_DIR=/path/to/full-export npx playwright test -c playwright.qa.config.ts
 *
 * The specs read the same DLNS_DATA_DIR (e2e/journey-utils.ts, e2e/entity-helpers.ts), so their
 * expectations follow the data the server was built from. Not run in CI: `npm run test:e2e`
 * (playwright.config.ts) is the gate; this config is for the end-of-project pass.
 */
const PORT = Number(process.env.QA_PORT ?? 4373);
const DATA_DIR = process.env.DLNS_DATA_DIR ?? 'tests/fixtures/data';
const FULL = DATA_DIR !== 'tests/fixtures/data';

const viewports = [
  { name: 'phone-375', width: 375, height: 812 },
  { name: 'tablet-768', width: 768, height: 1024 },
  { name: 'desktop-1280', width: 1280, height: 800 },
];

export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  retries: 0,
  reporter: [['list'], ['json', { outputFile: 'test-results/qa-report.json' }]],
  use: { baseURL: `http://localhost:${PORT}`, trace: 'retain-on-failure' },
  // The screenshot spec writes docs/gallery.png; fixture-data asserts the fixture itself.
  testIgnore: FULL ? [/screenshot\.spec\.ts/, /fixture-data\.spec\.ts/] : [/screenshot\.spec\.ts/],
  projects: viewports.map((v) => ({
    name: v.name,
    use: {
      ...devices['Desktop Chrome'],
      viewport: { width: v.width, height: v.height },
      hasTouch: v.width < 1024,
    },
  })),
  webServer: {
    command: `DLNS_DATA_DIR=${DATA_DIR} npm run build && npx astro preview --port ${PORT} --ignore-lock`,
    url: `http://localhost:${PORT}/`,
    reuseExistingServer: false,
    timeout: 300_000,
  },
});
