## Round 2 review

**One P2 remains. No new P1/P2 findings.**

### ER-1 — Partial · P2 remaining

`data/nightshift/series.csv:259`, `tests/build/test_pinned_inputs.py:97–112`, `src/dlns/discover/merge.py:224–231`

The standings are fixed. An in-memory rebuild confirms Buff Enjoyers won 2–1 and rank first in EU with one series win.

However, [the week 61 source](https://dlns-stats.co.uk/week/61) still lists Game 4. Replaying placeholder `-1797127013656` through discovery produces:

- One new unavailable Game 4, zero conflicts.
- `game-number-over-format` diagnostic, zero blocking errors.
- Exported unavailable count increases from zero to one.

Default discovery currently skips week 61, but an explicit historical reconciliation restores the spurious game. The new regression test checks only the committed registry.

**Smallest fix:** Hold placeholders exceeding a known series format for review and add a regression test replaying this candidate.

### ER-2 — Resolved

`site/src/pages/events/index.astro:21–23`

The visible note correctly explains that games without sides are included in counted games for player and hero statistics. Confirmed in rendered HTML. Open 1 has 63 counted games, including 48 without sides, plus one pending.

### Open 1 — Verified

`data/nightshift/events.csv:3`

Commit `15b27b3` correctly exports `EU;NA` at event level. All eight series remain regionless, with a single combined standings table, consistent with the owner decision.

### Verification

- 103 Python tests and 29 Vitest tests passed.
- Both registry states rebuilt and exported in memory.
- All 33 inferred regions agree with the opponent graph.
- Playwright and axe were not rerun.

Read-only review of `main...a570d66`.