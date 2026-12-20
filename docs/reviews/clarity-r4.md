## Round 3 verdict

**Resolved.** `site/src/components/LeaderboardsExplorer.svelte:102–105,222` uses the effective ranking mode. Verified all six boards in both requested modes, including the Games and KDA fallbacks.

## New findings

### P2 — Leaderboard glossary contradicts low-sample badges

`src/dlns/export/glossary.json:327` sets `low_sample_threshold` to `null`, rendering “Low sample — No threshold” at `site/src/pages/glossary/index.astro:76–77`.

Both implementations flag totals with fewer than 10 recorded games (`src/dlns/export/leaderboards.py:124`, `site/src/lib/leaderboards-model.ts:176`). All 25 fixture entries on each total board display the badge. KDA and per-minute averages show the same discrepancy with `min=1`.

**Smallest fix.** Set the total threshold to 10, distinguish ranking eligibility from low-sample warnings, clarify the affected average entries, refresh fixtures and assert the displayed rules.

### P2 — Event standings lose their ranking explanation

`site/src/pages/event/[id].astro:47,61–63` removes the ranking note and links to `#series_result`. That entry explains series outcomes but omits standings tiebreakers (`src/dlns/export/glossary.json:39–42`).

In `site/tests/fixtures/data/pages/event/ns-week-04.json:545–562`, Buff Enjoyers and Lotos both have zero series wins and −1 game difference. Their different ranks depend on game wins, the third criterion at `src/dlns/export/standings.py:81–88`.

**Smallest fix.** Extend the linked glossary entry with the ranking order and shared-rank rule. Refresh the fixture and add a regression assertion.

**Verification:** 489 site unit tests and 40 glossary coverage tests passed. Verified the built leaderboard component using jsdom. Playwright was not rerun.