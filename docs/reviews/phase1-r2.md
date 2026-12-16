# Phase 1 review — Round 2

**Verdict: Changes required.** Seven previous findings are resolved, one is partially resolved, and the HTTP client deferral is acceptable. I identified two new P2 findings.

Reviewed `phase1-foundation` at `7d6446d`, including the specified commits and the merged site scaffold. No files were modified.

## 1. Reassessment of round 1 findings

| ID | Original severity | Verdict | Evidence |
|---|---|---|---|
| P1-2 | P1 | **Resolved** | `src/dlns/registry/series_result.py:36–57` adds shared gap detection and prevents inference when gaps exist, preserving awarded winners. Regression test at `tests/registry/test_registry_series_result.py:114`. |
| P1-3 | P1 | **Partial** | `src/dlns/db/schema.sql:369–390,492–500` introduces the correct additive denominator and handles absent histories and incomplete player counts. Entirely missing intermediate timestamps remain undetected. See reproduction below. |
| P1-4 | P2 | **Resolved** | `contracts/defs.schema.json:892–902,1037–1047` permits null regions in both affected definitions while retaining the existing region vocabulary. |
| P1-5 | P2 | **Resolved** | `src/dlns/domain/objectives.py:116–124` and `src/dlns/db/schema.sql:398–409` agree on simultaneous opposing captures being undecided. Same-side simultaneous captures remain decided. Both layers have regression coverage. |
| P1-6 | P2 | **Resolved** | `src/dlns/db/schema.sql:216–220` uses `IS NOT DISTINCT FROM` against the canonical lane mapping. The raw-lane domain constraint remains intact. Both asymmetric null cases have negative tests. |
| P1-7 | P2 | **Resolved** | `src/dlns/registry/models.py:70–73,154` and `src/dlns/db/schema.sql:85` enforce 1–99. The gap helper therefore materializes at most 99 integers for validated inputs. |
| P1-8 | P2 | **Resolved** | `src/dlns/registry/fetch_state.py:74–79,91–97` respects both the stored retry timestamp and ISO-week restriction. The regression test at `tests/registry/test_registry_fetch_state.py:115` covers the deferred retry. |
| P1-9 | P2 | **Resolved** | `site/src/styles/tokens.css:18` uses `#628097`. Independently calculated contrast against `#203040` is **3.24:1**. `site/tests/tokens.test.ts:58–62` covers all four backgrounds. |

### P1-3 — Remaining defect

**Severity:** P1, retained from round 1  
**File:** `src/dlns/db/schema.sql:379–390,497`

**Description.** Snapshot completeness is calculated exclusively over timestamps that have at least one recorded player row. An entirely absent timestamp contributes nothing to `BOOL_AND(t.complete)`.

**Evidence.** I reproduced this against the in-memory DuckDB fixture for match `152324662`. It initially contains 12 player rows at each of 720, 1800 and 2591 seconds.

After removing all 12 rows at 720 seconds, the winning team's facts were:

| Measure | Before | After |
|---|---:|---:|
| `comeback_wins` | 0 | 0 |
| `comeback_decided_wins` | 1 | 1 |

The remaining timestamps each have 12 players, so `all_complete` remains true.

This contradicts `docs/schema.md:185`, which excludes wins with missing or incomplete snapshots when no comeback was observed. The expected snapshot cadence is documented in `docs/implementation-plan.md:121`.

The existing regression at `tests/db/test_facts.py:191–203` covers deleting one player and deleting the entire history, leaving this intermediate case uncovered.

**Impact.** A missing sample can conceal the only qualifying deficit. Such wins still depress the comeback rate.

**Remediation.** Establish expected snapshot coverage from match duration and the documented sampling cadence, or persist an authoritative completeness indicator during ingestion. Require complete coverage for negative comeback decisions, while retaining positive decisions whenever a qualifying deficit was observed. Add a regression that removes an entire expected timestamp while preserving other complete timestamps.

## 2. P1-1 — HTTP client deferral

**Accepted for phase 2.**

The decision in `docs/review-log.md` is consistent with the roadmap:

- `docs/implementation-plan.md:515` assigns scaffolding, contracts, schema documentation, registry formats and fixtures to phase 1.
- `docs/implementation-plan.md:516` assigns ingestion and archival to phase 2.
- `docs/implementation-plan.md:575` defines the phase 1 acceptance criteria without requiring operational HTTP transport.

I would retain P1-1 as a deferred phase 2 obligation and remove it from the phase 1 blocking findings. Its original requirements concerning throttling, timeouts, Steam fallback suppression, transient retries and mocked testing remain applicable.

## 3. New findings

### P2 — Switching back from the chart table leaves an empty chart

**File:** `site/src/components/ChartFrame.svelte:62–86`; `site/src/components/SoulLeadChart.svelte:174–197`

**Description.** The chart/table toggle destroys the element containing the Plot SVG. Returning to chart mode creates a new element without initializing the chart again.

**Evidence.**

- `ChartFrame` conditionally renders either the table or the chart's children.
- `SoulLeadChart` imperatively inserts its SVG using `host.replaceChildren(svg)`.
- Chart initialization and `ResizeObserver` registration happen inside `onMount`.
- Switching the frame's display mode recreates the chart host while leaving the parent `SoulLeadChart` component mounted. The observer remains associated with the previous element, and `ready` remains true.
- `site/e2e/gallery.spec.ts` tests switching to table mode but never switches back.

**Impact.** After selecting **Show as table** followed by **Show as chart**, the visualization can remain blank until the page is reloaded.

**Remediation.** Preserve the chart host while toggling visibility, or initialize drawing and observer registration through a reactive effect tied to the current host element. Disconnect the previous observer during cleanup. Add a Playwright regression that switches both ways and verifies the recreated SVG is visible.

### P2 — Tooltip content cannot be hovered

**File:** `site/src/components/Tooltip.svelte:28–29,73,96`

**Description.** The tooltip closes when the pointer leaves its trigger and prevents pointer interaction with the tooltip itself. This fails the hoverable-content requirement of WCAG 2.2 SC 1.4.13.

**Evidence.**

```svelte
onmouseenter={() => (open = true)}
onmouseleave={() => (open = false)}
```

The bubble also specifies:

```css
bottom: calc(100% + 8px);
pointer-events: none;
```

Moving the pointer from the trigger toward the bubble crosses an eight-pixel gap and closes the tooltip. Even without that gap, the bubble cannot receive pointer events.

The gallery uses this component at `site/src/pages/dev/components.astro:320` to explain first guardian rate.

**Impact.** Users who need to move their pointer over explanatory text, including users of screen magnification, cannot keep that content visible while reading it.

**Remediation.** Allow pointer events on the bubble, provide a continuous hover region between the trigger and bubble, and keep the tooltip open while either region is hovered or the trigger is focused. Preserve Escape dismissal. Add a browser test that moves the pointer onto the visible tooltip.

## 4. Verification and scope

- **90 focused backend tests passed**, covering facts, schema constraints, objectives, series results and retry state. The on-disk database test was excluded to preserve the read-only requirement.
- Independently reproduced the remaining P1-3 defect using an in-memory database.
- Independently recalculated the P1-9 contrast ratio.
- Reviewed the site source, fixtures, configuration, tests and CI workflow statically. I did not run the site build or Playwright because those commands produce filesystem artifacts. The two new site findings are based on source inspection.
- Found no additional substantiated medium-or-higher build or CI findings.

## 5. Recommendation

| Outstanding item | Severity | Phase 1 disposition |
|---|---|---|
| P1-3 — Entire missing snapshot timestamps | P1 | Fix |
| Chart restoration after table view | P2 | Fix |
| Tooltip hover accessibility | P2 | Fix |
| P1-1 — Operational HTTP client | P1 | Accepted deferral to phase 2 |

**Phase 1 sign-off remains blocked** under the acceptance criterion in `docs/implementation-plan.md:575` requiring no open medium-or-higher architecture review findings.