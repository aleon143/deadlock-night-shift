# Phase 4 plan: entity analytics

Branch `phase4-analytics`, stacked on `phase3-dashboard`. Spec:
[implementation-plan.md](implementation-plan.md) §5 (F9–F13), §11 (metrics), §12 (wireframes),
§17 (journeys J5–J7), §20 phase 4 row: heroes, leaderboards, search, head-to-head, series preview
and JSON exports live; J1–J7 pass; search finds any player handle, team name or alias, hero, or
match id; Codex review clean.

Three agents run in parallel, each owning a **vertical slice**: its contracts, exporter, pages
and journey. Review is by Codex at the end.

## Global constraints

- Everything in [phase3-plan.md](phase3-plan.md) "Global constraints" still applies (data loader,
  fixture, metrics in `metrics.ts` or payloads, §13 tokens and gallery components, unavailable is
  not zero, low-sample badges and Wilson intervals, the check commands, commit and report rules).
- **Contracts first, inside your slice:** write your new `contracts/<name>.schema.json` (with
  `x-export-path`, following `defs.schema.json` and the existing page contracts), add a valid
  `contracts/examples/<name>.json`, document it in `docs/schema.md` ("Files") and run
  `npm run gen:types` in `site/` before writing the exporter or the page. Never change an
  existing contract.
- Exporters: new module in `src/dlns/export/`, registered in `pipeline.py`, validated against
  the contract, with hand-checked fixture tests in `tests/export/`; rates via
  `dlns.export.metrics` (the Python mirror of `metrics.ts`); add any new rate to
  `site/tests/payload-parity.test.ts`. Document in `docs/export.md`.
- Shared files you may touch with small, additive edits only: `src/dlns/export/pipeline.py`
  (registration), `site/src/lib/nav.ts` (one nav entry), `docs/schema.md`, `docs/export.md`,
  `site/src/lib/contracts.gen.ts` (regenerated, never hand-edited). The lead resolves conflicts
  in these at merge.
- To test pages on real fixture data, regenerate the fixture in your worktree with
  `uv run python tools/make_site_fixture.py`. It reads `data/archive/`, which is git-ignored:
  first run `ln -s /Users/alejandroleon/code/deadlock-night-shift/data/archive data/archive`
  in your worktree (never copy the archive into git). Commit the
  regenerated fixture files your slice adds; the lead regenerates the whole fixture after merge.
- Playwright: run `CI=1 npm run test:e2e` with `PORT` in `playwright.config.ts` temporarily set
  to your slice's port (Task 1: 4341, Task 2: 4342, Task 3: 4343); revert before committing. Stop
  any preview server you start before you finish.
- Journeys include an axe check with no serious or critical violations.

---

### Task 1: Heroes (F9)

- Contracts `page-heroes` (`pages/heroes.json`) and `page-hero` (`pages/hero/{hero_id}.json`).
- Heroes list: per hero, picks, pick rate (side-specific numerator under a side filter, plan
  §11 and PLAN-13), win rate with interval, low-sample flag; island recomputes other scopes from
  `facts/hero_match.json` with `summarizeHeroes`.
- Hero page (§12): pick rate, win rate ± interval, trend by patch and by event (Observable Plot
  via existing chart components, with a table alternative), top players (threshold), recent
  matches linking to match pages.
- Link hero names everywhere they already appear (match scoreboard, player hero pool, team hero
  pool) to the hero page.
- Journey J6: match → hero page → top player.

### Task 2: Head-to-head and series preview (F10)

- Contracts `page-head-to-head` (`pages/h2h/{team_a}--{team_b}.json`, team ids in sorted order,
  only for pairs that met in a counted game) and `page-series` (`pages/series/{series_id}.json`
  for every registered series).
- Head-to-head (§12): series history, game record (eligible games only), stat comparison table.
  Link from the team page's head-to-head rows.
- Series preview / result (§12, the "broadcast kit"): teams header, head-to-head history, recent
  form (last 5 series of each team **before** this series' first game, so a finished series
  shows the form going in), rosters with each player's hero pool and per-minute stats over the
  same window, games if played. Link from event pages' series lists and the match page series
  strip.
- Journey J7: event page → series preview → a game.

### Task 3: Leaderboards and records (F11), search (F12), public exports (F13)

- Contract `page-leaderboards` (`pages/leaderboards.json`): per glossary metric, top players by
  average (with a minimum-games threshold) and by total; records: top single-game values
  (kills, souls, damage, healing, last hits, duration, …) each linking to its match. Island: metric
  picker, average vs total, threshold, finite scope filters recomputed from facts.
- Contract `search-index` (`search/index.json`): players (curated handle, Steam fallback, every
  alias), teams (name and every alias from `team_aliases.csv`), heroes, events, match ids.
  Global search box in the shell (MiniSearch, already planned in §7; add it as a dependency),
  keyboard-accessible, results link to entity pages.
- Public exports (F13): `data/index.json` contract `exports-index` listing every exported file
  with its contract name, `schema_version` and URL; a "Data" page documenting the files, their
  contracts (link the schema JSON, copied into the build under `/contracts/`) and the licence
  and credits (deadlock-api, dlns-stats data). Version the contracts: bump nothing, but document
  how `schema_version` changes.
- Journey J5: search finds a player alias, a team alias and a match id (ids read from the
  fixture).
