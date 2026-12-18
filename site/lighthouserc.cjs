// Lighthouse CI: performance budgets for three templates (plan §16 phase 6, docs/performance.md).
// `npm run lhci` builds the site from the committed fixture first; LHCI_DIST and LHCI_URLS let
// a local run audit another build (the full-data measurement in docs/performance.md).
const urls = process.env.LHCI_URLS
  ? process.env.LHCI_URLS.split(',')
  : // The fixture's largest match and player pages.
    ['/', '/match/152324662/', '/player/409056238/'];

module.exports = {
  ci: {
    collect: {
      staticDistDir: process.env.LHCI_DIST ?? './dist',
      url: urls.map((u) => `http://localhost${u}`),
      numberOfRuns: Number(process.env.LHCI_RUNS ?? 3),
      settings: {
        // Lighthouse's default: Moto G Power emulation, simulated slow 4G, 4x CPU slowdown.
        formFactor: 'mobile',
        onlyCategories: ['performance', 'accessibility'],
        // GitHub's Ubuntu runners cannot start Chrome's sandbox as an unprivileged user.
        chromeFlags: process.env.CI ? '--no-sandbox' : '',
      },
    },
    assert: {
      // Each metric's own median, as scripts/lhci-summary.mjs prints it. 'median-run' would judge
      // one representative run, picked by FCP and TTI, which can disagree (Codex phase 6 r1).
      aggregationMethod: 'median',
      assertions: {
        // JS transferred (gzipped by the LHCI server), all scripts the page loads.
        'resource-summary:script:size': ['error', { maxNumericValue: 102400 }],
        'largest-contentful-paint': ['error', { maxNumericValue: 2500 }],
        'categories:accessibility': ['error', { minScore: 0.95 }],
      },
    },
    upload: { target: 'filesystem', outputDir: './.lighthouseci/reports' },
  },
};
