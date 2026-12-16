# Independent implementation plan review

**9 qualifying findings — 1 P0, 5 P1, 3 P2.**

The build-time pipeline and static hosting architecture are appropriate for this dataset. The most significant risks concern hackathon eligibility, incomplete tournament metadata, incorrect statistical attribution, and the feasibility of the acceptance criteria.

I reviewed both design documents, both research reports, the supplied match payload, and the saved source-feed and API responses. No files were modified.

## P0 — Critical

### 1. The fallback for the AI restriction still permits potentially prohibited UI work

**Affected:** §13, §14, §16, §18; frontend ownership and hackathon eligibility.

**Description:** The plan identifies an eligibility question as blocking, but its proposed fallback does not resolve that question. If organizers consider AI-written HTML or JavaScript to constitute UI creation, transferring only CSS responsibility to the developer leaves the submission exposed to disqualification.

**Evidence:** `implementation-plan.md:370–382`:

> Does AI-written HTML/CSS/JS count as "UI" if a person does all the visual design? If yes, the user writes all CSS and Claude's work stops at markup and behaviour

Line 394 assigns frontend components and pages to an AI agent. Line 426 schedules frontend implementation beginning December 19. The original `design.md`, under **Constraints**, requires confirmation before relying on this interpretation.

**Practical impact:** The entire submission could become ineligible regardless of technical quality. A restrictive answer received after implementation could also require rebuilding the frontend immediately before the deadline.

**Recommended remediation:** Make organizer clarification a hard dependency for AI-authored frontend work. Define an explicit fallback in which the developer independently authors all UI materials that organizers classify as restricted, including markup and components where applicable. Continue eligible pipeline, statistical, contract and testing work while awaiting clarification. Recalculate frontend scope against that fallback.

---

## P1 — High

### 2. The historical dataset cannot satisfy the registry acceptance criteria as specified

**Affected:** §4, §6, §9, §10, §20; historical backfill and coverage.

**Description:** The plan conflates matches available through the API with matches containing sufficient tournament metadata to populate the proposed registry.

**Evidence:** `implementation-plan.md:109` reports 470 available matches. Line 289 requires mapping `team_a_side` to competitive teams. Line 474 requires at least 450 played matches with zero validation errors.

The reference audit reports 413 weekly game entries and 15 Open entries (`research_dlns_stats.md:217`). Direct inspection of the saved `dl_dlns/matches.json` reveals additional flat Open records that the audit's count missed.

| Source | Positive-ID entries | Entries with `team_a_side` |
|---|---:|---:|
| Night Shift weeks | 408 | 408 |
| Night Shift Open 1 | 65 | 0 |

Of the 65 Open entries, 50 use a flat record structure without team names. For example, `dl_dlns/matches.json:4758` contains a qualifier record for match `85619599`. Match `85822371` appears in both flat and nested representations at lines 4942 and 4977.

The saved `dl_dlns/bulk.json` also omits weekly match `51316473` and Open match `85629356`.

**Practical impact:** The verified historical feed directly supplies only 407 API-confirmed weekly matches with side assignments, before other validation checks. The phase 2 acceptance target requires at least 43 additional resolved matches from other sources. Importing all available IDs without resolving identities risks incorrect team statistics.

**Recommended remediation:** Implement separate adapters for both feed structures. Track API availability, tournament eligibility, team identity and side resolution independently. Quarantine unresolved records from team analytics. Establish a verified baseline acceptance target and make expansion beyond it conditional on acquiring the missing metadata.

### 3. Series results can be incorrectly awarded from incomplete or forfeited series

**Affected:** §9–§11; standings, series records, head-to-head and broadcast previews.

**Description:** The series formula awards victory to whichever team has more recorded game wins. The schema has no authoritative series outcome or completion state, and the ingestion strategy explicitly permits unavailable games.

**Evidence:** `implementation-plan.md:308`:

> a series is won by the team with more game wins

Lines 255–256 define series and match records without an awarded winner or series completion status. Line 289 preserves forfeits and unavailable games as non-played rows.

The saved source contains actual forfeits in week 40 and an unavailable second game in week 57 (`dl_dlns/matches.json:4543`).

**Practical impact:** A best-of-three with one available game and two missing games becomes a 1–0 series victory. A series decided by an administrative forfeit may have no computable winner. Both cases contaminate standings and subsequent head-to-head statistics.

**Recommended remediation:** Introduce explicit series states such as scheduled, in progress, completed and unresolved. Store official or awarded outcomes independently of played-game statistics. Infer a series winner only when a known format's victory condition is satisfied. Exclude unresolved series from completed-series records and test forfeits, partial series and missing deciding games.

### 4. Objective damage is attributed at an unsupported level of detail

**Affected:** §9, §11, §12; player statistics and leaderboards.

**Description:** The plan assigns objective damage to individual player-match rows using an objective-level aggregate that contains no player identifier.

**Evidence:** `implementation-plan.md:262` includes `obj_damage` in `player_match`. Line 312 specifies:

> objective damage from objectives `player_damage`

`research_deadlock_api.md:123–124` documents objective-level fields. The actual `match_152324662.json` contains records such as:

```json
{
  "team_objective_id": 1,
  "team": 0,
  "destroyed_time_s": 696,
  "player_damage": 4349
}
```

There is no account ID or damaging player slot. Conversely, individual snapshots contain `boss_damage` (`research_deadlock_api.md:119`).

The real payload also demonstrates that these quantities are not interchangeable.

| Attacking side | Sum of final player `boss_damage` | Opposing objectives’ `player_damage` |
|---|---:|---:|
| Team0 | 30,505 | 39,995 |
| Team1 | 58,750 | 72,509 |

**Practical impact:** The proposed source cannot produce individual objective damage. Joining it to player rows could assign identical team totals to multiple players or multiply totals during aggregation.

**Recommended remediation:** Keep objective-level damage at objective or team grain. Establish the documented semantics of player `boss_damage` and validate it against independent player-level examples before exposing it under an appropriate metric name. Omit individual objective damage until attribution is verified.

### 5. Arbitrary scope filters have no defined aggregation architecture

**Affected:** §7–§9, §11–§13; static exports, filtering and statistical consistency.

**Description:** The plan promises arbitrary combinations of event, region, patch and date filters across entity pages while locating all statistical formulas in build-time DuckDB SQL. It does not specify how browser-side filtering recomputes aggregate results or how those combinations are represented in static exports.

**Evidence:** `implementation-plan.md:178–182` specifies SQL views, page/entity JSON and Svelte filters. Line 303 states:

> All formulas live in `src/dlns/stats/*.sql`

Line 352 promises:

> Every page has: global search, breadcrumb, scope filters (event, region, patch, date range) stored in the URL, and a sample-size line.

Lines 359–365 include filtered rates, intervals, thresholds, comparisons and percentile rankings.

**Practical impact:** Filtering precomputed entity summaries cannot correctly recompute weighted per-minute rates, Wilson intervals or rankings for arbitrary subsets. Precomputing every date-range and filter combination is impractical. Implementing separate browser formulas later introduces a second statistical implementation and substantial rework.

**Recommended remediation:** Decide the supported filtering model before freezing phase 1 contracts. Either constrain filters to explicitly precomputed scopes or export compact match-level facts and sufficient statistics for browser aggregation. For the latter, define shared metric specifications and differential tests comparing browser calculations with DuckDB across representative filter combinations.

### 6. Registry validation conflicts with pending-match recovery and actual source placeholders

**Affected:** §9, §10, §19, §20; discovery, CI and weekly synchronization.

**Description:** The plan requires every candidate to pass API existence and roster validation before merge, while relying on merged records to track missing API data and retry it later. It also applies a match-ID-based registry to non-played entries that cannot meet API validation.

**Evidence:** `implementation-plan.md:293` requires:

> id exists in the bulk endpoint as `PrivateLobby`/`Normal`, has 12 players

Line 295 states:

> a failed fetch leaves the id in a `pending` list in the coverage report and is retried next run

The saved feed contains five negative placeholder IDs. Two week 46 entries, `-783717274388` and `-783717274389`, lack explicit `forfeit` or `unavailable` flags. The bulk response also omits two positive IDs.

`research_deadlock_api.md:173` confirms that private-lobby availability depends on upstream ingestion and storage.

**Practical impact:** Legitimate newly played matches absent from the bulk endpoint cannot enter the registry to be retried. Historical placeholders can block the entire import. A batch containing one unavailable match can consequently prevent unrelated valid matches from shipping.

**Recommended remediation:** Separate structural registry validation from API enrichment. Give administrative game records a stable internal key and nullable external match ID. Permit verified tournament candidates to enter a pending state, with strict API validation required before promotion to statistically eligible played status. Persist pending records independently of successful fetches and test subsequent recovery.

---

## P2 — Medium

### 7. Objective classification and lane mapping are missing from normalization

**Affected:** §4, §9, §11; objective timelines, first guardian and lane statistics.

**Description:** The statistical definitions use named objective types, but the primary ingest payload supplies numeric identifiers. Player lane identifiers and objective lane identifiers also use different numbering systems. The plan does not define either translation.

**Evidence:** `implementation-plan.md:314` defines first guardian using `Tier1Lane*`. Line 262 expects normalized objective `kind` and `lane`.

`research_deadlock_api.md:124` explicitly distinguishes numeric per-match identifiers from named bulk objectives. `design.md`, under **Facts about `match_player`**, notes that objective lanes use `1/3/4` while player assignments use `1/4/6`.

Cross-checking the saved raw and bulk responses for match `152324662` gives:

| Raw objective ID | Named objective |
|---:|---|
| 1 | `Tier1Lane1` |
| 3 | `Tier1Lane3` |
| 4 | `Tier1Lane4` |
| 0 | `Core` |

The first guardian falls at 442 seconds on Team1's side, meaning Team0 secured it.

**Practical impact:** Direct matching against the raw payload produces no named guardians. Direct lane equality joins incorrectly associate objectives with player lanes. Incorrect treatment of identifier zero can also discard the Core objective.

**Recommended remediation:** Define explicit, tested objective-ID and lane mappings. Preserve original identifiers alongside normalized values. Exclude `destroyed_time_s = 0` from destruction ordering and define handling for unknown objective types. Add a regression fixture asserting Team0 took the first guardian at 442 seconds.

### 8. Weekly discovery permanently skips late additions to existing weeks

**Affected:** §10, §19; incremental synchronization and data completeness.

**Description:** The discovery adapter only visits weeks absent from the registry. Once any games from a week are imported, further additions to that week become invisible to the adapter.

**Evidence:** `implementation-plan.md:290` specifies:

> only weeks not already in the registry

`research_dlns_stats.md:40` establishes that match entry is manual. Lines 217–222 document the lagging repository feed and a week 66 game dated December 1 despite other games being dated November 25–26.

The repository adapter is also pinned to a commit (`implementation-plan.md:289`), without a specified refresh mechanism.

**Practical impact:** The first weekly sync can import a partial event and permanently miss games entered later. Coverage, standings and series results can remain incomplete despite subsequent successful synchronization runs.

**Recommended remediation:** Reconcile a rolling window of recent weeks and all unresolved events on each permitted discovery run. Compare source records against existing entries, including metadata corrections. Define how the pinned repository revision is advanced and reviewed. Test a second discovery pass where an existing week gains a deciding game.

### 9. Patch attribution lacks reliable release timestamps and historical coverage

**Affected:** §4, §9, §11; patch filters and historical trends.

**Description:** The proposed patch lookup assumes a trustworthy, comprehensive release timeline. The verified patch endpoint returns news entries whose publication timestamps can differ materially from the gameplay update dates in their titles.

**Evidence:** `implementation-plan.md:323` defines:

> Latest `patches.release_date ≤ start_time`

`research_deadlock_api.md:97–98` documents build history and only 30 patch/news entries. The saved `dl/patches.json` contains examples including:

| Entry title | `pub_date` |
|---|---|
| `06-30-2026 Update` | 2026-07-28 |
| `01-30-2026 Update` | 2026-02-17 |
| `08-18-2025 Update` | 2025-08-30 |

The response also contains non-gameplay announcements. `research_deadlock_api.md:142` confirms that build 6913 was published approximately ten hours after the supplied match on the same calendar day.

**Practical impact:** Using publication dates or date-only comparisons can assign matches to incorrect patches for days or weeks. This directly distorts hero trends and patch-filtered comparisons.

**Recommended remediation:** Maintain a versioned gameplay-patch timeline with verified effective UTC timestamps and provenance. Use build history to resolve same-day boundaries, distinguish gameplay patches from unrelated announcements, and assign unknown status when historical coverage is insufficient. Test boundary cases immediately before and after an update.

---

**Review disposition — Changes required before approval.** Resolve the eligibility fallback and the five P1 findings before committing to the frontend contracts and December 22 MVP. The historical coverage target and statistical filtering model are especially important to settle during phase 1 because both affect downstream architecture and the remaining schedule.