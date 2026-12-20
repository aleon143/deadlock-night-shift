## Round 4 verdicts

### P2 — Partial — Leaderboard low-sample rules

`src/dlns/export/glossary.json:317,327` correctly fixes totals. All five total boards now link to an entry showing “Flagged under 10 games.”

However, `site/src/components/LeaderboardsExplorer.svelte:142–149,222` replaces the previous explicit warning with glossary links that still contradict the average boards.

**Evidence:** With `?metric=kda&min=1`, all 25 fixture entries display low-sample badges, while the linked glossary says “No threshold.” Reproduced for all three per-minute averages too (`src/dlns/export/glossary.json:69,88,106,124`). Although those entries predate this branch, replacing the correct on-page explanation with these links introduces the discrepancy here.

**Smallest fix:** Clarify the leaderboard-specific warning threshold in those four entries, refresh fixtures and assert the linked wording at `min=1`.

### Resolved — Event standings explanation

`site/src/pages/event/[id].astro:47` links to `#standings`. The definition at `src/dlns/export/glossary.json:334–335` matches the ranking order and shared-rank rules in `src/dlns/export/standings.py:81–99`. Verified all three rendered fixture event pages.

## New findings

No additional P2+ findings.

**Verification:** 489 site unit tests and 43 targeted Python tests passed. Verified all six leaderboard metrics in both requested modes using the built component and jsdom. Playwright was not rerun.