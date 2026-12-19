## Round 1 verdicts

| Finding | Verdict | Evidence |
|---|---|---|
| BAN-1 | **Not resolved** | Missing game and hero records now abort correctly. Partial event and match responses still overwrite valid drafts. See below. |
| BAN-2 | **Resolved** | All 34 fixture hero pages have corresponding search entries, including IDs 63, 64, 79 and 86. |
| BAN-3 | **Resolved** | Changing step 1 of match 68622582 to 99 now produces a `BAD_VALUE` validation error. |
| BAN-4 | **Resolved** | The historical floor replaces exact equality. An in-memory registry containing 455 drafted matches passed validation. |
| BAN-5 | **Resolved** | `docs/operations.md:51–61` now specifies updated main, archive pull, regeneration and a separate PR. |
| BAN-6 | **Resolved** | `DraftStrip.astro:146–159` limits dimming to images. Fallback initials have 5.41:1 contrast. |

## Remaining finding

### P2 — BAN-1: Partial event or match responses still erase drafts

**File:** `src/dlns/drafts.py:121–129`, `tools/fetch_drafts.py:95–96`

Completeness checks cover games and heroes only. Missing parent records silently exclude their descendants from subsequent requests.

**Evidence:** Removing `recMatch2` from `FakeSlmn` produced exit code 0 and a write containing only match 152324662. Match 152343093 disappeared without being identified in the report. A partial event response reproduced the same failure.

**Smallest fix:** Pass `complete="event"` and `complete="match"` to the corresponding `_fetch` calls. Extend the CSV-preservation regression tests to both levels.

## New findings

### P2 — Full-export QA fails when events tie on drafted-game counts

**File:** `site/e2e/bans.spec.ts:12–16`

The test selects the two highest drafted-game counts and assumes they differ. The QA configuration explicitly supports full exports.

**Evidence:** Evaluating that selection against the supplied full export returns `ns-week-12` and `ns-week-15`, both with eight drafted games. The assertion evaluates to false before navigation, affecting all three QA viewports.

**Smallest fix:** Select the first event and then find an event whose drafted count differs. Retain the assertion that the filter changes the displayed denominator.

### P2 — Registry parsing errors can silently remove valid drafts

**File:** `tools/fetch_drafts.py:67–72,95–96`

`load_registry()` excludes malformed rows and records errors in `load_issues`. The CLI ignores those errors and regenerates the CSV from the remaining games.

**Evidence:** With the two-match fixture and a misspelled `games.csv` header, the loader reported `BAD_HEADER`, but the CLI returned 0 and attempted to write zero rows. An invalid status on the second game similarly returned 0 and retained only match 152324662.

**Smallest fix:** Abort before fetching or writing when `games.csv` has load errors. Print the affected lines and add regression tests for both malformed headers and individual rows.

---

**Verification:** All 454 committed drafts matched their archived heroes by side. The supplied export’s 1,912 bans, hero rates and team attribution matched independent calculations. All 37 selected read-only Python tests passed. The full test suites were not run under the read-only sandbox.