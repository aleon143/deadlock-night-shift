# Phase 5 plan: advanced analytics

Branch `phase5-advanced`, stacked on `phase4-analytics`. Spec:
[implementation-plan.md](implementation-plan.md) §5 (F15, F16; F18 stretch), §11 (percentile,
Elo, patch of a match), §12 (Compare wireframe), §17 (J8), §20 phase 5 row: comparison works for
any two players with shareable URLs; J1–J8 pass; trends render per patch; Elo documented; Codex
review clean.

Three agents run in parallel, each owning a **vertical slice**. Review is by Codex (high effort)
at the end.

## Global constraints

- Everything in [phase4-plan.md](phase4-plan.md) "Global constraints" still applies (contracts
  first inside your slice, never change an existing contract except where a task says so,
  exporters in `src/dlns/export/` mirrored by `dlns.export.metrics`, shared files with small
  additive edits only, fixture regeneration via the archive symlink, which must be deleted
  afterwards because it is not git-ignored, axe in every journey).
- Weekly events are named "Night Shift #NN" (owner 2026-12-18); never hard-code "Week N" text.
- Playwright: `playwright.config.ts` hard-codes port 4329. Temporarily set your slice's port
  (Task 1: 4351, Task 2: 4352, Task 3: 4353), run `CI=1 npm run test:e2e`, revert before
  committing, stop any preview server you started. Revert `site/docs/gallery.png` if the
  screenshot test rewrites it.
- Every fixed or new behaviour has a test; every new formula has a parity test (Python payload
  vs `metrics.ts`) in `site/tests/payload-parity.test.ts`.

---

## Task 1: Player comparison and percentiles (F15, J8)

- `metrics.ts`: `percentile(value, population)` per §11: rank among players with ≥ 10 games in
  scope (threshold an argument), ties share the lower rank, `null` (unavailable) when the player
  is below the threshold or the value is missing. Python mirror in `dlns.export.metrics`; unit
  tests for ties, thresholds and missing values in both.
- Page `/compare/?a=<account_id>&b=<account_id>` (static page, Svelte island): two players side
  by side over a shared scope (event, patch, side filters persisted in the URL, same filter model
  as the players explorer), using the existing facts files; record, KDA, per-minute rates with
  sample sizes and Wilson intervals, hero pools, and percentile bars (§13 tokens; text carries
  the number, colour never alone). A player picker uses the search index. Missing or unknown ids
  show a clear empty state, not an error.
- Entry points: a "Compare" link on each player page (pre-fills `a`) and in the nav.
- Journey **J8**: open a player, compare with a second player, change the scope, copy the URL,
  reload it in a new page: same players, scope and numbers. Plus the axe check.

## Task 2: Team Elo ratings (F16)

- Exporter `src/dlns/export/elo.py`: team rating per §11: start 1500, K = 32 per `eligible`
  game, no margin of victory, games processed in `start_time` order (ties by match id); teams
  enter at 1500 on their first game. Contract `page-ratings` (`pages/ratings.json`): current
  rating, games, peak, last change, and the full history per team (game, date, opponent, before,
  after). Documented in `docs/export.md` and the glossary ("illustrative, not predictive").
- Hand-checked tests: a three-game toy history with exact expected ratings; ordering; teams
  with one game.
- Pages: `/ratings/` table (rank, team, rating, games, peak, trend) and a rating-history chart
  on each team page (reuse the existing chart component style; accessible table fallback).
  Team pages may read `pages/ratings.json` at build time; do not change `page-team`.
- Journey: teams → ratings → a team's history, with the axe check (add it to an existing
  spec or a new `e2e/ratings.spec.ts`).

## Task 3: Per-patch trends and data notes

- Per-patch trends: player and team pages gain a "By patch" table (games, win rate with
  interval, KDA, souls/min; low-sample flags), computed in the island or at build time from the
  facts files with `metrics.ts` (no new exporter needed if the facts carry `patch_id`; if they
  do not, add it to the facts contract additively and say so in your report). Unknown patch is
  its own row, last.
- Source disagreements (owner 2026-12-18, `docs/research/cross-check-full.md`): new registry file
  `data/nightshift/source_notes.csv` (`match_id,source,note`) with the 17 matches whose
  sides or teams differ on dlns-stats (note: "dlns-stats shows these sides reversed; the six
  accounts on each side play for the teams shown here" or "dlns-stats names <team>; …"). Load
  and validate it in `dlns.registry`; export it additively (new contract `source-notes`,
  `pages/source_notes.json`); the match page shows the note under the header; the coverage page
  lists all of them with links. Tests for loading, export and the two pages.
- Follow-ups from phase 4: (a) a team page roster shows "no games" before the team's first
  series: show the roster stats over all counted games instead and say so in the caption; (b)
  move `site/src/components/leaderboards-model.ts` and `search-index.ts` to `site/src/lib/`
  (update imports and tests).
- Journey: a disputed match shows its note; coverage lists it; a player's "By patch" table
  renders. Axe check.

## Stretch (only if all three tasks are merged and clean)

- F18 win-probability chart on match pages (design.md phase 2). Not started without the lead.
