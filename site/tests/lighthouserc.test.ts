import { createRequire } from 'node:module';
import { describe, expect, it } from 'vitest';
import { median } from '../scripts/lhci-median.mjs';

// Codex phase 6 r1: the Lighthouse assertions must use each metric's median, the number
// scripts/lhci-summary.mjs prints, not one representative run picked by FCP and TTI.
const require = createRequire(import.meta.url);
const config = require('../lighthouserc.cjs') as {
  ci: { assert: { aggregationMethod: string; assertions: Record<string, unknown> } };
};
const { getAllAssertionResults } = require('@lhci/utils/src/assertions.js') as {
  getAllAssertionResults: (options: unknown, lhrs: unknown[]) => unknown[];
};

/** A minimal Lighthouse result whose representative-run metrics are set apart from its LCP. */
const lhr = (lcp: number, fcp: number) => ({
  requestedUrl: 'http://localhost/x/',
  finalUrl: 'http://localhost/x/',
  categories: {},
  audits: {
    'largest-contentful-paint': { id: 'largest-contentful-paint', numericValue: lcp, score: 0.5 },
    'first-contentful-paint': { numericValue: fcp },
    interactive: { numericValue: fcp },
  },
});

const lcpOnly = {
  aggregationMethod: config.ci.assert.aggregationMethod,
  assertions: { 'largest-contentful-paint': config.ci.assert.assertions['largest-contentful-paint'] },
};

describe('lighthouserc assertions', () => {
  it('aggregate each metric by its median', () => {
    expect(config.ci.assert.aggregationMethod).toBe('median');
  });

  it('pass when the LCP median is under the limit, whichever run is representative', () => {
    // The median FCP run has the worst LCP: 'median-run' would fail on 3000 ms.
    const runs = [lhr(2200, 900), lhr(3000, 1000), lhr(2300, 1100)];
    expect(getAllAssertionResults(lcpOnly, runs)).toHaveLength(0);
  });

  it('fail when the LCP median is over the limit, whichever run is representative', () => {
    const runs = [lhr(2700, 900), lhr(2200, 1000), lhr(2800, 1100)];
    expect(getAllAssertionResults(lcpOnly, runs)).not.toHaveLength(0);
  });

  it('the summary median equals the one LHCI asserts on, for odd and even run counts', () => {
    for (const runs of [[2200, 3000, 2300], [2700, 2200, 2800], [2000, 2800], [2600, 2400, 2500, 2700]]) {
      const lhrs = runs.map((lcp, i) => lhr(lcp, 900 + i * 100));
      const passes = getAllAssertionResults(lcpOnly, lhrs).length === 0;
      expect(passes, `runs ${runs.join(', ')}`).toBe(median(runs) <= 2500);
    }
    expect(median([2000, 2800])).toBe(2400);
  });
});
