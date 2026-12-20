## Round 1 verdicts

- **Resolved** — `site/src/components/PatchTrendSection.astro:21–29`. Cloud9’s five-row preview and 22-row full table have distinct scope notes, correctly referenced through `aria-describedby`.
- **Resolved** — `site/e2e/declutter.spec.ts:74–111`. The shared gallery components exercise ten series and eight patches, checking preview ordering and disclosure contents.

## New findings

**P2 — `site/src/pages/index.astro:234–235` — Leader rank runs into the statistic in plain text.**

The generated HTML contains `<span>1</span>20.50` without a separator. Fono’s KDA becomes `120.50` in `textContent`, and the souls-per-minute value becomes `11,402` instead of `1,402`. Visual styling distinguishes the numbers, but text extraction loses that distinction.

**Smallest fix:** Add an explicit textual separator and an accessible rank label. Test the rendered leader text against the fixture value.

**P2 — `site/src/lib/chart.ts:36–38` — Different patches receive identical axis labels.**

The full export produces duplicate shortened labels for six heroes. On `/hero/78/`, the November 4 and November 30 patches both render as `Minor Updat…`, despite having win rates of 33.3% and 0%. I reproduced this with Observable Plot at 1,198 px.

**Smallest fix:** Extract the date from dated update names before truncating. Add a regression test using both November patches.

**P2 — `site/src/components/FormChart.svelte:80` — Tick thinning overestimates available axis space.**

At a 334 px viewport, the chart host is 268 px wide. `thinTicks` retains both event labels for fixture hero 1. Observable Plot places their centers 86 px apart after margins and band padding. The bundled Inter font requires approximately 95 px to separate them.

**Smallest fix:** Calculate tick capacity from the usable plotting width, accounting for margins and band padding. Add a narrow-width regression test.

**P2 — `site/e2e/declutter.spec.ts:313–315` — Removing every runner still passes the rank tests.**

I removed `.runners` from all four tiles in an in-memory copy of the rendered home page. Every rank assertion still passed because the expected sequence is sliced to the observed length. The earlier player-count assertion also accepts one player, although every fixture group contains three.

**Smallest fix:** Derive the expected count and player order from each fixture metric group, capped at three. Assert the corresponding ranks and player links.

**P2 — `site/e2e/declutter.spec.ts:297–303` — The hero bar test accepts the wrong metric.**

Moving every bar from Pick rate to Win rate leaves zero pick-rate bars while satisfying both the bar and ring assertions. I reproduced this against the rendered home table.

**Smallest fix:** Assert that each row’s Pick rate cell contains its hero-coloured bar and that its width matches the fixture pick rate relative to the column maximum.

**P2 — `site/e2e/declutter.spec.ts:405,440` — Hover assertions conflict with touch QA projects.**

Both tests unconditionally require a shadow change. The phone and tablet projects enable touch emulation (`site/playwright.qa.config.ts:37`), while the glow requires `(hover: hover)` in `base.css:192`. On a non-hovering device, the correct unchanged shadow fails these assertions.

**Smallest fix:** Branch on `matchMedia('(hover: hover)').matches`. Require the glow on hovering devices and an unchanged shadow otherwise.

Review performed read-only using the existing build, fixture and full-export data, and in-memory DOM and Plot checks. I did not rerun the Playwright suite.