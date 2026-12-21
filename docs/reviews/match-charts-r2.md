# match-charts review, round 2

## Earlier findings

- **resolved**: Standing objectives are incorrectly attributed as losses
  The heading is now Owner. All 187 standing objectives display Still standing without a taker link, including Tier2Lane1 owned by Abrahams Sapphire in match 40948993.
- **resolved**: The objectives test cannot detect attribution assigned to the wrong row
  The test compares complete objective, owner and taker tuples. All 26 objective-owner pairs in match 40948993 are unique, and reproducing the earlier 12-row misassignment now fails the comparison.
- **resolved**: Taken by team names lack the required entity links
  All 359 destroyed objectives link to the correct taking team's existing page. All 546 owner cells also link to the correct team page.

No medium-or-higher priority issues found.

**Verification:** Reviewed the pinned fixes and branch diffs, then checked all 546 rendered objective rows across 21 fixtures using JSDOM. The full Playwright and Vitest suites were not run in the read-only sandbox.

Reviewed commit: `3744ec91e864c9a4ddfd18aeee7a38256afb1f11` against `origin/main` (merge base `d909dc1a428427fe6362959ddd33d91c16345029`)
