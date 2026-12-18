## Round 1 verdicts

| Finding | Verdict | Evidence |
|---|---|---|
| P5-1 | **Not resolved** | `site/src/lib/compare.ts:139,152` — The qualifying-pool explanation is corrected, but rounding still displays tied leaders as the 100th percentile. |
| P5-2 | **Not resolved** | `site/src/lib/compare.ts:97–101,201` — Side-by-side cells and percentile bars now warn correctly. Hero-pool souls/min still omits the warning when its sample falls below 10 independently of games. |
| P5-3 | **Resolved** | `site/src/lib/patch-trends.ts:87–92` — Reproduced 10 games with one abandon. Souls/min displays `1,000` and `9 games · low sample`. |
| P5-4 | **Resolved** | `site/src/lib/series-roster.ts:74–82` — The cutoff applies to head-to-head and recent form. The introduction names fallback teams and explicitly includes the current series. |
| P5-5 | **Resolved** | `site/src/lib/compare.ts:270–280`, `site/src/lib/search-index.ts:53–68` — Reproduced distinct Mayonese labels containing `914913299` and `1217629348` in both comparison and picker logic. |
| P5-6 | **Resolved** | `site/src/lib/source-notes.ts:31–48` — Match 43837373 now has a separate matchup column. The sticky cell contains only `Match 43837373`. A 375 px regression journey checks visibility. |
| P5-7 | **Resolved** | `site/src/layouts/AppShell.astro:153–165,235–239` — Navigation occupies its own horizontally scrollable row. The new journey checks search and every navigation link at 1024 and 1280 px. |
| P5-8 | **Resolved** | `src/dlns/export/common.py:14`, `tests/contracts/test_contracts.py:48–55` — Contract set and examples use `1.1.0`. All 109 contract tests passed. |
| P5-9 | **Resolved** | `site/e2e/ratings.spec.ts:36–38` — The assertion targets `.plot svg` and requires one dot per history entry, excluding the toggle icon. |

## Outstanding findings

### P2 — P5-1: Rounded percentiles contradict the new explanation

`site/src/lib/compare.ts:139,152`

The explanation says only an untied best value scores 100. The displayed ordinal still rounds nonmaximum values to 100.

**Evidence:** With 200 qualifying players and two tied leaders, I reproduced `fill: 99.5`, `text: '100th percentile'`, `detail: 'rank 1 of 200'` for both. An untied runner-up also displays `100th percentile` with `rank 2 of 200`.

**Smallest fix:** Reserve the displayed 100th percentile for an exact value of 100. Show sufficient precision for values that would otherwise round up to 100. Add tied-leader and runner-up regression cases with 200 players.

### P2 — P5-2: Hero-pool low-sample warnings remain incomplete

`site/src/lib/compare.ts:97–101,195–201`

The new `metricCell` warning requires an explicit threshold. Hero-pool calls omit it, leaving the row-level games flag as the only warning.

**Evidence:** I reproduced 10 games on one hero with one abandon. The hero row returns `lowSample: false` and souls/min `sub: '9 games'`. The side-by-side table correctly returns `9 games · low sample` for those same observations.

**Smallest fix:** Pass `lowSampleThreshold` to the hero-pool souls/min cell when its sample differs from the row's games. Add a regression test covering the abandonment case.

## New finding

### P2 — Header clearance is applied twice to fragment navigation

`site/src/styles/base.css:18`, `site/src/pages/glossary/index.astro:125`, `site/src/pages/dev/components.astro:700`

The root scroll padding and target scroll margin each reserve 104 px. These offsets accumulate during fragment navigation, placing the target 208 px below the viewport's top edge. Both remain active when the header becomes static on phones.

**Evidence:** The compiled CSS contains both declarations. At a 320 × 180 CSS-pixel viewport, such as a 1280 × 720 window at 400% zoom, following `/glossary/#elo` can position the destination entirely below the visible viewport. The previous combined offset was 144 px. The new header journey checks horizontal visibility exclusively.

**Smallest fix:** Keep header clearance in the root `scroll-padding-top`, remove the duplicate target margins, and reset the root clearance when the header becomes static. Add a short-viewport fragment-navigation test asserting the destination heading is visible.

---

Review was read-only. I ran the contract tests and in-memory TypeScript reproductions. Browser journeys were inspected but not executed.