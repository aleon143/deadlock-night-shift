# records-page review, round 2

## Earlier findings

- **resolved**: Total rankings still expose and fetch for an inapplicable Min games filter
  With mode=total&min=30 and mocked HTTP 503 responses, the ranking rendered without a Min games control, pill or facts request. Switching to Average restored 30 and requested facts.
- **resolved**: Phone filter expansion skips the newly revealed controls in keyboard order
  Mounted the explorer and confirmed the disclosure precedes the first revealed control in DOM order. The new 375 px Playwright regression test checks that pressing Enter then Tab focuses Event.
- **resolved**: Compare percentile bars lose the metric's sample size along with the warning
  With damage missing from one of two fixture games, the damage percentile displayed “rank 63 of 74 · 1 game” and win rate displayed “rank 43 of 74 · 2 games”. The regression test covers differing sample sizes.

No medium-or-higher priority issues found.

**Verification:** Reviewed all eight paths in the pinned fixes diff against the plan and owner decisions. Ran in-memory Svelte and jsdom checks covering 96 statistic, mode and threshold combinations, failed-request recovery and metric sample sizes. Full Playwright and axe runs were skipped in the read-only sandbox. No medium-or-higher priority issues found.

Reviewed commit: `e6eaff8dd5594ed5b692f49fde19901ed54237f0` against `origin/main` (merge base `a24a2de245b4f65be6dd02e0c24974bfa17ba2f6`)
