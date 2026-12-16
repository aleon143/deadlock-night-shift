## P1 — Incorrect side attribution changes real series results

**File:** `data/nightshift/games.csv:24,54`

**Description:** Two eligible games assign established rosters to the wrong teams, producing incorrect team statistics and series results.

**Evidence:** Verified against the archived payloads and DuckDB player facts.

| Series | Evidence | Current result | Roster-consistent result |
|---|---|---|---|
| Week 4 EU finals | Match `40948993` reverses both team assignments despite identical six-player lineups on each side across all three games. All six players attributed to Buff Enjoyers in game 2 played for Abrahams in the preceding challenger. | Buff Enjoyers 2–1 | Abrahams 2–1 |
| Week 8 NA finals | Match `43837373` reverses both assignments relative to `43842378`. All six sapphire players in game 1 played for Hydra Nation in the preceding challenger. Sapphire won both games. | 1–1, unresolved | Hydra Nation 2–0 |

The exported coverage page explicitly reports the Week 8 series as unresolved.

**Practical impact:** Incorrect winners, standings, team records, player-team associations, and downstream head-to-head statistics.

**Recommended remediation:** Review the two assignments against their linked broadcasts, correct the registry, and rebuild. Add a regression check for wholesale roster reversals within a series.

## P1 — Discovering missing sides never promotes previously archived games

**Files:** `src/dlns/discover/merge.py:478–505,520–521`, `src/dlns/ingest/sync.py:198–201`

**Description:** Discovery fills missing team assignments while retaining `eligible_no_sides`. Sync only processes `pending_api` games, leaving these games permanently excluded from team statistics.

**Evidence:** Reproduced in memory using the real registry and a candidate supplying sides for match `143856448`. Merge populated `amber_team=yfp` and `sapphire_team=cloud9` while retaining `eligible_no_sides`. Structural validation permits that combination. The existing fetch state already records an attempt, so `--new-only` would also skip it if merely reset to pending.

The current database contains 125 `eligible_no_sides` games, including 77 already attached to series.

**Practical impact:** Advancing the upstream feed to supply missing sides for weeks 60–66 will leave previously archived games out of team statistics indefinitely without additional manual intervention.

**Recommended remediation:** Introduce an offline re-enrichment path for archived games whose team assignments change. Revalidate the payload and roster assignments, update eligibility, and preserve fetch history without making another API request.

## P1 — Enrichment accepts matches that subsequently block the entire build

**Files:** `src/dlns/ingest/enrich.py:62–65,203–208`, `src/dlns/build/rows.py:141–156`

**Description:** Enrichment checks the total player count but omits the six-per-side, unique-account, and unique-hero requirements enforced by the build.

**Evidence:** Reproduced in memory by duplicating one hero ID in the archived payload for `152324662`. The API model accepted it and `rejection_reason()` returned `None`. The build subsequently raised:

```text
duplicate hero id 67; statistics assume each hero appears once per match
```

The build raises the same class of fatal error for unequal side counts and repeated accounts.

**Practical impact:** A single malformed match can become permanently eligible in the registry and prevent every subsequent database build and deployment. This violates §10's requirement that one bad game never block the batch.

**Recommended remediation:** Share match-shape validation between enrichment and build. Reject malformed games during enrichment with an actionable reason, retaining defensive checks in the build.

## P2 — Rate-limit cooldown is discarded between matches

**Files:** `src/dlns/api/client.py:184–194`, `src/dlns/ingest/sync.py:305–321`

**Description:** A `Retry-After` exceeding the retry policy's maximum wait ends the current match request without imposing a cooldown on subsequent requests. The final retry also discards the server's requested delay.

**Evidence:** Reproduced with `httpx.MockTransport`, a simulated clock, and a `429` response carrying `Retry-After: 120`. Consecutive match requests started at **0.0 seconds and 0.2 seconds**.

**Practical impact:** A backfill can continue sending requests throughout a server-imposed cooldown, consume retry budgets across unrelated matches, and incorrectly advance their weekly failure counters.

**Recommended remediation:** Track the server-directed cooldown at client level. If waiting exceeds the run's budget, defer remaining requests without recording failures for unattempted games. Test consecutive match IDs under both long and final-attempt `Retry-After` responses.

## P2 — Exported series scores lack the team identities needed to interpret them

**File:** `src/dlns/export/matches.py:54–61`

**Description:** The matches payload exports scores in registry `team_a`/`team_b` order but supplies team identities only in amber/sapphire order. It never exports the mapping between those orders.

**Evidence:** In the real export, match `38782020` has amber 1win Team, sapphire Virtus.pro, winning side amber, and score `{"team_a":0,"team_b":1}`. DuckDB establishes that Virtus.pro is `team_a`, information absent from the page payload.

Across the real database, **162 of 409 eligible games** have amber different from registry `team_a`.

**Practical impact:** Phase 3 cannot reliably associate the exported series score with the displayed teams using the matches payload. Assuming amber corresponds to `team_a` produces reversed scores.

**Recommended remediation:** Include stable `team_a_id` and `team_b_id` alongside the score, or export scores keyed by team ID. Update the contract, generated types, and tests with a reversed-side series.

## P2 — Required ten-match statistical cross-check is missing

**Files:** `docs/implementation-plan.md:375,530,576`, `docs/research/discovery-review.md:1`

**Description:** Phase 2 lacks the documented independent statistical validation required by its acceptance criteria.

**Evidence:** The changed research documentation covers discovery, source conflicts, aliases, and roster evidence. Repository searches found no ten-match comparison covering K/D/A, souls, damage, duration, and winner against dlns-stats and the API analytics endpoints. The differential suite compares frontend calculations with SQL over internally produced facts.

**Practical impact:** Matching SQL and TypeScript results cannot detect shared upstream attribution or extraction errors. The confirmed incorrect series results demonstrate that this distinction matters for the real dataset.

**Recommended remediation:** Complete the ten-match comparison specified in §§11 and 17, include representative reversed-side and historical matches, document every discrepancy and its resolution, and retain reproducible comparison inputs or a read-only validation script.