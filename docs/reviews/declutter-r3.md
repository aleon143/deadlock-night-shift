## Round 2 verdicts

All six findings are **Resolved** in `af37f4d`.

| Finding | Verdict | Evidence |
|---|---|---|
| Rank and statistic concatenation | Resolved | `site/src/pages/index.astro:234–235,252` hides the visible digit from assistive technology and supplies an accessible rank label. The resulting text is `Rank 1: 20.50` and `Rank 1: 1,402`. |
| Duplicate patch labels | Resolved | `site/src/lib/chart.ts:47–71` extracts dates and handles collisions. Observable Plot rendered distinct `11-04-2026` and `11-30-2026` labels for hero 78. |
| Overlapping chart ticks | Resolved | `site/src/components/FormChart.svelte:68–84` and `site/src/lib/chart.ts:37–44` account for margins and band padding. At 268 px, fixture hero 1 now displays one event label. |
| Missing runners escape rank tests | Resolved | `site/e2e/declutter.spec.ts:325–360` derives expected counts, ranks and player links from fixture groups. |
| Hero bars accept the wrong metric | Resolved | `site/e2e/declutter.spec.ts:298–319` targets the Pick rate column and checks relative widths. All ten rendered full-export widths matched. |
| Hover assertions fail on touch devices | Resolved | `site/e2e/declutter.spec.ts:449–455,489–495` branches on hover capability. The existing QA report passes both tests across all three projects. |

## New findings

**P2 — `site/e2e/declutter.spec.ts:359` — Runner rank assertion fails for mixed sample sizes.**

The locator selects every `.visually-hidden` descendant. When performers have mixed sample sizes, low-sample runners also receive a compact badge (`site/src/pages/index.astro:255`) containing another visually hidden span (`site/src/components/LowSampleBadge.svelte:17`).

**Evidence:** The full export’s Night Shift Open 1 contains performers with 2–11 games. Reproducing its low-sample runner markup in memory yielded two matches, `Rank 2:` and `Low sample: 2 games`. Playwright’s single-element text assertion fails on that valid markup.

**Smallest fix:** Scope the locator to `.runner-who > .performer-rank + .visually-hidden` and add a mixed-sample regression case.

Review was read-only and scoped to `af37f4d`. I verified rendered markup and chart output in memory and inspected the existing QA report. I did not rerun Playwright.