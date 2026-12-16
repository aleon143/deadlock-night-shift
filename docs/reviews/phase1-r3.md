## Phase 1 review — Round 3

Reviewed `phase1-foundation` at `847a074`. No files modified.

| Finding | Verdict | Evidence |
|---|---|---|
| P1-3 — Missing snapshot timestamps | **Resolved** | `src/dlns/db/schema.sql:368–413` generates expected timestamps from match duration and cadence. Missing timestamps explicitly fail completeness. Regression tests verify complete and missing histories while preserving observed comebacks. |
| P1-10 — Chart after table toggle | **Resolved** | `ChartFrame.svelte:85–87` preserves the chart host while hidden. `SoulLeadChart.svelte:67–69,182–194` retains the resize observer and supports redraw. Playwright regression verifies SVG visibility and width after switching back. |
| P1-11 — Tooltip hover | **Resolved** | `Tooltip.svelte:26–32,100–128` provides a continuous hover bridge, enables pointer interaction with the open bubble and supports window-level Escape dismissal. Playwright regression traverses the gap and verifies dismissal. |

**New P0/P1 findings:** None introduced by HEAD.

**Verification:** All 18 database facts tests passed. Frontend changes and Playwright regressions were reviewed statically to preserve the read-only requirement.

Phase 1 sign-off: no open medium-or-higher findings.