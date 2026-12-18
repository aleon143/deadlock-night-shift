## Round 2 verdicts

| Finding | Verdict | Evidence |
|---|---|---|
| P4-9 · P2 | **Resolved** | `data/nightshift/events.csv:70–71` contains both renamed weeks. All 68 weekly names match `week_event()`. All 39 normalization tests passed. Both branches’ owner decisions are preserved. |
| P4-10 · P2 | **Resolved** | `site/src/components/leaderboards-model.ts:228–231` uses the correct units. Reproduced one match with 12 missing damage observations and missing duration. The notes report “12 player performances” and “1 match” respectively. |
| P4-11 · P2 | **Resolved** | `site/src/lib/entity-tables.ts:785–790` separates the heading from the cutoff. A scheduled historical series with zero games correctly produces “Series preview” while retaining its historical cutoff. |

## New findings

### P2 — Officially awarded series without games are labeled as previews

**`site/src/lib/entity-tables.ts:786–788`**  
**`site/src/pages/series/[id].astro:46`**

The new heading logic requires a registered game to display “Series result”. An official award establishes a result independently of registered games under plan §11.

**Evidence** — Added a completed series with `awarded_winner: kastalia` and zero games to an in-memory registry. Registry validation and export contract validation both passed. Executing the page helpers produced:

- `seriesFraming()` → “Series preview”
- `seriesView()` → “Kastalia won (awarded)”

The previous cutoff-based heading displayed “Series result” for this case. No current registry series triggers this regression.

**Smallest fix** — Pass `result_source` into `seriesFraming()` and display “Series result” when an official award exists or games are registered. Keep `played` separate and use an appropriate empty-games message for awarded series. Add a regression covering an award without games.

---

**Verification** — Rebuilt all 548 matches in memory. All 293 registered series payloads and both synthetic cases passed contract validation. Executed the affected TypeScript helpers directly. Browser-level Playwright and axe checks were not rerun. No files were edited.