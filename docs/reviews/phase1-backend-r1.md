## P1 — API client has no HTTP transport or rate limiting

**File:** `src/dlns/api/__init__.py:1`, `src/dlns/api/parse.py:12`

**Description:** The phase 1 API package implements response models and parsing, but provides no HTTP client.

**Evidence:** The only `httpx` request in the reviewed code is in `tests/domain/test_objectives_live.py:26`. There is no implementation of request throttling, timeouts, `disable_steam=true`, transient failure handling, or `Retry-After` processing. The registry retry functions operate on outcomes supplied by callers.

**Practical impact:** The API client specified in the review scope cannot retrieve metadata or enforce the operational limits documented in plan §10. Weekly retry bookkeeping alone cannot handle transient HTTP failures safely.

**Recommended remediation:** Implement an injectable HTTP client with bounded timeouts, shared rate limiting, explicit Steam fallback suppression, bounded transient retries, and typed failure outcomes. Test with mocked HTTP responses and a controllable clock.

## P1 — Series inference ignores numbering gaps

**File:** `src/dlns/registry/series_result.py:35–53`, `src/dlns/registry/validation/game_sets.py:58–62`

**Description:** Series results can be inferred despite missing game numbers, contrary to the explicit gap rule in plan §10.

**Evidence:** I reproduced this using an in-memory variation of the seed registry. A completed best-of-three containing games 1 and 3, both won by AUSKR, produced only a `GAME_NUMBER_GAP` diagnostic and an inferred AUSKR series victory. `series_result()` receives winner IDs without game numbers, so it cannot enforce the gap rule.

**Practical impact:** Incomplete source records can enter standings, series records and head-to-head statistics as resolved results.

**Recommended remediation:** Pass series completeness information into result inference. Preserve gaps as nonblocking registry diagnostics, but return an unresolved result whenever numbering has gaps and no official winner exists. Add a regression test covering a gapped series that reaches the numerical win threshold.

## P1 — Missing snapshots are counted as non-comeback wins

**File:** `src/dlns/db/schema.sql:474–476`, `contracts/facts-team-match.schema.json:194–201`

**Description:** The comeback calculation converts unavailable deficit information into a recorded zero.

**Evidence:** I removed all snapshots for match `900000001` from the in-memory test database. The winning team's facts returned `wins=1`, `comeback_wins=0`, and `soul_lead_720=NULL`. The `COALESCE(..., FALSE)` discards the distinction between an observed non-comeback and an unobservable result. The contract also prohibits a null comeback value.

**Practical impact:** Missing or entirely incomplete snapshot histories systematically depress comeback rates. Consumers cannot reconstruct the correct denominator from the exported facts, violating §11's missing-value rule.

**Recommended remediation:** Export a nullable comeback indicator or an additive `comeback_decided` measure. Exclude unobservable wins from the denominator and update the contract, documentation and regression tests together.

## P2 — Valid registry series cannot always be represented by the JSON contracts

**File:** `src/dlns/registry/models.py:132`, `src/dlns/db/schema.sql:63`, `contracts/defs.schema.json:892–894,1029–1031`

**Description:** Registry and SQL permit a missing series region, while the shared series-summary and standings-group contracts require a recognized region string.

**Evidence:** I validated a series with a blank region belonging to an event listing `EU;NA`. Validation accepted the missing region. SQL cannot infer a unique region from this event. The contract's `region` enum excludes null and both affected objects require the property.

**Practical impact:** A structurally valid registry can produce series that cannot be exported without inventing a region, dropping records or failing contract validation.

**Recommended remediation:** Establish one policy across the layers. Either require explicit regions when the event cannot supply a unique fallback, or support an unknown region in the affected contracts and standings grouping.

## P2 — First-guardian tie resolution differs between Python and SQL

**File:** `src/dlns/db/schema.sql:387–391`, `src/dlns/domain/objectives.py:112–121`

**Description:** Python resolves simultaneous guardian destruction using the lower objective ID. SQL uses `arg_min` on destruction time alone.

**Evidence:** In the in-memory fixture, I set opposing guardian destructions to the same second, with Amber taking objective 4 and Sapphire taking objective 1. SQL selected Amber. Python's documented ordering selects Sapphire. The real payload records destruction times at whole-second precision.

**Practical impact:** Match details and aggregated team statistics can credit different teams with the first guardian. SQL results may also depend on input ordering.

**Recommended remediation:** Define a complete, shared tie policy and implement it explicitly in both layers. Include a final deterministic tie-breaker for opposing guardians with identical raw IDs, or mark simultaneous opposing captures undecided.

## P2 — Objective lane integrity constraint permits inconsistent nulls

**File:** `src/dlns/db/schema.sql:215–221`

**Description:** The lane consistency check allows one of `raw_objective_lane` and `lane` to be null while the other is populated.

**Evidence:** I successfully ran `UPDATE objective SET lane = NULL WHERE raw_objective_lane = 1` against the in-memory fixture. DuckDB retained `(1, NULL)` rows. The current expression evaluates to SQL `UNKNOWN`, which satisfies a `CHECK` constraint.

**Practical impact:** A mapping or insertion defect can silently erase verified objective lane information while leaving raw values intact. Lane-specific analytics can consequently omit known objectives.

**Recommended remediation:** Require matching nullability explicitly and use null-safe comparison against the canonical lane derived from the raw value. Add negative insertion tests for both asymmetric null cases.

## P2 — Unbounded game numbers can exhaust validation memory and bypass SQL compatibility checks

**File:** `src/dlns/registry/models.py:149`, `src/dlns/registry/validation/game_sets.py:57–61`, `src/dlns/db/schema.sql:85`

**Description:** The registry accepts arbitrary positive game numbers, and gap detection materializes every integer through the largest supplied number.

**Evidence:** `game_number` uses `PositiveInt` without an upper bound. Validation constructs `set(range(1, numbers[-1] + 1))`, while the database stores the result in a signed `SMALLINT`. A value of `32768` already exceeds SQL capacity. A mistakenly pasted nine-digit match ID would trigger allocation of hundreds of millions of integers during validation.

**Practical impact:** A malformed registry contribution can exhaust CI memory before diagnostics are returned. Smaller out-of-range values can pass structural validation and fail during database loading.

**Recommended remediation:** Bound game numbers to the supported storage range at parsing time. Generate gap diagnostics from adjacent sorted numbers using compact ranges, with a bounded diagnostic size.

## P2 — Retry eligibility ignores the persisted earliest retry timestamp

**File:** `src/dlns/registry/fetch_state.py:74–76`, `src/dlns/registry/validation/fetch.py:10–28`

**Description:** `is_due()` considers only whether the ISO week differs from `last_attempt_week`. It ignores `next_retry_utc`, documented as the earliest permitted retry.

**Evidence:** A state with `last_attempt_week="2026-W49"` and `next_retry_utc="2026-12-21T00:00:00Z"` is considered due on December 15, 2026. The model accepts both values and structural validation does not check their consistency.

**Practical impact:** A persisted deferral can be bypassed, and inconsistent retry state can cause premature requests. The two stored scheduling fields can disagree without detection.

**Recommended remediation:** Honor both the weekly attempt limit and `next_retry_utc`, or derive the latter from a single authoritative scheduling field and reject inconsistent persisted state. Cover deferred retries and inconsistent state in tests.

## P2 — Control outline token falls below required contrast on raised menus

**File:** `docs/implementation-plan.md:433–435`

**Description:** The visual system assigns `--border-strong` to control outlines and `--surface-3` to popovers and menus, but the outline does not meet the specified 3:1 non-text contrast threshold on that surface.

**Evidence:** Calculating relative luminance for `#58758a` against `#203040` gives **2.78:1**. The documented contrast only covers `--surface-1`.

**Practical impact:** Inputs and controls whose boundaries are conveyed by this outline can become insufficiently distinguishable inside menus and popovers.

**Recommended remediation:** Use an outline token meeting 3:1 against every permitted adjacent surface, or introduce a stronger outline specifically for raised surfaces. Include these combinations in the planned contrast regression tests.