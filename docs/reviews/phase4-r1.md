### P1 — Completed series leak future results into their previews

**`src/dlns/export/head_to_head.py:161`**

A missing first-game timestamp produces an unrestricted cutoff, even for completed historical series.

**Evidence:** Running `series_pages()` against the 535-match database produced a 5–3 head-to-head record for `ns-week-22-na-challenger`. The actual prior record was 1–1. Six later meetings from weeks 24–32 were included. Its recent form also includes week 40. The completed week 46 qualifier has the same defect.

**Smallest fix:** Reserve unrestricted history for genuinely upcoming series. For completed series without timestamps, use a conservative event-start boundary or mark historical statistics unavailable. Add regression tests for both cases.

### P2 — Earlier series can expose games after the cutoff

**`src/dlns/export/head_to_head.py:165–175,195–196`**

The exporter selects earlier series by their first game, then uses their complete scores, results and game strips.

**Evidence:** In an in-memory reproduction using the toy database, setting a rematch cutoff to M2's start produced a prior game record of 0–1 but recent form of 0–2 and a counted series loss. M2 was excluded from the game record but included in the series result.

**Smallest fix:** Build cutoff-filtered series records before calculating historical scores, results and summaries. Test a cutoff between games of an earlier series.

### P2 — Leaderboard low-sample flags ignore missing observations

**`src/dlns/export/leaderboards.py:93,119`**  
**`site/src/components/leaderboards-model.ts:138,171`**

Both implementations derive the warning from total games despite exporting the actual metric sample separately.

**Evidence:** With ten player rows and damage recorded in only one, both average and total damage entries returned `games: 10, n: 1, low_sample: false`. The leaderboard explicitly promises warnings for samples under ten games.

**Smallest fix:** Calculate `low_sample` from the entry's `n` in both implementations. Keep the configured player eligibility threshold separate. Add parity tests covering missing values and abandons.

### P2 — Hero scoreboard links have no visible keyboard focus

**`site/src/components/EntityChip.svelte:39,96–101`**

The new portrait links inherit side-specific `box-shadow` rules that override the global focus ring.

**Evidence:** The compiled `.portrait.amber.svelte-b16qhj` selector sets only the inset side stripe. It outranks `:focus-visible` in `site/src/styles/base.css:153–156`, whose remaining outline is transparent. Both sides are affected. J6 clicks the link with a pointer and misses this WCAG 2.4.7 failure.

**Smallest fix:** Add an explicit `a.portrait:focus-visible` rule using `--focus-ring`, preserving the side stripe if desired. Add a keyboard-focus assertion to J6.

### P2 — Valid player handles can be impossible to search

**`site/src/components/search-index.ts:50–64`**  
**`site/e2e/j5-search.spec.ts:10–12`**

MiniSearch's default tokenizer discards punctuation-only handles and aliases. J5 also permits an account ID fallback, leaving the required player-alias journey untested.

**Evidence:** Executing `buildSearch` with individual valid player names `???`, `...` and `-_-` returned zero results for each exact query. The registry accepts these handles. This violates §20's requirement to find any player handle.

**Smallest fix:** Preserve exact normalized name and alias matches independently of tokenization, merging them before applying the result limit. Require a genuine player alias in J5 and add punctuation-only search tests.

### P2 — Hero trend tables omit pick-rate denominators

**`site/src/lib/hero-tables.ts:126–142`**

The patch and event tables show picks, percentage and interval, but omit the number of matches behind each pick rate. The denominator changes between rows.

**Evidence:** Pocket's week 1 payload contains two picks in six matches. The table displays two picks and 33.3% without displaying six matches. `rateCell()` supplies only the percentage and interval. This misses §11's sample-size requirement.

**Smallest fix:** Include `row.pick_rate.denominator` in the pick-rate cell or a matches column. Test rows with different denominators.

### P2 — Resetting filters cannot recover from a failed facts request

**`site/src/components/HeroesExplorer.svelte:58–75`**  
**`site/src/components/LeaderboardsExplorer.svelte:183–200`**

Both explorers return early for the default scope without clearing the loading or error state.

**Evidence:** Block the facts request, select an event, then click Reset. The URL returns to its default scope, but `status` remains `error`, hiding the already available default payload. A pending request can likewise overwrite a reset with a later failure.

**Smallest fix:** Restore `ready` immediately when returning to the default scope and ignore obsolete request completions. Add an intercepted-request regression test for each explorer.

### P2 — Leaderboard threshold and missing-data disclosures are hidden

**`site/src/components/LeaderboardsExplorer.svelte:229–230,243–244`**

Both tables pass `hideCaption` alongside their explanatory notes. `DataTable.svelte:134–138` renders notes only when the caption is visible.

**Evidence:** The default Games board displays a minimum-games control set to 10 while ranking every player regardless of threshold. The explanation that totals ignore the threshold is suppressed, along with unranked-player and missing-record counts.

**Smallest fix:** Render `rankNote` and `recordNote` outside the hidden captions, or allow `DataTable` to display notes independently. Assert that the threshold exemption and missing-data counts are visible.