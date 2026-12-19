## Round 4 review

**One P2 remains. No P1 findings.**

### Previous findings

- **ER-1(a) — Resolved.** All six candidate orders held Game 4 for new, unknown-format and registered `bo3` series.
- **ER-1(b) — Partial.** Week 61 now completes correctly with the placeholder first or last. The repository adapter still exhibits the same defect, detailed below.
- **ER-2 — Resolved.** `site/src/pages/events/index.astro:21–23` visibly explains the overlapping counts.

### P2 — Held repository placeholders still prevent completion

`src/dlns/discover/dlns_repo.py:174–182`  
`src/dlns/discover/candidate.py:63–66`  
`src/dlns/discover/merge.py:446–452`

The repository adapter sets `UNRESOLVED` directly when any placeholder is unflagged. It leaves `placeholder_games` empty, so `status_for()` cannot exclude an over-format placeholder.

**Evidence:** Added an unflagged Game 4 to the week 1 repository fixture and replayed it against an in-progress series using the archived match results.

| Input | Status | Hydra Nation series wins |
|---|---|---:|
| Two real games | completed | 1 |
| Same games plus held Game 4 | unresolved | 0 |
| Subsequent clean replay | unresolved | 0 |

All six candidate orders reproduce this. The score remains 2–0 throughout.

**Smallest fix:** Pass unflagged repository placeholder numbers through `SeriesRef.placeholder_games` and defer their status effect to `status_for()`. Preserve existing flagged forfeit and unavailable semantics. Add an adapter-to-merge regression test covering Games 3 and 4.

### Verification

- Week 61 in-memory rebuild confirmed Buff Enjoyers won 2–1 and ranked first in EU.
- Week 66 Aimerz+ versus Ntmr remained unresolved at 1–1, including when rediscovered from scratch.
- All 33 inferred regions agree with the opponent graph.
- 112 Python tests and 45 Vitest tests passed. Vitest used a cache-free configuration because the Svelte plugin requires filesystem writes.
- Playwright and axe were not rerun.

Read-only review of `main...9f68957`.