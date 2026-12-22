# MVP review, round 1 (Claude, Codex out of usage)

Commit 6645017 against `origin/main`.

## Findings

### F1. P2: No Python test covers the path from the raw payload to the exported MVP counts

`src/dlns/build/rows.py:207`, `src/dlns/export/mvp.py:147`, `src/dlns/export/leaderboards.py:128`

Six deliberate breakages (the rank never stored; player counts of estimates and of series wrong in
three ways; the board's estimates always 0; players without an MVP listed) each left the Python
suite green. The browser tests read the committed fixture, so they notice only once it is
regenerated.

**Smallest fix:** assert the stored ranks of the committed payload, unit-test `player_mvps`, and
assert the exported board from a database with a game pick and an estimate.

### F2. P3: The MVP board's note says "Every player"

`site/src/components/LeaderboardsExplorer.svelte:175`. Players without an MVP are left out.

### F3. P3: README promises an MVP for every series

`README.md:38`. The 5 series of 312 without a result have none.

## Verified

Recomputed from the raw payloads and the registry: 582 match MVPs (453 picks, 129 estimates) and
312 series, no mismatch; every player page's counts and the 25 board rows; 319 of 453 (70.4%),
89% in the top three, 90% and 54% by gap; Python and TypeScript boards equal in six scopes;
exports valid against 1.9.0; no overflow or axe violation at 320, 390 and 1280 px; no unlabelled
estimate.

Findings: 1 at P2 or higher.
