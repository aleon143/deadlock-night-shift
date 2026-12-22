# MVP review, round 2 (a fresh Claude reviewer, at the owner's request)

`origin/main...a61a3de`.

## Findings

### F1. P2: No Python test covers the exported series MVP

`src/dlns/export/series.py:144`, `src/dlns/export/players.py:63`

The toy series is in progress, so every toy export has no series MVP. Exporting `mvp: null` for
every series, or 0 series MVPs for every player, left the whole Python suite green.

**Smallest fix:** complete the toy series in `test_export_counts_picks_and_estimates` and assert
the series page's MVP and the player's counts.

## Round 1

F1 partial (see above), F2 and F3 resolved.

## Verified

582 match and 312 series MVPs recomputed with no mismatch; every page that lists a series agrees;
all player counts; the MVP board equal in Python and TypeScript in 36 scopes; the documented
agreement figures except the held-out 69.5%; regenerated types identical; no unrelated fixture
change; 11 pages at 320, 390 and 1280 px without a serious accessibility problem.

Findings: 1 at P2 or higher.
