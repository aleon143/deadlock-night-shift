## P1 High

1. **Compare reports the wrong percentile population.** `site/src/components/CompareExplorer.svelte:91` describes `scopePlayers` as players meeting the minimum-game threshold. `site/src/lib/compare.ts:288` returns every player in scope. The fixture contains 55 players, none with 10 games, yet the caption claims 55 qualify. This regresses P5-1 in `docs/review-log.md:59`.
   
   **Fix:** Remove the population count from the percentile caption. Keep the threshold and per-metric pool sizes. Add a rendered-caption regression test with mixed eligibility.

## P2 Medium

2. **Hovered loss cells fail WCAG AA contrast.** `site/src/components/DataTable.svelte:524–526,709–712` overlays the 12% accent tint on `--surface-2`. The resulting background is approximately `#20424d`, giving `--loss` (`#ff7b7b`) only **4.30:1** against the required 4.5:1. Negative signed values have the same problem. The first recent match on fixture `/hero/20/` reproduces it. `site/tests/tokens.test.ts:52–58` checks plain surfaces only.

   **Fix:** Reduce the hover tint to 10% or use `--surface-1` underneath it. Test contrast against the composited background.

3. **The Events note restores an ambiguity about counted games.** `site/src/pages/events/index.astro:22` removes the explanation that games without sides are already counted. `site/src/lib/entity-tables.ts:392,455–456` includes them in both columns. The registry has 15 eligible games, 48 without sides and one pending for Open 1, so readers see 63 counted alongside 48 without sides and one pending. This regresses ER-2 in `docs/review-log.md:101`. The corresponding assertion was removed at `site/e2e/j4-event-standings.spec.ts:60–62`.

   **Fix:** Keep a short visible clarification such as “Games without sides count for players and heroes only. See coverage.” Restore the regression assertion.

4. **The first-meeting collapse can hide actual head-to-head history.** `site/src/pages/series/[id].astro:149,180–198` determines first meetings solely from the series list. `src/dlns/export/head_to_head.py:107,117–122` explicitly includes ungrouped eligible games in the game record. A pair with an earlier ungrouped victory and no earlier series would incorrectly display “First meeting.” The collapse also removes the existing full head-to-head link from six of the nine fixture series.

   **Fix:** Require both an empty series list and zero prior games before claiming a first meeting. Preserve the conditional full-history link and test the ungrouped-game case.

5. **Result colours remain absent from several result displays.** `site/src/pages/series/[id].astro:168–173` renders the decided series score as one unstyled string. `site/src/components/LatestEventPanel.astro:44–56` renders the final without winner or loser colours. `site/src/lib/entity-tables.ts:479–480,905–906` still supplies plain W–L strings to standings and head-to-head tables. The fixture APAC final shows Team Focus winning 2–0 in both untreated displays.

   **Fix:** Render separate outcome-aware score and W–L spans using the existing tokens. Reuse `seriesOutcome()` for series results, retain neutral styling for unresolved results, and add computed-colour tests for these displays.

6. **Some glossary links give the wrong counting rules.** `site/src/components/LeaderboardsExplorer.svelte:222` always links to `#win_rate`, including when the selected metric is Games or KDA. `site/src/pages/team/[id].astro:85` and `site/src/pages/teams/index.astro:15` remove the known-sides qualification and point to a glossary entry that includes unknown-side games (`src/dlns/export/glossary.json:26–29`). Team records exclude those games under plan §11.

   **Fix:** Bind the leaderboard link to `board.metric_id`. Retain a concise known-sides qualification for team records or provide a team-specific glossary entry. Assert the actual destinations and eligibility text.

7. **The new treatments bypass the tokens-only requirement.** `site/src/styles/base.css:133,177,208–217,327,335` hard-codes accent and winner RGB values. `site/src/components/DataTable.svelte:522` introduces another literal zebra fill. Changing the semantic tokens would leave these treatments behind.

   **Fix:** Derive translucent colours with `color-mix()` and the existing tokens, or introduce documented §13 tokens with corresponding gallery samples.

8. **The result-colour tests can pass after losing the behaviour they claim to verify.** `site/e2e/results-colour.spec.ts:62–63` searches the entire row for the winner name, which matches the winning team cell itself even if the Winner column disappears. Lines 88–91 skip assertions when the outcome classes are absent. The selected series fixture contains three wins and one loss, so both assertions can be mandatory.

   **Fix:** Target the Winner column explicitly, compare it with the fixture's winning side, and assert the expected recent-form counts and colours unconditionally.