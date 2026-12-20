## Round 1 verdicts

All eight original findings are **resolved** by `357ddc5`.

| # | Verdict | Evidence |
|---|---|---|
| 1 | Resolved | `site/src/components/CompareExplorer.svelte:91` shows the selected threshold without claiming a population count. |
| 2 | Resolved | `site/src/components/DataTable.svelte:524–529` gives loss text 5.04:1 contrast on hovered rows and 4.73:1 on hovered zebra rows. |
| 3 | Resolved | `site/src/pages/events/index.astro:22` restores the unknown-sides clarification. `site/e2e/j4-event-standings.spec.ts:61` asserts it. |
| 4 | Resolved | `site/src/components/first-meeting.ts:10` requires zero earlier series and games. `site/src/pages/series/[id].astro:187–205` preserves the history link. All six first-meeting fixtures retain it. |
| 5 | Resolved | `site/src/pages/series/[id].astro:172`, `site/src/components/LatestEventPanel.astro:46–56` and `site/src/pages/team/[id].astro:53–68` cover the requested displays. The team page is the sole consumer of `headToHeadRows()` from `entity-tables.ts:900–909`. Both W–L columns receive the correct treatment across all nine rendered team fixtures. Event standings remain neutral per ruling. |
| 6 | Resolved | `site/src/components/LeaderboardsExplorer.svelte:222` follows the selected metric. Both team pages implement the agreed qualification and anchor at `site/src/pages/team/[id].astro:96` and `site/src/pages/teams/index.astro:15`. |
| 7 | Resolved | `site/src/styles/base.css:133,177,208–217,327,335` and `site/src/components/DataTable.svelte:522` derive the treatments from tokens. |
| 8 | Resolved | `site/e2e/results-colour.spec.ts:62–76,98–109` checks the actual Winner column against fixture data and requires all four recent-form outcomes. |

## New findings

### P2 — Compare’s glossary link contradicts adjustable percentile pools

`site/src/components/CompareExplorer.svelte:137` links to `#percentile`, whose definition at `src/dlns/export/glossary.json:300` states that players need at least 10 games. The calculation uses the selected minimum at `site/src/lib/compare.ts:258`.

**Evidence.** With fixture accounts `298155885` and `409056238`, setting `min=1` produces the 56th percentile for both seven-game players, with a pool of 55. Setting `min=10` produces an empty pool. The linked definition describes only the latter setting.

**Smallest fix.** Describe 10 games as the adjustable default in the glossary, refresh the fixture export and assert the distinction in J8.

### P2 — Events omits unavailable games from its visible exclusion rules

`site/src/pages/events/index.astro:22` lists pending, forfeited and rejected games. `site/src/lib/entity-tables.ts:381` also includes unavailable games in “Not in stats.”

**Evidence.** `data/nightshift/games.csv:312–313,399,532` contains four unavailable games. Weeks 46, 57 and 66 have respectively two, one and one excluded games, all unavailable. The visible explanation omits the sole exclusion reason for these events.

**Smallest fix.** Restore “unavailable” in the visible sentence and update `site/e2e/j4-event-standings.spec.ts:62` and `site/e2e/clarity-text.spec.ts:87–89` accordingly.

**Verification:** 183 targeted unit tests passed. I inspected the existing rendered fixture pages and independently reproduced the contrast and percentile calculations. I did not rerun the browser suite under the read-only sandbox.