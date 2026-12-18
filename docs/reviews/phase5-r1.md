### P2 — Percentile explanation misstates the ranking population

`site/src/components/CompareExplorer.svelte:192`, `src/dlns/export/glossary.json:298`

`scopePlayers` counts everyone with a game, including players below the threshold. The glossary also incorrectly guarantees that the best value scores 100.

**Evidence:** With three players having 10, 10 and 1 games, and identical win rates, I reproduced `scopePlayers = 3`, a qualifying pool of 2, and a 50th percentile for both leaders. The deliberate lower-rank tie calculation is correct.

**Smallest fix:** Describe eligibility without using `scopePlayers` as the qualifying count. Explain that only an untied maximum is guaranteed 100. Add a mixed-threshold, tied-maximum regression test.

### P2 — Comparison omits promised low-sample warnings

`site/src/lib/compare.ts:86–93,246–255`

The comparison caption promises warnings below 10 games, but neither the metric cells nor their rows carry a low-sample indicator.

**Evidence:** A one-game player produces `100.0%` with `CI 21–100% · 1 game` and no warning. Lowering the percentile threshold to 1 also removes the unranked explanation. The inherited phase 3 constraints require low-sample badges.

**Smallest fix:** Render a per-player warning using each metric's denominator or `n`, independently of the percentile threshold. Test players on opposite sides of the threshold.

### P2 — Patch trends conceal the actual souls/min sample size

`site/src/lib/patch-trends.ts:81–87`

The row uses overall games for its low-sample flag and discards the souls/min observation count. Abandoned games count toward the record but are excluded from per-minute statistics under §11.

**Evidence:** I reproduced a patch containing 10 games and one abandon. Souls/min used nine games, while the rendered row showed 10 games, `lowSample: false` and no separate denominator.

**Smallest fix:** Include `s.souls_per_min.n` and flag that metric independently when its sample differs from the games column. Add an abandonment regression test.

### P2 — First-series roster fallback contradicts the page's cutoff statement

`site/src/pages/series/[id].astro:90,115,144`

The fallback intentionally includes the current series and later games, but the page introduction still says roster statistics count only games before the cutoff.

**Evidence:** `shift06-apac-finals` is the only registered series for AUSKR and Team Focus. Its fallback includes the finals themselves, while the introduction describes the statistics as the form brought into the series.

**Smallest fix:** Limit the introductory cutoff statement to head-to-head and recent form, and refer readers to each roster's caption. Extend the existing fallback journey to check both statements agree.

### P2 — Identical player handles make comparisons ambiguous

`site/src/components/CompareExplorer.svelte:180–182,201–202,215`

Column headers, percentile labels and hero-pool captions identify players solely by their display names.

**Evidence:** The pinned names contain two `Mayonese` accounts, `914913299` and `1217629348`, and two `rocaine` accounts, `279125228` and `1822530191`. Comparing either pair produces identical column headers and indistinguishable accessible percentile labels.

**Smallest fix:** When names collide, append the account ID to each player's display label throughout the comparison and picker suggestions. Test a shared URL containing two distinct accounts with the same handle.

### P2 — Coverage's sticky match column can obscure all source notes on mobile

`site/src/lib/source-notes.ts:40–42`, `site/src/pages/coverage/index.astro:121`

The first column combines both team names and the match ID in an unwrapped, sticky cell.

**Evidence:** Using the project's Inter font metrics, match 43837373 requires approximately 373 px for `The Baroness Hotel vs Hydra Nation`, its ID, spacing and padding. A 375 px viewport leaves 343 px inside the page container. The sticky column therefore occupies the entire scrollable viewport and obscures the remaining columns.

**Smallest fix:** Use the match ID alone as the sticky column and move the matchup into a separate column. Add a narrow-viewport test confirming the source link and note can be read.

### P2 — New navigation entries overflow the header

`site/src/lib/nav.ts:34–35`

Adding Ratings and Compare exceeds the existing single-row header's available space above its 880 px wrapping breakpoint.

**Evidence:** At 1024 px, the project's font metrics give approximately 784 px for navigation, 237 px for branding and 96 px for container padding and gaps. That totals 1,117 px before allocating any space to global search.

**Smallest fix:** Enable the existing wrapped navigation layout at a wider breakpoint or allow the navigation itself to scroll independently. Test header overflow and search visibility at 1024 and 1280 px.

### P2 — New contracts ship without the required version bump

`src/dlns/export/pipeline.py:70,90`, `tests/export/test_source_notes.py:26`

Both new files retain the previous contract-set version, contrary to `docs/schema.md:269–281`, which requires a minor bump for additional contracts or files.

**Evidence:** An in-memory export produced `schema_version: "1.0.0"` for both `source-notes` and `page-ratings`. The new source-notes test explicitly locks in that version.

**Smallest fix:** Bump the contract set to `1.1.0`, update version assertions and generated artifacts, and record the change in the review log.

### P2 — Ratings journey can pass without rendering the chart

`site/e2e/ratings.spec.ts:35`

The chart assertion selects the first SVG inside the figure, which is the table-toggle icon.

**Evidence:** `ChartFrame.svelte:44` renders that SVG before the chart host. Consequently, the assertion succeeds even if `RatingChart.svelte` never draws the rating history.

**Smallest fix:** Target `.plot svg` and assert that its game markers match `team.history.length`. Keep the existing accessible-table assertions.