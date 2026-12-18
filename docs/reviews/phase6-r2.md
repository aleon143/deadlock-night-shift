# Phase 6 — Round 2 review

Reviewed `main...HEAD` at `af1bb14`, including the ten round 1 resolutions and the settled owner decisions.

**1 P1 and 5 P2 findings remain.** I recommend another revision before the final merge.

## Round 1 verdicts

| Finding | Verdict | Evidence |
|---|---|---|
| P6-1 | **Resolved** | `docs/operations.md:148–166` preserves the durable copy and specifies the retry-state changes. I verified that match `152324662` becomes due after the documented reset. |
| P6-2 | **Partial** | `tools/refresh_assets.py:138–154` prevents empty or reduced input account sets. An empty API response can still erase all 396 names. |
| P6-3 | **Resolved** | `docs/operations.md:117–127` covers series participants, other games, awarded winners and the pinned source-note expectations. |
| P6-4 | **Resolved** | `docs/metrics.md:67–75` correctly documents pick-rate Wilson intervals and the low-sample exemption. |
| P6-5 | **Resolved** | `docs/metrics.md:94–101` agrees with the BO1 and BO3 inference rules and single-winner requirement. |
| P6-6 | **Resolved** | `docs/metrics.md:26–28` matches all 17 registry notes. I verified the 14 reversals and three team-identity discrepancies. |
| P6-7 | **Partial** | `site/lighthouserc.cjs:26` fixes both original three-run examples. The summary still disagrees with LHCI for even run counts. |
| P6-8 | **Resolved** | `site/e2e/j4-event-standings.spec.ts:30` accepts regionless captions. The helper tests cover both the caption and date-only subtitle. |
| P6-9 | **Partial** | `site/e2e/j2-matches-filters.spec.ts:69–76` rejects duplicate IDs across rows and restores full-set equality, but accepts hidden links and duplicate links within a row. |
| P6-10 | **Partial** | `site/e2e/qa-sweep.spec.ts:87–119` improves traversal and occlusion detection. Its focus-indicator assertion still accepts a permanent decorative shadow. |

## Outstanding findings

### P2 — P6-2: A successful but incomplete Steam response can erase pinned names

`tools/refresh_assets.py:143–154`

The guard compares previously pinned accounts with the accounts discovered locally. It never checks the names returned by the API before replacing the file.

**Evidence:** I supplied all 396 existing account IDs, mocked the API response as `[]` and intercepted the writer. The refresh reported success and attempted to replace 396 names with zero. A partial response or blank persona names can cause smaller losses.

**Smallest fix:** Compare the existing pinned IDs with the resulting `pinned.names` before writing. Reject unexpected losses unless explicitly allowed. Add offline regression tests for empty and partial successful responses. Document the archive prerequisite in the refresh section of `docs/operations.md`.

### P2 — P6-7: Even-run Lighthouse summaries disagree with assertions

`site/scripts/lhci-summary.mjs:22`, `site/lighthouserc.cjs:14`

The summary selects the upper middle value for even samples. LHCI averages the two middle values. The configurable `LHCI_RUNS` accepts even counts.

**Evidence:** I exercised the installed assertion library and the actual summary calculation.

| LCP runs (ms) | Summary | LHCI median | Assertion |
|---|---:|---:|---|
| 2200, 3000, 2300 | 2300 | 2300 | Pass |
| 2700, 2200, 2800 | 2700 | 2700 | Fail |
| 2000, 2800 | 2800 | 2400 | Pass |

**Smallest fix:** Average both middle values for even samples. Exercise the shared summary calculation in `site/tests/lighthouserc.test.ts` alongside LHCI. Update `docs/performance.md:17–18`, which still describes the previous median-run behavior.

### P2 — P6-9: The player-filter journey still accepts unusable match links

`site/e2e/j2-matches-filters.spec.ts:69–76`

`new Set(links).size === 1` establishes one distinct ID per row. It permits multiple identical anchors, and `querySelectorAll` includes hidden anchors.

**Evidence:** I mounted the explorer with the committed fixture, duplicated the `40937186` anchor and hid the `39915107` anchor. The revised assertions still passed. The original visibility assertion would have caught the hidden link.

**Smallest fix:** Require exactly one match anchor per row and assert its visibility. Retain the distinct-ID and complete-set checks. For multipage results, compare against the expected first 25 matches in default order.

### P2 — P6-10: Newly focusable table regions lack a visible focus indicator

`site/src/components/DataTable.svelte:159,300–306`, `site/e2e/qa-sweep.spec.ts:110`

The scroll wrapper is now a keyboard stop. Its scoped `.scroll` rule sets `box-shadow: var(--lit-edge)`, overriding the global `:focus-visible` shadow. The remaining outline is transparent outside forced-colors mode.

**Evidence:** The compiled fixture CSS contains `.scroll.svelte-b78yyc` with the permanent inset shadow. That selector has higher specificity than the global `:focus-visible` rule. The QA sweep accepts any non-`none` shadow, so the unchanged decorative edge passes as a focus ring.

This affects keyboard navigation across DataTable instances, including tables with no other interactive controls.

**Smallest fix:** Add a scoped `.scroll:focus-visible` rule using `var(--focus-ring)`. Add a keyboard regression test that distinguishes the focused appearance from the unfocused decorative shadow.

## New findings

### P1 — Failed deferred requests silently present incomplete sorted results

`site/src/components/MatchesExplorer.svelte:59–65,129–157`, `site/src/components/PlayersExplorer.svelte:78–89,138–153`

Both explorers suppress the rows error in the default filter state. Sorting and pagination remain available over the embedded subset, while the sample-size labels describe the entire dataset.

The owner-approved initial rendering works. The failure occurs when users interact with that subset after the full request fails.

**Evidence:** I mounted both Svelte components with synthetic lists exceeding 100 rows and returned HTTP 503.

| Page | Reported sample | Available pagination |
|---|---|---|
| Matches | 548 of 548 matches | Rows 1–25 of 100 |
| Players | 136 of 136 players | Rows 1–50 of 100 |

Sorting matches oldest-first returned the oldest embedded match, leaving 448 older matches inaccessible. Neither explorer displayed an error.

**Smallest fix:** Preserve the immediate default rendering. While incomplete, disable or defer sorts that require the full dataset and clearly identify the available subset if loading fails. Provide recovery guidance. Add regression coverage with more than 100 rows and failed requests.

### P2 — Deferred completion resets an already selected page

`site/src/components/MatchesExplorer.svelte:88–91`, `site/src/components/PlayersExplorer.svelte:115–118`, `site/src/components/DataTable.svelte:63–70`

Replacing the embedded rows triggers DataTable’s existing filter-change reset, even when the user has kept the same filters and sort.

**Evidence:** With the full request held open, I selected page 2 and then released the successful response.

| Page | Before completion | After completion |
|---|---|---|
| Matches | Rows 26–50 of 100 | Rows 1–25 of 548 |
| Players | Rows 51–100 of 100 | Rows 1–50 of 136 |

Both components unexpectedly returned to page 1.

**Smallest fix:** Preserve the selected page when expanding the same default dataset, or defer pagination until loading finishes. Keep the reset for actual filter changes. Add a delayed-response regression test.

## Verification

- **76 Python tests passed** across glossary coverage, metrics and series-result rules.
- Exercised both Svelte explorers in memory with delayed, successful and failed requests. Non-default filters correctly waited, surfaced errors and recovered on reset.
- Verified the sticky-column overlap calculation with a simulated focus event.
- Exercised the installed LHCI assertion library and inspected compiled fixture CSS.

The full archive was absent. I did not rerun the network cross-check, browser journeys or Lighthouse collection. The review was read-only, and no files were modified.