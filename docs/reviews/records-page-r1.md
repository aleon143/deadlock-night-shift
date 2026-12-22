# records-page review, round 1

## Findings

### F1. P2: Total rankings still expose and fetch for an inapplicable Min games filter

`site/src/components/LeaderboardsExplorer.svelte:120`

Min games remains visible in Total mode, including its scope pill. Totals ignore that threshold, but changing it triggers an unnecessary facts request that can replace an available ranking with an error.

**Evidence:** With the committed fixture, ?stat=win_rate&mode=total&min=30 displayed “Min games 30+” above a leader with seven games. Returning HTTP 503 for the facts request produced an error despite the exported total being available. The owner decision requires Min games only where it applies.

**Smallest fix:** Hide min for effective total rankings and ignore it in isDefault using the selected default board's supported modes. Preserve it for switching back to averages. Add a regression test with a failed facts request.

### F2. P2: Phone filter expansion skips the newly revealed controls in keyboard order

`site/src/components/FilterBar.svelte:107`

The More filters button follows all the controls it reveals. Focus stays on the button after expansion, so pressing Tab skips every newly available scope filter. Keyboard and forward-reading screen-reader users must navigate backwards to find them.

**Evidence:** Mounted the component with the phone disclosure visible and activated it with focus on the button. The resulting DOM order was Statistic, Event, Last events, Region, Stage, Patch, Side, Fewer filters, Reset. Focus remained on Fewer filters.

**Smallest fix:** Place the disclosure button before the extra fields in DOM order, or move focus to the first revealed field on expansion. Add a phone keyboard regression test.

### F3. P2: Compare percentile bars lose the metric's sample size along with the warning

`site/src/lib/compare.ts:124`

Removing the warning also removes the game count previously displayed beside ranked percentiles. The owner explicitly retained sample sizes. The ranking pool and the player's total games cannot establish how many observations contributed to a metric with missing values.

**Evidence:** With two fixture games and damage missing from one, the damage percentile detail was “rank 67 of 74” despite the metric having just one observation. The previous implementation passed metricValue(summary, metric).n to percentileView, and the change removes both that argument and its regression assertion.

**Smallest fix:** Pass the metric's own n to percentileView and display it as a plain game count for ranked values, without a warning or threshold-dependent styling. Restore a test where n differs from total games.

**Verification:** Reviewed all 46 changed paths against the pinned commits, owner decisions, plan and contracts. Mounted the Svelte explorer in memory with jsdom, verified all 16 offered legacy statistic links, and reproduced the findings using fixture data. Full Playwright and axe runs were skipped in the read-only sandbox.

Reviewed commit: `5304091a98ed4c9707e35c8b6bbc93fd21a2a6b6` against `origin/main` (merge base `a24a2de245b4f65be6dd02e0c24974bfa17ba2f6`)
