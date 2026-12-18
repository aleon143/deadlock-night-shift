## Phase 6 review

**1 P1 and 9 P2 findings** against `main...HEAD` at `2113a74`. I recommend resolving these before the final merge.

### P1 — High

**1. `docs/operations.md:140–142` — Archive recovery can permanently lose a counted match.**

The instructions say to delete both the local payload and its release asset, then let the next sync fetch it again. However, `src/dlns/registry/fetch_state.py:81–88` selects only `pending_api` games. Re-enrichment skips missing payloads, and the subsequent build fails.

I verified that `due_games()` returns `[]` for eligible match `152324662`, even without fetch history.

**Fix:** Preserve a backup, obtain and validate the replacement payload before removing the durable copy, and document the status and retry-state changes required if a fresh API fetch is necessary.

### P2 — Medium

**2. `docs/operations.md:150–159` — Steam refresh can erase every pinned name.**

On a fresh checkout, `players.csv` contains no curated players and the archive is absent. `tools/refresh_assets.py:98–122` consequently discovers zero accounts and replaces the pinned file.

I reproduced the refresh with its writer intercepted. It would replace **396 names with zero**.

**Fix:** Require an archive pull before refreshing names and advise rejecting unexpected reductions in account coverage. Ideally, make the refresh command refuse an empty account set.

**3. `docs/operations.md:112–121` — Correcting a team's identity requires additional registry changes.**

Replacing a team in `games.csv` alone fails validation when the replacement is outside the series participants. I reproduced `team-not-in-series` by substituting Leviathan for AUSKR in the first game.

Additionally, adding a new discrepancy note as instructed fails `tests/registry/test_registry_source_notes.py:89–96`, which requires exactly the existing 17 match IDs.

**Fix:** Document updating the series participants, affected games and awarded winner together, and updating the audited discrepancy expectations when adding verified notes.

**4. `docs/metrics.md:66–72` — Pick-rate confidence intervals are documented incorrectly.**

The guide says pick rate has no interval. Both `src/dlns/export/metrics.py:247` and `site/src/lib/metrics.ts:352` calculate Wilson intervals, and `site/src/pages/hero/[id].astro:59` displays them.

The committed hero 1 fixture gives 3/15 picks with a 95% interval of approximately 7.05%–45.19%.

**Fix:** Include pick rate among the Wilson metrics. Retain the separate explanation that it has no low-sample flag and that mid-boss control has no interval.

**5. `docs/metrics.md:91–98` — The series-result definition omits format inference.**

There are 50 registered series with `unknown` format, including 48 completed series. `src/dlns/registry/series_result.py:61–89` infers BO1 from one eligible game and BO3 from two wins in at most three eligible games.

The documentation gives readers no way to reproduce those results from the registry.

**Fix:** Document both inference rules and the requirement that exactly one team reaches the win condition.

**6. `docs/metrics.md:26–27` — The statistical audit misclassifies three discrepancies.**

The guide describes all 17 disagreements as reversed sides. Counting `data/nightshift/source_notes.csv` gives 14 reversals and three different team identities, for matches `57604636`, `57615842` and `85800473`.

**Fix:** Use the same breakdown as `docs/research/cross-check-full.md`.

**7. `site/lighthouserc.cjs:24` — Lighthouse assertions and the published summary can disagree.**

LHCI's `median-run` selects one representative run using first contentful paint and interactive timing. `site/scripts/lhci-summary.mjs:22–29` independently calculates each metric's median.

I reproduced both outcomes using the installed LHCI assertion library.

| LCP runs (ms) | Summary median | Actual assertion |
|---|---:|---|
| 2200, 3000, 2300 | 2300 | Fail |
| 2700, 2200, 2800 | 2700 | Pass |

This can produce misleading failures and conceal regressions. The Lighthouse job itself is separate from the required `site` job, as planned.

**Fix:** Use `aggregationMethod: 'median'` and add a regression test covering divergent representative runs.

**8. `site/src/pages/event/[id].astro:59` and `site/e2e/j4-event-standings.spec.ts:30` — The new caption breaks J4 for regionless events.**

`standingsCaption(null)` now returns `Standings`, while J4 searches for `/standings$/` case-sensitively. That expression fails against the new caption.

Weeks 60–68 already have no registered region. Once a similar week becomes the newest counted event, the full-data journey can fail across all three viewports.

**Fix:** Use `/standings$/i` and explicitly exercise an event with no region, including its date-only subtitle.

**9. `site/e2e/j2-matches-filters.spec.ts:64–69` — The revised player-filter test weakens existing coverage.**

The previous assertion checked every expected match link. The replacement checks row count and membership of whatever links remain.

The fixture player has matches `39915107` and `40937186`. Two rows linking to `39915107`, or a second row missing its match link, satisfy the new assertions.

**Fix:** Require one visible match link per row and compare distinct IDs against the expected paginated results. Preserve complete-set equality when all results fit on one page.

**10. `site/e2e/qa-sweep.spec.ts:82–98` — Keyboard QA stops before much of the page and misses obscured focus.**

The sweep checks only 20 tab stops after skipping the header. The existing fixture build's matches page contains 60 main-content links, and the player page for `409056238` contains 43. Later controls receive no coverage. The visibility calculation also ignores horizontal position and sticky-header occlusion.

**Fix:** Traverse until focus exits or cycles, with a safety bound, and check horizontal viewport intersection and actual visibility beneath sticky elements.

### Verification

- **51 passed** in the glossary coverage and metric test suites.
- All **35 mapped test functions** were present in offline pytest collection.
- Verified that the 404 recovery links and search index helper resolve under `/deadlock-night-shift/`.
- Found no introduced Steam personal-profile fields or missing dlns-stats attribution in the reviewed payloads, screenshots and site templates.

I did not rerun Lighthouse, the complete Playwright suite or the network cross-check because those generate files or require external access. The full archive was absent from this worktree. I used read-only checks, existing build output and in-memory reproductions. No files were modified.