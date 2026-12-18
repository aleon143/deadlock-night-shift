# Review log

Independent reviews by Codex (read-only, `codex exec -s read-only`), threshold: medium (P2) or higher. Raw reviews are in [reviews/](reviews/).

| ID | Phase | Sev | Finding | Decision | Change | Codex verified |
|---|---|---|---|---|---|---|
| PLAN-1 | Plan r1 | P0 | AI-rule fallback still let AI write markup if organizers count markup as UI | Fixed | §13 eligibility gate with outcomes A/B/C; frontend agent only under A; Dec 18 fallback to B | r2: resolved |
| PLAN-2 | Plan r1 | P1 | "≥450 matches" target conflated API availability with usable tournament metadata (Open 1 has no sides; 50 flat records lack teams) | Fixed (claim re-verified: 407 weekly games with teams+sides+API; 0 of 65 Open 1 with sides) | Baseline 407; `eligible_no_sides` status; both feed shapes parsed; acceptance ≥400 | r2: partial (Open count off by one) → fixed in r2 edits: 63 Open + 1 pending; acceptance after enrichment | 
| PLAN-3 | Plan r1 | P1 | Series winner inferred from "more game wins" mis-awards partial and forfeited series | Fixed | Series status + `awarded_winner`; inference only on completed series meeting the format's win condition | r2: resolved |
| PLAN-4 | Plan r1 | P1 | Objective damage attributed to players from an objective-level field with no player id | Fixed | Objective damage team-level only; `boss_damage` withheld until validated | r2: resolved |
| PLAN-5 | Plan r1 | P1 | Arbitrary filters had no aggregation model; formulas would be implemented twice | Fixed | Finite scopes; additive facts from SQL; one `metrics.ts` used at build and in browser; SQL-vs-TS differential tests | r2: resolved |
| PLAN-6 | Plan r1 | P1 | Pre-merge API validation conflicts with pending recovery and placeholder ids | Fixed | `games` keyed by `game_key` with nullable match_id; structural vs enrichment validation; status lifecycle | r2: resolved |
| PLAN-7 | Plan r1 | P2 | Numeric objective ids and lane numbering not mapped | Fixed (re-verified ids 0–15 in raw payload) | `objective_kinds` enum, raw 0 time → NULL, first-guardian fixture (Team0, 442 s) | r2: partial (no lane translation) → fixed: canonical left/center/right table, player mapping derived from paths + map geometry in phase 1, lane stats disabled until verified |
| PLAN-8 | Plan r1 | P2 | Discovery skipped late additions to existing weeks; pin refresh undefined | Fixed | Rolling 4-week reconcile + unresolved events; pin advanced via reviewed PR | r2: resolved |
| PLAN-9 | Plan r1 | P2 | Patch attribution used dates/news pub_date | Fixed | `effective_utc` from build history, provenance, gameplay flag, unknown patch, boundary tests | r2: resolved |
| PLAN-10 | Plan r2 | P1 | "No gaps in game numbers" rejects a real Open 1 series that only has Game 3 (85835174) | Fixed (re-checked in the source feed) | Gaps allowed with source numbering, duplicates rejected, coverage diagnostics, regression fixture | r3: see below |
| PLAN-11 | Plan r2 | P2 | Phase 3 acceptance needed journeys from phases 4–5 and from features cut under outcome B | Fixed | Journey matrix J1–J8 by phase and gate outcome; cumulative suite | r3: see below |
| PLAN-12 | Plan r2 | P2 | "Four weekly retries" had no persisted state and clashed with "rerun makes zero calls" | Fixed | `build` (offline) vs `sync` modes; `fetch_state.csv`; once-per-ISO-week attempts; tests | r3: see below |
| PLAN-11b | Plan r3 | P2 | Fallback B/C still required F13 exports that §13 had made stretch | Fixed | F12 and F13 explicitly in B scope (exports are pipeline output) | r4: resolved |
| PLAN-12b | Plan r3 | P2 | Diagram fetched on every merge, contradicting offline `build` | Fixed | One authoritative trigger table: only merges changing `data/nightshift/` run `sync --new-only` | r4: resolved |
| PLAN-13 | Plan r3 | P2 | Hero pick rate counted either side under a side filter | Fixed | Side-specific numerator; `eligible_no_sides` excluded under side filter; fixture heroes 25/67 | r4: resolved |
| PLAN-14 | Plan r3 | P2 | Flat Open records had no registry form (no series, no teams) | Fixed | Ungrouped games: nullable series_id, `<event_id>-m<match_id>` key, attach-later rule, fixture 85619599 | r4: partial (ER diagram still required a series) → fixed: series membership optional, every game belongs to an event; one-line diagram edit, checked by Claude, not re-reviewed |
| P1-1 | Phase 1 r1 | P1 | API package has no HTTP client, rate limiting or retries | Deferred to phase 2 (plan §16 puts ingest there; phase 1 delivers models and parsing) | Phase 2 ingest agent owns it; test with mocked HTTP and a fake clock | r2: deferral accepted |
| P1-2 | Phase 1 r1 | P1 | Series result inferred despite gaps in game numbering (plan §10 says unresolved) | Fixed (reproduced) | `missing_game_numbers` passed into `series_result`; regression test | r2: resolved |
| P1-3 | Phase 1 r1 | P1 | Wins with missing snapshots counted as non-comebacks | Fixed (reproduced) | `comeback_decided_wins` denominator in SQL, contract, glossary, docs; tests | r2: partial (a wholly missing timestamp went unseen) → fixed: `v_expected_snapshot` from the real cadence; regression test; r3: resolved |
| P1-4 | Phase 1 r1 | P2 | Contracts required a region the registry may leave blank | Fixed | `series_summary.region` and `standings_group.region` nullable | r2: resolved |
| P1-5 | Phase 1 r1 | P2 | First-guardian tie rule differed between Python and SQL | Fixed | Same rule both sides: undecided when both sides take one in the same second; tests both layers | r2: resolved |
| P1-6 | Phase 1 r1 | P2 | Objective lane CHECK let one NULL through | Fixed (reproduced) | `IS NOT DISTINCT FROM` check; two negative tests | r2: resolved |
| P1-7 | Phase 1 r1 | P2 | Unbounded game numbers (memory, SMALLINT overflow) | Fixed | Game numbers 1–99 in model and SQL; shared gap helper; test | r2: resolved |
| P1-8 | Phase 1 r1 | P2 | `is_due` ignored `next_retry_utc` | Fixed | Retry time honoured; test | r2: resolved |
| P1-9 | Phase 1 r1 | P2 | `--border-strong` 2.78:1 on `--surface-3` | Fixed (recomputed) | Token `#628097` (≥ 3.2:1 on all surfaces); site contrast test now covers surface-3 | r2: resolved |
| P1-10 | Phase 1 r2 | P2 | Chart left blank after "Show as table" then "Show as chart" | Fixed | Chart host stays mounted (hidden) and redraws on resize; Playwright test both ways | r3: resolved |
| P1-11 | Phase 1 r2 | P2 | Tooltip closed when the pointer moved onto it (WCAG 1.4.13) | Fixed | Hover bridge, bubble takes pointer events, Escape from anywhere; Playwright test | r3: resolved |
| P2-1 | Phase 2 r1 | P1 | Reversed sides in week 4 EU finals g2 and week 8 NA finals g1 flip series results | Fix (verified by Codex on rosters; owner decision: fix clear-cut swaps) | Roster rule in `dlns.ingest.sides`; 5 clear-cut swaps (incl. both finals) with evidence notes; week 14 and 25 opponents corrected; cross-check agrees | r2: resolved |
| P2-2 | Phase 2 r1 | P1 | Games whose sides become known later are never promoted from `eligible_no_sides` | Fix | `dlns ingest reenrich` (offline, idempotent); 77 grouped games got sides | r2: resolved |
| P2-3 | Phase 2 r1 | P1 | Enrichment accepts matches the build refuses (side counts, duplicate hero/account), so one bad match blocks every build | Fix (reproduced) | `dlns.domain.match_shape` used by enrichment (reject) and build (defensive) | r2: resolved |
| P2-4 | Phase 2 r1 | P2 | Long `Retry-After` not carried to later requests | Fix (reproduced) | Client-level cooldown, run wait budget, deferred games keep fetch state | r2: resolved |
| P2-5 | Phase 2 r1 | P2 | Matches payload has scores in team_a/team_b order but no team ids for that order | Fix | `page-matches` rows name `team_a`/`team_b` next to the score | r2: resolved |
| P2-6 | Phase 2 r1 | P2 | Ten-match statistical cross-check (plan §11, §17, §20) missing | Fix | 10 matches, ~2,400 values agree with dlns-stats and API analytics; only side attribution differed (fixed under P2-1) | r2: resolved |
| P3-1 | Phase 3 r1 | P1 | Matches table showed series scores in registry A/B order under Amber/Sapphire columns (171 matches reversed, e.g. 143765824) | Fix (reproduced) | `seriesScoreText`: Amber–Sapphire order, team-labelled when sides are unknown; unit tests | |
| P3-2 | Phase 3 r1 | P1 | Deploy workflow compared only `HEAD~1..HEAD`, so a multi-commit push could skip the registry sync | Fix | Diff `github.event.before..sha` with full history; zero or unknown "before" syncs; tested on a scratch repo (4 cases) | |
| P3-3 | Phase 3 r1 | P1 | A failing sync or reenrich discarded newly fetched payloads (archive push came after them in one step) | Fix | Separate archive-push step with `always()` after a successful pull; the failure still blocks deploy | |
| P3-4 | Phase 3 r1 | P2 | Players explorer stuck in the error state after resetting to the default scope | Fix (reproduced in Playwright) | Displayed state derives from the scope; no duplicate fetches; Playwright regression | |
| P3-5 | Phase 3 r1 | P2 | Fixture builds kept production-only JSON from `public/data` | Fix | `dist/data` replaced, not overlaid; Playwright test that a production-only match is 404 | |
| P3-6 | Phase 3 r2 | P2 | Deploy fixes P3-2/P3-3 had no committed regression tests | Fix | `tools/sync_mode.sh` (workflow calls it) + `tests/test_workflow.py`: multi-commit push, unknown before-SHA, scheduled runs, upload-on-failure and deploy-blocking step conditions | |
| P3-7 | Phase 3 r3 | P2 | `git diff \| grep -q` under pipefail can SIGPIPE on a large push and skip the sync | Fix | `git diff --quiet -- data/nightshift/`; regression test with a 20,000-file registry diff (fails before, passes after) | |
| P4-1 | Phase 4 r1 | P1 | Completed series without timestamps got an unrestricted cutoff: previews leaked later meetings (ns-week-22-na-challenger 5–3 instead of 1–1) | Fix | Null cutoff only for unplayed series of the newest event; others use the event start. Regression tests; full data now 1–1 | |
| P4-2 | Phase 4 r1 | P2 | Earlier series contributed games after the cutoff to scores, results and form | Fix | `SeriesRecord.as_of()` filters games before computing; test with a cutoff between games | |
| P4-3 | Phase 4 r1 | P2 | Leaderboard `low_sample` used total games, not the entry's `n` | Fix | `n < 10` in `leaderboards.py` and `leaderboards-model.ts`; tests with missing values | |
| P4-4 | Phase 4 r1 | P2 | Hero portrait links had no visible focus ring | Fix | `a.portrait:focus-visible` rule; J6 keyboard-focus assertion | |
| P4-5 | Phase 4 r1 | P2 | Punctuation-only handles were unsearchable; J5 used the account-id fallback | Fix | Exact normalized name/alias match merged before the limit; unit tests; J5 checks a real alias | |
| P4-6 | Phase 4 r1 | P2 | Hero trend tables omitted the pick-rate denominator | Fix | Matches shown per row; tests with differing denominators | |
| P4-7 | Phase 4 r1 | P2 | Heroes/leaderboards explorers stuck in error after Reset | Fix | Default scope shows the payload; stale responses ignored; `e2e/explorer-recovery.spec.ts` | |
| P4-8 | Phase 4 r1 | P2 | Leaderboard threshold and missing-data notes hidden with the caption | Fix | `DataTable` renders notes under hidden captions; assertions added | |
| P4-9 | Phase 4 r2 | P2 | Weeks 67–68 (added on main) kept "Night Shift Week N" after the rename | Fix | Merged main, renamed both; test checks every registered week name against `week_event()` | |
| P4-10 | Phase 4 r2 | P2 | Record note called missing player performances "games" | Fix | `unrecordedNote`: player performances, or matches for duration; unit test, J-spec text updated | |
| P4-11 | Phase 4 r2 | P2 | Unplayed series of an old event labelled "Series result" (cutoff taken as proof of play) | Fix | `seriesFraming` uses registered games; unit test | |
| P4-12 | Phase 4 r3 | P2 | An awarded series without games would read "Series preview" (P4-11 fix required games) | Fix | `seriesFraming` takes `result_source`: award or games make it a result; own empty-games text; unit test | |
| P5-1 | Phase 5 r1 | P2 | Percentile text counted everyone in scope as the pool and promised 100 for the best value | Fix | Eligibility described separately; only an untied maximum scores 100 (Compare, glossary, docstrings); mixed-threshold and tied-maximum tests | |
| P5-2 | Phase 5 r1 | P2 | Compare showed no low-sample warnings | Fix | Per-player warning from each metric's denominator/`n` (< 10), in text; tests on both sides of the threshold | |
| P5-3 | Phase 5 r1 | P2 | Patch trends hid the souls/min sample (abandons leave per-minute stats) | Fix | Souls/min cell shows its own n, flagged low sample when it differs from games and is under 10; Vitest abandonment case | |
| P5-4 | Phase 5 r1 | P2 | Series intro claimed a pre-series cutoff for fallback rosters | Fix | `seriesScopeText`: cutoff covers head-to-head and form; names fallback teams and points to roster captions; unit test, fallback journey checks both agree | |
| P5-5 | Phase 5 r1 | P2 | Two players with the same name were indistinguishable in Compare | Fix | Colliding names get the account id in every label and the picker; unit test and mocked-index journey | |
| P5-6 | Phase 5 r1 | P2 | Coverage's sticky match column could cover the source notes on mobile | Fix | Sticky column is the match id only; matchup in its own column; 375 px journey | |
| P5-7 | Phase 5 r1 | P2 | Ratings and Compare made the header overflow between 880 and ~1,480 px | Fix | Two-row header at every width (search and logo on top, nav below); journey at 1024 and 1280 px | |
| P5-8 | Phase 5 r1 | P2 | New contracts shipped without the minor version bump | Fix | Contract set 1.1.0 (`SCHEMA_VERSION`, examples, tests, differential fixture, docs/schema.md); test pins examples to `SCHEMA_VERSION` | |
| P5-9 | Phase 5 r1 | P2 | Ratings journey matched the toggle icon, not the chart | Fix | Asserts `.plot svg` with one dot per history step | |
| P5-1b | Phase 5 r2 | P2 | Rounded percentiles still showed tied leaders and runners-up as "100th" | Fix | `percentileOrdinal`: 100th only for an exact 100, one decimal near it; 200-player tests | |
| P5-2b | Phase 5 r2 | P2 | Hero-pool souls/min had no low-sample warning when abandons cut its sample | Fix | Threshold passed to the hero-pool cell; abandonment test | |
| P5-10 | Phase 5 r2 | P2 | Header clearance applied twice on anchor links (root padding + target margins), and kept when the header is static on phones | Fix | One root `scroll-padding-top`, reset on phones; short-viewport fragment journeys | |
Round 3 also marked PLAN-2, PLAN-7 and PLAN-10 resolved; PLAN-11 and PLAN-12 partial (tracked as 11b, 12b).

## Decisions by the project owner

| Date | Decision | Plan sections changed | Codex re-review |
|---|---|---|---|
| 2026-12-16 | AI is used for UI as well as code (owner keeps the organizers' permission on record) | §6, §13 rewritten (visual system), §14, §16, §17, §18, §20, open questions | Phase 1 r1: §13 reviewed, one finding (P1-9, fixed) |
| 2026-12-16 | Using dlns-stats data (and its week pages) is cleared | §10, §18, open questions | Not needed (no technical change) |
| 2026-12-16 | Visual design inspired by the Archmother hall reference image (mood only; image not used) | §13 visual system: tokens, signature details, typography | Phase 1 r1: §13 reviewed, one finding (P1-9, fixed) |
| 2026-12-16 | Shift #06 APAC final was a best of 3 (from the broadcast) | data/nightshift/series.csv | Not needed (data) |
| 2026-12-16 | Grouped games without sides get sides by roster majority (≥ 3 supporting players and ≥ 2× the opposing count), recorded as inferred in the game note | §9, §10 enrichment | Phase 2 r2: implemented as decided, leak-free |
| 2026-12-16 | Clear-cut side swaps in the source (e.g. 6 vs 0 known players) are corrected with the evidence in the note; weak flags stay as recorded and are listed | §10 enrichment ("flagged, not auto-fixed" relaxed for clear-cut cases) | Phase 2 r2: implemented as decided |
| 2026-12-16 | Main session on Opus 5.5; phase 2 statistics-heavy agents on Fable, mechanical ones on Opus 5.5 | §14 | Not needed |
| 2026-12-17 | Series with an `unknown` format: inferred from eligible games (2 wins in ≤ 3 games → bo3, one game → bo1, stated in the result's reason); 40 of 42 such series now resolve | `docs/registry.md` series result rule (§11 rule extended) | Phase 3 r3 |
| 2026-12-17 | Phase PRs merge by GitHub auto-merge once Codex is clean and the required CI passes on protected `main`; the owner merges the final phase 6 PR and anything with an open question (PR #8 and #9 auto-merged at the owner's request) | CLAUDE.md step 7, AGENTS.md (PR #9) | Not needed (process) |
| 2026-12-18 | Player names: publish every pinned Steam display name as-is (offensive ones included); curated `players.csv` handles still win. Only the display name is stored | `data/assets/steam_names.json` (`tools/refresh_assets.py steam-names`) | Not needed (data) |
| 2026-12-18 | No demo video: the submission is the live link (https://aleon143.github.io/deadlock-night-shift/) | §16 phase 6, §20, open questions | Not needed (scope) |
| 2026-12-18 | Each week is one Night Shift: weekly events are named "Night Shift #NN" (ids `ns-week-NN` and URLs unchanged); APAC shifts keep their own numbering | `events.csv` names, `dlns.discover.candidate.week_event`, open question 6 | Not needed (naming) |
| 2026-12-18 | 17 matches where dlns-stats' sides/teams differ from ours (rosters confirm ours, see `docs/research/cross-check-full.md`): keep ours, add a note on each match page and list them on the coverage page (phase 5: `source_notes.csv` → `pages/source_notes.json`) | match page, coverage page | Pending |
| 2026-12-18 | Two-row header at every width (logo and search, nav below), 85 px | AppShell, §13 | Phase 5 r2: layout accepted, offsets fixed (P5-10) |
| 2026-12-18 | README has a detailed "How it was built" section: AI agents (Claude Code lead and implementers, Codex reviewer), the review loop, what stays human | README.md | Not needed (docs) |
