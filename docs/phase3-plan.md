# Phase 3 plan: core dashboard

Branch `phase3-dashboard`. Spec: [implementation-plan.md](implementation-plan.md) §12 (pages),
§13 (visual system), §17 (journeys J1–J4), §20 (phase 3 done-when). Contracts:
`contracts/*.schema.json` and `docs/schema.md` are frozen; do not change them.

Three agents run in parallel, each in its own worktree. Review is by Codex at the end, not per
task, so each agent must leave its work tested and passing.

## Global constraints

- Groundwork already on the branch (commit `da15d3c`): `site/src/lib/data.ts` (build-time
  loaders: `loadMatches()`, `loadMatch(id)`, `matchIds()`, `loadPlayer(id)`, `playerIds()`, …,
  `hasData(path)`), `dataUrl(path)` in `site/src/lib/nav.ts` for runtime fetches from islands,
  and `site/tests/fixtures/data/`: three real events (ns-week-03, ns-week-04, shift06-apac;
  15 matches) exported by `tools/make_site_fixture.py`. Playwright always builds with
  `DLNS_DATA_DIR=tests/fixtures/data`.
- Displayed numbers come from `site/src/lib/metrics.ts` or from page payloads; never compute a
  formula in markup. Scope filtering uses `site/src/lib/scope.ts` and `url-state.ts`.
- UI uses only §13 tokens (`site/src/styles/tokens.css`) and gallery components
  (`site/src/components/`); a new component goes into `site/src/pages/dev/components.astro`
  with its states.
- Unavailable is not zero: show the contract's reason (e.g. `no_snapshot`), never 0 or blank.
- Low samples carry `LowSampleBadge`; rates show their Wilson interval.
- Do not regenerate or commit `site/tests/fixtures/data/` (the lead does it after merging the
  exporters). Do not edit files another task owns.
- Checks before you finish, all passing: Python `uv run ruff check && uv run ruff format --check
  && uv run mypy && uv run pytest -m "not network"`; site `npm run check && npm run lint &&
  npm test && npm run test:e2e` (in `site/`).
- Commit on your worktree branch with clear messages ending in
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never push, never merge.
- Write your full report to the report path you are given; return only: status, commits, one
  line of test results, concerns (5 lines max).

---

### Task 1: Exporters for home, event, players, player, teams, team

Owner: analytics agent. Files: `src/dlns/export/` (new modules + registration in the pipeline),
`src/dlns/db/` only if a view is missing, tests under `tests/export/`, `docs/export.md`.

- Add exporters for `page-players` (`pages/players.json`), `page-player`
  (`pages/player/{account_id}.json`), `page-teams` (`pages/teams.json`), `page-team`
  (`pages/team/{team_id}.json`), `page-event` (`pages/event/{event_id}.json`) and `page-home`
  (`pages/home.json`), following the existing exporters (`matches.py`, `match.py`,
  `coverage.py`) and the rules in `docs/export.md` ("Page rules"). Each output validates against
  its contract in the pipeline, like the existing ones.
- Default scope = all counted games. Rates use the existing Wilson/threshold definitions (plan
  §11); team stats use `eligible` games only; `eligible_no_sides` games count for players and
  heroes, never for teams or sides.
- Standings (event, home): per region, series W–L, game W–L, game diff, from the registry's
  series results (`dlns.registry.series_result`), never re-inferred.
- Tests: hand-checked expectations on fixture data for each payload (at least: one player's
  record and hero pool, one team's record and side split, one event's standings order, home's
  latest series), plus contract validation of every file.
- Update `docs/export.md` "Files" and "Page rules" for the new files.
- When done, run the real export once locally (`uv run python -m dlns.build && uv run python -m
  dlns.export --db data/dlns.duckdb`) to confirm it succeeds on all 535 matches; report the
  file counts. The archive is at `data/archive/` in the main checkout
  (`/Users/alejandroleon/code/deadlock-night-shift/data/archive`); pass `--archive` to build.

### Task 2: Frontend A: shell, home, matches, match, glossary, coverage

Owner: frontend agent A. Files: `site/src/layouts/`, `site/src/pages/index.astro`,
`site/src/pages/matches/`, `site/src/pages/match/`, `site/src/pages/glossary/`,
`site/src/pages/coverage/`, new components it needs, `site/src/lib/matches-list.ts` and
`site/src/lib/paginate.ts` (+ Vitest tests), `site/e2e/` specs `j1-*`, `j2-*`, `j3-*`.

- Shell: navigation per `nav.ts`, breadcrumb, footer with credits (deadlock-api, dlns-stats data,
  Valve disclaimer, plan §12 About).
- Home: from `pages/home.json` when `hasData('pages/home.json')`, else the current placeholder
  (Task 1 adds the file). Order per §12.
- Matches: an island with the §12 filter bar (event, region, stage, patch, last N events via
  `scope.ts`; team, player, hero), sortable table and pagination; filters live in the URL and
  survive reload. Player filtering uses `facts/player_match.json` fetched via `dataUrl()`.
  Helpers in `matches-list.ts` / `paginate.ts`, unit-tested.
- Match page `match/[id]`: §12 order: header, series strip, scoreboards per side, souls lead
  chart (`SoulLeadChart`) with objective markers, objectives, mid boss, pauses.
- Glossary and coverage pages from their payloads.
- Journeys (Playwright, fixture data): J2 (matches filtered by team and event via URL, reload
  keeps filters), J3 (filter with no results shows the empty state; low-sample flag visible),
  and the home → match leg of J1. Read entity ids from the fixture files, not hard-coded.
  Each journey runs an axe check (`@axe-core/playwright`, add it as a dev dependency) with no
  serious or critical violations.

### Task 3: Frontend B: events, players, teams

Owner: frontend agent B. Files: `site/src/pages/events/`, `site/src/pages/event/`,
`site/src/pages/players/`, `site/src/pages/player/`, `site/src/pages/teams/`,
`site/src/pages/team/`, new components it needs, `site/src/lib/entity-tables.ts` (+ Vitest
tests), `site/e2e/` specs `j1-*` (player → team leg) and `j4-*`.

- Events list (from `pages/matches.json` `dimensions.events` plus coverage counts) and event page
  `event/[id]` (§12: standings per region, series with scores linking to matches, top
  performers, hero picks).
- Players list: island with threshold control and the finite scope filters; the default view
  from `pages/players.json`, other scopes recomputed from `facts/player_match.json` with
  `metrics.ts` (`summarizePlayerRows`). Player page `player/[id]` per §12.
- Teams list and team page `team/[id]` per §12 (team stats: `eligible` games only).
- Table recompute helpers in `entity-tables.ts`, unit-tested against `metrics.ts`.
- Task 1 runs at the same time, so these payload files don't exist yet. Build your pages from
  the contract types; for local checks create a scratch data dir (not committed) by copying
  `site/tests/fixtures/data/` and adding `contracts/examples/page-*.json` at their export paths
  (ids from inside each example), and build with `DLNS_DATA_DIR` set to it. Pages must build
  with zero entities when a folder is absent (`playerIds()` returns `[]`).
- Journeys: J4 (event standings → series → match) and the match → player → team leg of J1, with
  axe checks as in Task 2. They will pass once the lead regenerates the fixture with Task 1's
  exporters; mark them `test.skip` when `pages/event/` is absent from the fixture, with that
  reason, so CI stays green until then.
