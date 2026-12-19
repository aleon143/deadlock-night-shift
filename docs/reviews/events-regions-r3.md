## Round 3 review

**Two P2 findings. No P1 findings.**

### Previous findings

- **ER-1 — Resolved for week 61.** Replayed the [real placeholder](https://dlns-stats.co.uk/week/61) `-1797127013656` individually and alongside all 13 real games in both orders. Discovery held it without registry changes or conflicts. The in-memory rebuild confirmed Buff Enjoyers won 2–1, ranked first in EU, and had zero unavailable games.
- **ER-2 — Resolved.** `site/src/pages/events/index.astro:21–23` visibly explains the overlapping counts. Confirmed in rendered HTML.

### P2 — Placeholder handling depends on candidate order

`src/dlns/discover/merge.py:224–244`

The guard checks only the existing registry format. It misses a known format supplied by the incoming candidate when the series is new or its registered format is `unknown`.

**Evidence:** Added a Game 4 placeholder to the week 1 feed fixture, whose bracket specifies `bo3`.

| Candidate order | Result |
|---|---|
| 4, 1, 2 | Unavailable Game 4 added |
| 2, 1, 4 | Game 4 held |

The first ordering produces `game-number-over-format` with zero blocking validation errors.

**Smallest fix:** Use the registered format when known, otherwise `ref.format`. Apply the guard before creating or reconciling the series. Test both orders.

### P2 — A held placeholder can still prevent series completion

`src/dlns/discover/merge.py:229–242,435–440`  
`src/dlns/discover/dlns_week_pages.py:148–155`

The adapter assigns `unresolved` to every candidate in a series containing a placeholder. Holding Game 4 does not remove that status from the three real games.

**Evidence:** Replayed week 61 after changing only the final’s initial status to `in_progress` in memory.

- Without Game 4, the final became `completed`, with Buff Enjoyers winning.
- With Game 4, discovery held the placeholder but changed the final to `unresolved`. A subsequent clean replay left it unresolved.

**Smallest fix:** Exclude over-format placeholders from series-status derivation once the format is known. Add a regression test starting with an in-progress series.

### Verification

110 Python tests and 40 Vitest tests passed. All 33 inferred regions agree with the opponent graph. Playwright and axe were not rerun.

Read-only review of `main...05d67de`.