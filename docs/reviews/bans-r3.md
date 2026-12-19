## Round 2 verdicts

| Finding | Verdict | Evidence |
|---|---|---|
| BAN-1 | **Resolved** | Removing a requested event or `recMatch2` now returns exit code 1 without writing the CSV. Regression coverage remains incomplete, detailed below. |
| BAN-7 | **Resolved** | The revised selector finds events with six and seven drafted games in both the fixture and full export. |
| BAN-8 | **Resolved** | A malformed header and invalid status both return 1 before any network request or CSV write. |

## New findings

### P2 — Missing map links can silently erase reviewed drafts

**File:** `src/dlns/drafts.py:81–83,131–133`, `tools/fetch_drafts.py:104–114`

The completeness checks verify requested record IDs, but missing parent links prevent those IDs from being requested. Previously drafted games can disappear without being named in the refresh report.

**Evidence:** Removing the `maps` field from `recMatch2` in `FakeSlmn` returned 0, reduced the CSV from 32 to 16 rows and omitted match 152343093 from the report. Removing all three `maps` fields returned 0 and wrote zero rows.

**Smallest fix:** Reject an empty game fetch. Compare previously drafted, still-counted matches against fetched replay codes and explicitly report missing matches before replacing the CSV. Add regression tests for both cases.

### P2 — Counted games with blank match IDs silently lose drafts

**File:** `tools/fetch_drafts.py:68–81`

The new guard handles parsing errors only. A blank `match_id` is accepted by the CSV model and rejected later by structural validation, which the CLI skips.

**Evidence:** Clearing 152343093 from the fixture’s `eligible_no_sides` row produced no load errors. Registry validation identifies `status eligible_no_sides needs match_id`, but the CLI returned 0, retained only one draft and reported zero counted games without drafts.

**Smallest fix:** Reject counted rows with missing match IDs before fetching or writing. Add a CSV-preservation regression test.

### P2 — Malformed hero IDs can produce invalid or misattributed bans

**File:** `src/dlns/drafts.py:152–163`

`_hero_ids` accepts zero and uses lossy integer conversion for malformed numeric values. This can violate the registry contract or attribute a ban to another hero.

**Evidence:** Setting `recHero090.internal_game_id` to `"0"` produced a successful CSV write that failed registry validation. Setting it to `6.9` produced a ban attributed to hero 6 with no CSV validation error.

**Smallest fix:** Accept only positive integer IDs or decimal strings representing positive integers. Reject booleans and fractional values through the existing `UNKNOWN_HERO` path. Add regression cases.

### P2 — BAN-1 lacks regression tests for event and match completeness

**File:** `tests/test_fetch_drafts.py:238–264`, `docs/review-log.md:116`

The review log claims both cases are tested, but the parameterization covers only games and heroes.

**Evidence:** All 16 offline fetch tests passed in an in-memory harness even after disabling the event and match completeness checks. The suite therefore permits the round-2 defect to return.

**Smallest fix:** Add partial match and two-event partial-response fixtures asserting `SlmnFetchError`, exit code 1 and preservation of the existing CSV.

---

**Verification:** All 454 committed drafts matched archived picks by side. Independent calculations confirmed all 1,912 bans, hero rates, team rankings and search coverage in the supplied export. All 38 selected read-only Python tests passed. The full CI and browser suites were not rerun.