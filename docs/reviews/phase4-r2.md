## Round 1 verdicts

| Finding | Verdict | Evidence |
|---|---|---|
| P4-1 · P1 | **Resolved** | `head_to_head.py:171–186` applies the event boundary. Rebuilt all 535 matches in memory. Week 22 now shows 1–1, and week 46 excludes later meetings. |
| P4-2 · P2 | **Resolved** | `series.py:63–104` filters earlier games and clears counted results. Both cutoff regression tests passed. |
| P4-3 · P2 | **Resolved** | Python and TypeScript use the metric's `n`. Reproduced ten games with one recorded damage value. Both average and total correctly flag the sample. |
| P4-4 · P2 | **Resolved** | `EntityChip.svelte:104–112` compiles to side-specific focus selectors retaining the stripe and `--focus-ring`. J6 checks both. |
| P4-5 · P2 | **Resolved** | Executed `buildSearch` with `???`, `...` and `-_-`. All returned the correct player. J5 now exercises an alias explicitly. |
| P4-6 · P2 | **Resolved** | `hero-tables.ts:130–143` exposes Matches. Executing `trendRows` with denominators 6 and 40 preserved both values. |
| P4-7 · P2 | **Resolved** | Mounted both explorers in jsdom. Reset restored their tables after an earlier failure and after a delayed failure, with no remaining alert. |
| P4-8 · P2 | **Resolved** | `DataTable.svelte:132–157` renders notes independently of captions and associates them through `aria-describedby`. Verified all four caption/note combinations. |

## New findings

### P2 — Weekly rename conflicts with the latest registry

**`data/nightshift/events.csv:69`**

The rename covers weeks 1–66. Current `origin/main` (`ccde726`) also contains weeks 67 and 68 under their old names.

**Evidence** — A read-only three-way `git merge-file -p` against merge base `1892364` returned a conflict. The two additional events account for 13 games and eight series. Discovery preserves existing event names in `src/dlns/discover/merge.py:276–280`, so retaining those rows unchanged would leave inconsistent names.

**Smallest fix** — Incorporate the latest registry, preserve both additional events as `Night Shift #67` and `Night Shift #68`, and test every registered weekly name against `week_event()`. Preserve both branches' owner decisions when resolving the accompanying `docs/review-log.md` conflict.

### P2 — Missing player observations are displayed as missing games

**`site/src/components/DataTable.svelte:139`**  
**`site/src/components/LeaderboardsExplorer.svelte:181`**

The newly visible record disclosure labels `unrecorded` as games, although player records count individual player-match rows.

**Evidence** — With damage missing for all 12 players in one match, `recordsFromRows()` returned `unrecorded: 12`. The mounted component displayed “12 games without this stat”. The Python exporter uses the same counting rule. The contract explicitly defines this field as rows.

**Smallest fix** — Say “player performances” for player records and “matches” for duration. Add a regression covering multiple missing observations in one match.

### P2 — Unplayed historical series are labeled as results

**`src/dlns/export/head_to_head.py:181–186`**  
**`site/src/pages/series/[id].astro:45,120`**

The new fallback cutoff gives unplayed historical series a timestamp. The page still interprets every non-null cutoff as proof that the series was played.

**Evidence** — Reproduced the new `never-played-in-an-old-event` regression case. Its payload has `status: scheduled`, zero games and cutoff `2025-10-01T18:00:00Z`. The page consequently displays “Series result”, “Scheduled” and “Not played yet” together.

**Smallest fix** — Derive the result heading from series status and registered games independently of the history cutoff. Add a rendering regression for the existing scheduled historical case.

---

**Verification** — 76 targeted Python tests passed. All 285 rebuilt series payloads and the leaderboard payload passed contract validation. The `stageSuffix` checks passed. Browser-level Playwright and axe checks were not rerun. No files were edited.