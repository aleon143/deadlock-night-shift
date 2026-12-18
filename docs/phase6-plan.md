# Phase 6 plan: production readiness

Branch `phase6-production`, stacked on `phase5-advanced`. Spec:
[implementation-plan.md](implementation-plan.md) §16 phase 6, §17 (tests, statistical
cross-check), the performance line ("Lighthouse CI budget on three templates (home, match,
player): JS ≤ 100 KB gzipped per page, LCP ≤ 2.5 s on mobile emulation"), §20 phase 6 row:
Lighthouse budgets met; every glossary metric has a test; README, operations doc and
model/metric docs done; final Codex review clean; live link submitted. No demo video (owner,
2026-12-18): the submission is https://aleon143.github.io/deadlock-night-shift/.

This is the last phase. **Its PR is merged by the owner, by hand** (CLAUDE.md step 7): do not
mark it for auto-merge.

Three agents run in parallel, each owning a slice. Review is by Codex (high effort) at the end.

## Global constraints

- Everything in [phase5-plan.md](phase5-plan.md) "Global constraints" still applies.
- Playwright ports: Task 1: 4371, Task 2: 4372, Task 3: 4373 (temporary edit, reverted).
- No new features. Fix only what a check, budget or doc audit shows is wrong, each with a test.
- Credit dlns-stats wherever its data is used (CLAUDE.md rules); never show personal data.

---

## Task 1: Performance budgets (Lighthouse CI)

- Add Lighthouse CI (`@lhci/cli`, a dev dependency in `site/`) with a config that builds the
  site from the fixture (`DLNS_DATA_DIR=tests/fixtures/data`) and audits three templates: home,
  a match page and a player page, with mobile emulation. Assertions: total JS transferred
  ≤ 100 KB gzipped per page, LCP ≤ 2,500 ms, and the accessibility category ≥ 0.95.
- Add an `npm run lhci` script and a `lighthouse` job in `.github/workflows/ci.yml`. It runs on
  pull requests and is **not** added to the required checks (the owner changes branch
  protection, not us).
- Also measure the **full-data** build locally (`DLNS_DATA_DIR` = a full export in the
  scratchpad) for the same three templates plus the heaviest pages (players list, matches list,
  leaderboards, compare) and record the numbers in `docs/performance.md`.
- Fix any template that misses a budget (e.g. lazy islands, smaller payloads), with a test
  where possible. If a fix would need a product decision, stop and report it instead.

## Task 2: Glossary coverage and statistics audit

- A test (Python, in `tests/`) that reads `src/dlns/export/glossary.json` and asserts every
  metric id is covered by at least one named unit test: maintain the mapping in a small
  table in the test file (metric id → test node id), and fail on any glossary metric without
  one or any mapped test that does not exist. Add the missing tests, hand-computed.
- Rerun the statistical cross-check: `tools/cross_check.py` on the full database (network: run
  it by hand) and confirm `docs/research/cross-check-full.md` still holds for the current
  registry (548+ matches). Update the doc's numbers; any new disagreement goes in the report.
- `docs/metrics.md`: one page explaining every metric the site shows (definition, sample,
  thresholds, intervals, Elo and percentile methods, patch attribution, eligibility), linking
  the glossary ids and `metrics.ts`/`dlns.export.metrics`. Written for a judge or a caster,
  not a developer.

## Task 3: README, operations doc and final QA

- `README.md`: what the site is, the live link, screenshots (from the gallery or the live
  site), feature list, how the data flows (registry → archive → DuckDB → JSON → Astro), how to
  run it locally (from CLAUDE.md's "New machine" and checks), credits (dlns-stats, deadlock-api,
  the organizers), licence notes, and how the weekly update works.
- `docs/operations.md`: the weekly sync (workflow, cron, what the bot PR contains and how to
  review it), restoring the archive, adding a match by hand, fixing sides/teams (with the
  roster check), refreshing Steam names, rotating anything, and what to do when the deploy or
  the sync fails.
- Final QA pass (the `qa` agent's role): run every journey J1–J8 with axe on the fixture and
  on a full-data build at 375, 768 and 1280 px; check the 404 page, keyboard-only navigation
  of every template, and that no page shows personal data. Report problems; fix only test code
  or trivial markup, and list anything else in the report for the lead.
