# Phase 2 review — Round 2

Reviewed branch `phase2-data` at `88eb8ec` against `706eb0f`, including the registry changes, archived payloads, rebuilt DuckDB database, and export. No files were modified.

## 1. Round 1 findings

| Finding | Severity | Verdict | Evidence |
|---|---|---|---|
| P2-1 — Incorrect side attribution | P1 | **Resolved** | Independently reproduced all five automatic swaps from archived rosters. DuckDB confirms Abrahams won week 4 EU 2–1 and Hydra Nation won week 8 NA 2–0. |
| P2-2 — Archived games never promoted | P1 | **Resolved** | `reenrich.py:259–299` promotes games with newly supplied sides. An in-memory replay of `143856448` reproduced the promotion. All 77 previously grouped games without sides are eligible. |
| P2-3 — Enrichment accepts build-breaking lineups | P1 | **Resolved** | `domain/match_shape.py:19–45` centralizes side counts, account uniqueness and hero uniqueness. Enrichment and build both invoke it. Regression tests passed. |
| P2-4 — Rate-limit cooldown discarded | P2 | **Resolved** | `api/client.py:196–250` retains cooldowns across requests, including final attempts. `ingest/sync.py:231–236,359–366` excludes deferred games from attempt processing. Mocked cooldown and budget tests passed. |
| P2-5 — Series scores lack team identities | P2 | **Resolved** | `export/matches.py:59–70` supplies both team references. Verified all 487 grouped export rows against registry team order and DuckDB win totals, including `38782020`. |
| P2-6 — Statistical cross-check missing | P2 | **Resolved** | `docs/research/cross-check.md` documents ten matches, 2,408 external comparisons, source limitations and attribution discrepancies. The comparison script and offline fixtures are present. Rechecked all ten matches against the rebuilt database and export with zero differences. |

The external comparison covers ten matches through API analytics and eight through dlns-stats. The two unavailable dlns-stats matches and unavailable healing fields are explicitly documented. I verified the offline comparison implementation and results without repeating the external network requests.

## 2. Side attribution review

### Decision compliance

| Rule | Implementation | Verdict |
|---|---|---|
| Infer with ≥3 supporting votes and ≥2× opposing votes | `sides.py:195–210` | Pass |
| Swap only clear-cut reversals | `sides.py:218–221` requires ≥6 reverse and ≤1 stated | Pass |
| Preserve weakly contradicted assignments and flag them | `reenrich.py:290–292` | Pass |
| Respect manually confirmed sides | `reenrich.py:282–289` | Pass |
| Use only earlier games | `sides.py:125–129`, `reenrich.py:231–236` | Pass |
| Count each account once using its latest affiliation | `sides.py:150–175` | Pass |
| Withhold inference when an established team has no known players present | `reenrich.py:301–317` | Pass |

The automatic rules are **temporally leak-free**. History explicitly excludes equal and later start times. Re-enrichment processes matches chronologically and records each accepted assignment after evaluating it.

Manual corrections use later roster evidence in some cases, as disclosed in `docs/research/discovery-review.md`. These are curated inputs to the automatic process.

### Archive verification

I independently recomputed roster votes from the compressed archive using the preceding three games per team.

| Match | Action | Amber | Sapphire | Recomputed support |
|---|---|---|---|---:|
| 39943414 | Swap | PKP | Lil Troops | 11–0 |
| 40948993 | Swap | Buff Enjoyers | Abrahams | 12–0 |
| 43837373 | Swap | The Baroness Hotel | Hydra Nation | 11–0 |
| 48759374 | Swap | Sneaky Golem | Bird with Clock | 10–0 |
| 57586402 | Swap | Lowkey W | Leviathan | 12–0 |
| 116137293 | Infer | Abrahams | Kastalia | 9–1 |
| 119938837 | Infer | Vanguard | Team Serious | 6–0 |
| 126823012 | Infer | Requiem | YFP | 5–0 |
| 135842221 | Infer | Aimerz | YFP | 5–0 |
| 143856448 | Infer | YFP | Cloud9 | 12–0 |

All **77 inferred orientations and five automatic swaps** satisfy the approved thresholds.

One historical evidence count differs on the current archive. Match `85835174` records 10–0 and now recomputes to 11–0. Excluding subsequently fetched match `85256685` reproduces 10–0 exactly. The recorded evidence was accurate when the decision was made, and the orientation remains unchanged.

### Systematic attribution risk

The principal limitation is that previously inferred assignments become evidence for later games. An incorrect initial assignment could consequently reinforce itself within a series. The rule also cannot independently identify a misnamed opponent from orientation votes alone.

I found no verified instance of either mechanism producing an incorrect attribution in the revised dataset.

- All 77 inferred games have supporting majorities, with 76 unanimous.
- No eligible game has more reverse than stated votes after the corrections.
- An in-memory replay restoring the five reversed assignments and removing inferred sides reproduced the current registry, including a simulated discovery promotion.
- A subsequent pass over all 535 accepted matches produced zero changes, zero flags and zero undecided grouped games.

The remaining 48 `eligible_no_sides` matches are ungrouped records without assigned teams.

## 3. New findings

**None at P0, P1 or P2 severity.**

Verification included 103 passing targeted offline tests, independent archive vote reconstruction, in-memory re-enrichment replay, all grouped export score checks, and the ten-match database-to-export comparison.

Phase 2 sign-off: no open medium-or-higher findings.