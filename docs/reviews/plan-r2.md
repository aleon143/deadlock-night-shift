# Independent implementation plan review — Round 2

**Disposition: Changes required before approval.**

Of the nine round‑1 findings, seven are resolved and two are partially resolved. I identified three new qualifying findings, comprising one P1 and two P2 issues.

I reviewed the revised plan, review log, round‑1 review, research documentation and supplied JSON evidence. I independently checked the historical match counts and source record structures. No files were modified.

## 1. Round‑1 findings verification

| ID | Severity | Status | Reason |
|---|---|---|---|
| PLAN-1 | P0 | **Resolved** | §§13–14, 16 and 18 establish a hard eligibility gate, human-authored UI fallback and explicit restrictions on frontend agent work. |
| PLAN-2 | P1 | **Partially resolved** | §§1, 9–10 and 20 correctly separate weekly and Open eligibility and lower the weekly target, but overstate API-confirmed Open matches by one. |
| PLAN-3 | P1 | **Resolved** | §§9 and 11 introduce explicit series states, official awarded winners and format-dependent victory conditions, excluding unresolved outcomes. |
| PLAN-4 | P1 | **Resolved** | §§4, 9 and 11 retain objective damage at objective/team grain and withhold individual attribution pending validation. |
| PLAN-5 | P1 | **Resolved** | §§7 and 11 establish finite scopes, additive match facts, shared TypeScript formulas and differential testing against SQL. |
| PLAN-6 | P1 | **Resolved** | §§9–10 separate structural validation from enrichment, provide stable game keys and nullable match IDs, and persist pending candidates independently of successful fetches. |
| PLAN-7 | P2 | **Partially resolved** | §§4, 9 and 11 define objective classification, destruction-time handling and a regression fixture, but still omit the translation between objective and player lane identifiers. |
| PLAN-8 | P2 | **Resolved** | §10 adds rolling reconciliation, revisits unresolved events and advances the pinned repository revision through reviewed PRs. |
| PLAN-9 | P2 | **Resolved** | §§9 and 11 specify effective UTC timestamps, build provenance, gameplay classification, unknown historical coverage and boundary tests. |

### Outstanding PLAN-2 — Historical Open coverage

The saved source and bulk response produce the following counts.

| Source | Positive-ID entries | Unique positive IDs | Unique IDs in bulk |
|---|---:|---:|---:|
| Weekly league | 408 | 408 | 407 |
| Open 1 | 65 | 64 | 63 |
| **Total** | **473** | **472** | **470** |

Match `85822371` occurs twice in the Open feed. Match `85629356` is absent from the bulk response. Both deductions apply to Open 1.

Section 1 claims 64 API-available Open games, which would bring the combined total to 471, contradicting §4's correctly reported 470.

**Required correction:** Specify 63 API-confirmed unique Open matches and one pending Open match. Make §20's acceptance criterion explicitly conditional on successful enrichment. Bulk availability alone also does not establish that every full payload passes the 12-player validation requirement.

### Outstanding PLAN-7 — Lane normalization

Section 4 acknowledges that objective lanes use `1/3/4` and player assignments use `1/4/6`. Section 9 stores `objective_lane` and player `lane` separately without defining a common representation or translation.

This remains relevant because §3 retains lane soul difference at 12:00.

**Required correction:** Define a verified mapping from both raw numbering systems to canonical lane identifiers. Preserve both raw values and test all three lanes, including the overlapping numeric identifier `4`, against an independently verified fixture.

## 2. New findings

### PLAN-10 — Structural validation rejects an existing Open series

**Severity:** P1 — High

**Affected sections:** §9 Database schema, §10 Data ingestion and synchronization, §20 Phase 2 acceptance.

**Description:** The structural validation requirement that series game numbers have no gaps conflicts with an actual partial series in the historical feed. The revised plan accommodates unavailable match IDs but does not accommodate entirely absent source game records.

**Evidence:** `docs/implementation-plan.md:316` requires series game numbers to have no gaps.

The supplied `dl_dlns/matches.json:4983–4991` contains the following series.

```json
{
  "team_a": "Lowkey W",
  "team_b": "Floormen",
  "matches": [
    {
      "game": "Game 3",
      "match_id": 85835174
    }
  ],
  "title": "On Stream"
}
```

There are no preceding Game 1 or Game 2 records in this series. Match `85835174` is present in `bulk.json`.

**Practical impact:** Faithfully importing this record fails the registry's offline validation and prevents the complete historical backfill from satisfying phase 2 acceptance. Renumbering it as Game 1 would corrupt the source's game numbering. Fabricating preceding game records would introduce unsupported tournament history.

**Recommended remediation:** Permit gaps for explicitly incomplete or unresolved series. Preserve the original game number and record missing-number diagnostics in the coverage report. Continue rejecting duplicate game numbers within a series. Add this exact source record as a structural-validation regression fixture.

---

### PLAN-11 — Phase 3 acceptance requires features scheduled for later phases or removed by the eligibility fallback

**Severity:** P2 — Medium

**Affected sections:** §§6, 13, 16, 17 and 20.

**Description:** The mandatory Playwright acceptance suite includes journeys that cannot pass at the phase in which they are required. The same problem affects the reduced-scope eligibility fallback.

**Evidence:**

- §16 schedules hero pages and series previews for phase 4 and player comparisons for phase 5.
- §17 specifies Playwright journeys through a hero page, a series preview and a two-player comparison.
- §20 requires Playwright journeys to pass for phase 3 acceptance.
- §13 outcome B reduces the frontend to P0 pages plus search, making several of these journeys outside the committed scope.
- §20 retains unconditional phase 4 and 5 acceptance requirements.

**Practical impact:** A correctly implemented MVP can fail its own acceptance gate. Following the roadmap literally creates a dependency on future phases, while following fallback B leaves mandatory acceptance checks for features deliberately excluded from scope.

**Recommended remediation:** Assign each Playwright journey to its earliest applicable phase and require the cumulative suite for delivered features. Define an explicit acceptance matrix for outcomes A and B/C. Keep registry, statistical correctness, accessibility and deployed-MVP checks mandatory under both outcomes.

---

### PLAN-12 — Pending retry exhaustion has no persistent state model and conflicts with rerun acceptance

**Severity:** P2 — Medium

**Affected sections:** §9 Game status, §10 Recovery and historical backfill, §19 Deployment, §20 Phase 2 acceptance.

**Description:** The revised plan requires pending matches to become unavailable after four failed weekly retries, but the defined persistent data model does not contain the information needed to distinguish weekly retries from other pipeline executions. The zero-API-call rerun criterion also conflicts with mandatory pending retries.

**Evidence:**

- §9's `games` schema contains status and provenance but no retry counter, last-attempt timestamp or retry history.
- `docs/implementation-plan.md:273` specifies that `pending_api` games are retried every run.
- Lines 318–319 define the build as a function of registry, archive and code version, with failed fetches remaining pending in the committed registry.
- Line 322 specifies promotion to `unavailable` after four failed weekly retries.
- §19 runs the pipeline on merges as well as weekly.
- §20 requires a rerun to make zero API calls.
- The supplied bulk response already has two unresolved IDs, `51316473` and `85629356`, making the conflict reproducible during the initial backfill.

**Practical impact:** A rerun immediately after backfill must either violate the zero-call criterion or skip the specified pending retries. Counting every execution as a weekly retry could exhaust the recovery window through ordinary merges. Without persistent attempt history, independent Actions runs cannot reliably enforce the four-week policy.

**Recommended remediation:** Persist retry metadata separately from immutable match payloads, including the last attempted weekly period, consecutive qualifying failures and next eligible retry time. Distinguish scheduled enrichment from deterministic offline rebuilds. Define idempotency as zero fetches for archived matches and zero additional attempts for pending matches that are not yet due. Test repeated same-week runs, four distinct failed weekly attempts and successful recovery.

## 3. Review conclusion

| Category | Count |
|---|---:|
| Round‑1 resolved | 7 |
| Round‑1 partially resolved | 2 |
| Round‑1 not resolved | 0 |
| New P0 | 0 |
| New P1 | 1 |
| New P2 | 2 |

The revised architecture addresses the major eligibility, statistical attribution and browser aggregation concerns from round 1. **PLAN-10 is the remaining high-priority implementation blocker.** Resolve the historical import contradiction before freezing the registry contracts, and incorporate the remaining corrections into the acceptance and normalization specifications.