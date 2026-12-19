# Visual refresh Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Shorter headers with hero art, magnitude bars in tables, a home "latest event" panel, bigger hero-colour-ringed portraits, roster-first team pages, and the rating system hidden from the site.

**Architecture:** Extend the §13 tokens and the shared components (`PageHeader`, `DataTable`, `EntityChip`) so every page inherits the change; pure, unit-tested helpers in `site/src/lib/` compute everything (hero colours, bar widths, header art choice, home panel model, roster cards) at build time from JSON the site already exports. No contract or pipeline changes except Task 7 (team logos: `team_ref.logo`, contract 1.3.0).

**Tech Stack:** Astro 5 + Svelte 5 islands, TypeScript, Vitest (jsdom, @testing-library/svelte), Playwright + axe, plain CSS with §13 tokens.

**Spec:** `docs/superpowers/specs/2026-12-19-visual-refresh-design.md` (items 1–7 and "Builder check: answers and calls"; logos per the owner decision in Task 7).

## Global Constraints

- Only §13 tokens and gallery components; every new component or variant gets a state on `/dev/components` (`site/src/pages/dev/components.astro`).
- Hero colours come from `page-hero.art.accent` (official deadlock-api data). Never used for text; never for amber/sapphire meaning; fallback when null: ring `--border-strong`, bars and edges `--accent`.
- Bars are `aria-hidden` and supplementary: the number is always shown unchanged.
- Bar max = maximum over all rows of the table before any filtering.
- Header art: dimmed so the text zone shows art at ≤ 16 % strength (same rule as `HeroBanner.astro`), `loading="lazy"`, `fetchpriority="low"`, never the LCP element. Pages without art (Data, Glossary, Coverage, Compare, Search, 404) keep the beam.
- Portraits: 32 px in tables, 40 px on the Heroes list and home panel; 2 px ring in the hero colour.
- Roster cards are team-scoped ("with <team>"), from `facts/player_match.json` rows with that `team_id`, using `summarizePlayerRows` from `lib/metrics.ts`; all current-roster players get a card.
- Ratings: no page, nav item, search entry, column, section or glossary/Data mention on the site; `lib/ratings.ts`, `tests/ratings.test.ts`, the pipeline, export and `page-ratings` contract stay (dormant).
- Lighthouse budgets in `docs/performance.md` and the 3-viewport QA sweep (`playwright.qa.config.ts`) must pass; WCAG AA text contrast (`tests/tokens.test.ts`).
- Every check in CLAUDE.md passes; `site/docs/gallery.png` is reverted after Playwright runs.

## Review Focus

- A hero with `accent: null` or a very dark accent (McGinnis `#23549D`) must still show a visible ring/bar → Task 1 test `liftHeroColour` on `#23549D` and `null`.
- A table where every value is 0 or null (new event, filtered to nothing) must render no NaN/Infinity widths → Task 3 test `barWidth(0, 0)` and `barWidth(null, 10)`.
- A team whose current-roster player has no rows for that team in the facts (roster from a registry alias, or games not yet counted) must still get a card with name and "0 games" → Task 6 test.
- The latest event with no regional series, no `finals` stage, or no hero picks must still render a sensible panel (or omit hero row) → Task 5 tests.
- Old links to `/ratings/` (bookmarks, search index, glossary cross-links) must not lead to a broken page or a dead link on the site → Task 2 e2e check.

---

### Task 1: Hero colours and tokens

**Files:**
- Create: `site/src/lib/hero-colour.ts`
- Modify: `site/src/styles/tokens.css`, `site/src/lib/data.ts`, `docs/implementation-plan.md` (§13 new subsection "Hero colour"; tokens table rows)
- Test: `site/tests/hero-colour.test.ts`

**Interfaces:**
- Produces: `liftHeroColour(hex: string | null): string | null` (pure, in `hero-colour.ts`): returns a `#rrggbb` whose contrast with `--surface-1` (`#111a22`) is ≥ 3:1, lightening toward white in HSL lightness steps; `null` in → `null` out; colours already ≥ 3:1 returned unchanged (uppercase-insensitive input, lowercase output). Uses `contrastRatio` from `lib/contrast.ts`.
- Produces: `heroColours(): Map<number, string>` in `data.ts` (build-time only): for each `heroIds()`, `liftHeroColour(loadHero(id).art.accent)`, skipping nulls; memoised.
- Produces tokens: `--portrait-size: 32px`, `--portrait-lg: 40px`, `--hero-fallback: var(--border-strong)`, `--bar-height: 3px`, `--bar-opacity: 0.7`.

- [ ] **Step 1: Write failing tests** in `site/tests/hero-colour.test.ts`: `liftHeroColour('#23549D')` has `contrastRatio(result, '#111a22') >= 3`; `liftHeroColour('#C93C26')` keeps hue (result's HSL hue within 2° of input); `liftHeroColour('#6ee7e0')` returns `'#6ee7e0'`; `liftHeroColour(null)` is `null`.
- [ ] **Step 2: Run** `cd site && npx vitest run tests/hero-colour.test.ts` → FAIL (module missing).
- [ ] **Step 3: Implement** `liftHeroColour` and `heroColours`; add the tokens; update §13 (Hero colour rules exactly as Global Constraints, new tokens in the table).
- [ ] **Step 4: Run** `npx vitest run tests/hero-colour.test.ts tests/tokens.test.ts` → PASS.
- [ ] **Step 5: Commit** `git commit -m "Hero colour helper and tokens (visual refresh 1)"`.

### Task 2: Hide the rating system

**Files:**
- Delete: `site/src/pages/ratings/` (route), `site/src/components/TeamRatingSection.astro`, `site/src/components/RatingChart.svelte`, `site/e2e/ratings.spec.ts`
- Modify: `site/src/lib/nav.ts` (drop `'ratings'` key and nav item), `site/src/lib/search-index.ts` (no ratings entries), `site/src/pages/team/[id].astro`, `site/src/pages/teams/index.astro`, `site/src/pages/match/[id].astro`, `site/src/pages/matches/index.astro`, `site/src/pages/glossary/index.astro`, `site/src/pages/data/index.astro`, `site/src/lib/entity-tables.ts` / `matches-list.ts` (rating columns), gallery, `site/src/lib/ratings.ts` (header comment: dormant until a new system, design 2026-12-19), affected e2e/vitest tests, `site/lighthouserc*` if it lists `/ratings/`
- Test: `site/e2e/no-ratings.spec.ts`

**Interfaces:**
- Produces: `NAV_ITEMS` without ratings; `NavKey` union without `'ratings'`.
- Produces: `isRatingTerm(term: { term: string; id?: string }): boolean` in `site/src/lib/glossary-filter.ts` (true for Elo/rating entries) used by the glossary and Data pages.

- [ ] **Step 1: Write failing e2e** `no-ratings.spec.ts`: for `/`, `/teams/`, a team page, a match page, `/glossary/`, `/data/`, `/matches/`: `page.locator('a[href*="ratings"]')` count 0 and no visible text matching `/\bElo\b|\bRating\b/` outside the word "Rating" in unrelated contexts (assert on `nav`, tables' column headers and section headings); `/ratings/` responds with the 404 page (`h1` "Page not found").
- [ ] **Step 2: Run** `cd site && npx playwright test e2e/no-ratings.spec.ts` → FAIL.
- [ ] **Step 3: Implement** the removals; unit test for `isRatingTerm` in `site/tests/glossary-filter.test.ts` (Elo term true, KDA false).
- [ ] **Step 4: Run** `npm run check && npm run lint && npm test && npm run test:e2e` → PASS (journeys that asserted ratings updated).
- [ ] **Step 5: Commit** `git commit -m "Hide the rating system from the site (visual refresh 2)"`.

### Task 3: Bars and ringed portraits in DataTable

**Files:**
- Create: `site/src/lib/table-bars.ts`
- Modify: `site/src/lib/table-types.ts`, `site/src/components/DataTable.svelte`, `site/src/components/EntityChip.svelte`, gallery
- Test: `site/tests/table-bars.test.ts`, `site/tests/data-table-bars.test.ts`

**Interfaces:**
- Consumes: tokens from Task 1.
- Produces in `table-types.ts`: `Column.bar?: { mid?: number; hue?: 'accent' | 'row' }`; `TableRow.hue?: string` (lifted hero colour); `RichCell.hue?: string` (ring colour for that cell's portrait).
- Produces in `table-bars.ts`: `cellNumber(cell: Cell): number | null` (number, or `RichCell.sort` if numeric, else null); `columnMax(rows: TableRow[], key: string): number` (max of `cellNumber` over rows, 0 if none); `barWidth(value: number | null, max: number): number` (percentage 0–100, 0 when value null/≤0 or max ≤ 0).
- `DataTable` computes `columnMax` once from its full `rows` prop (before its own filtering/paging) for each column with `bar`, renders `<span class="bar" aria-hidden="true" style="--w:…%">` under the number, a `mid` tick at `mid / max`, colour `var(--row-hue)` when `hue: 'row'` and the row has `hue`, else `--accent` at `--bar-opacity`. Portraits render at `--portrait-size` with `box-shadow: 0 0 0 2px <RichCell.hue or --hero-fallback>`. `EntityChip` gets a `hue?: string | null` prop for the same ring.

- [ ] **Step 1: Write failing unit tests** `table-bars.test.ts`: `barWidth(5, 10) === 50`; `barWidth(0, 0) === 0`; `barWidth(null, 10) === 0`; `barWidth(12, 10) === 100`; `columnMax` over rows `[{cells:{v:2}},{cells:{v:{text:'7',sort:7}}},{cells:{v:null}}]` is 7; empty rows → 0.
- [ ] **Step 2: Write failing component test** `data-table-bars.test.ts`: a DataTable with a `bar` column renders one `.bar` per row with `aria-hidden="true"` and widths from the full rows even when `pageSize` shows one page; `mid: 0.5` renders `.bar-mid`; a row with `hue` sets `--row-hue`.
- [ ] **Step 3: Run** `npx vitest run tests/table-bars.test.ts tests/data-table-bars.test.ts` → FAIL.
- [ ] **Step 4: Implement**; add gallery states "Bars: magnitude, win rate with 50 % tick, hero-coloured rows, all-zero column" and "Portrait ring: hero colour, fallback, initials".
- [ ] **Step 5: Run** the two tests plus `npm test` → PASS.
- [ ] **Step 6: Commit** `git commit -m "DataTable bars and ringed 32 px portraits (visual refresh 3)"`.

### Task 4: Bars and colours on the pages; compact headers with art

**Files:**
- Create: `site/src/lib/header-art.ts`
- Modify: `site/src/components/PageHeader.astro`, `site/src/lib/hero-tables.ts`, `site/src/components/HeroesExplorer.svelte`, `site/src/lib/entity-tables.ts`, `site/src/lib/leaderboards-model.ts` (or where leaderboard columns live), list and entity pages that render `PageHeader` (`events`, `matches`, `players`, `teams`, `heroes`, `leaderboards`, `event/[id]`, `player/[id]`, `team/[id]`, `series/[id]`, `match/[id]`, `h2h/[pair]`), gallery
- Test: `site/tests/header-art.test.ts`, updates to `site/tests/hero-tables.test.ts`, `site/tests/entity-tables.test.ts`

**Interfaces:**
- Consumes: `heroColours()` (Task 1), `Column.bar`, `TableRow.hue`, `RichCell.hue` (Task 3).
- Produces: `PageHeader` props `art?: { background: string; accent?: string | null } | null` (site-relative path, resolved with `assetHref`) and `compact?: boolean` (default `true`; `false` only on the home page); existing `meta` slot used for key numbers.
- Produces in `header-art.ts`: `mostPickedHero(picks: readonly { hero: { hero_id: number }; picks?: number; pick_rate?: { numerator: number } }[]): number | null` (highest picks/numerator, ties → lower hero_id); `headerArt(heroId: number | null, hero: (id: number) => PageHero | null): { background: string; accent: string | null } | null` (null when no hero or the hero has no background).
- Bars on: Heroes list `pick_rate` and `win_rate` (`mid: 0.5`, `hue: 'row'`), hero pool tables on player/team pages `games` (`hue: 'row'`), leaderboards value column, Players and Teams lists `games`. The Heroes list's hero column uses 40 px portraits (`--portrait-lg`, via a `Column.portraitSize?: 'lg'` option added to `table-types.ts`). Header art per page: Heroes → most-picked overall; Events, Matches, Players, Teams, Records → most-picked hero of the latest event; event page → that event's most-picked; team page → the team's most-picked (hero pool first row); player page → the player's most-played; series/match/h2h → most-picked hero in those games if available, else none. Meta numbers: Events "N events · N counted games", Heroes "N heroes · N matches", Players "N players", Teams "N teams", Matches "N matches".

- [ ] **Step 1: Write failing tests** `header-art.test.ts`: `mostPickedHero([])` is null; ties pick the lower id; `headerArt(4, () => heroWithNullBackground)` is null; `headerArt(1, lookup)` returns `{ background: 'data/heroes/1/background.webp', accent: '#C93C26' }`. Extend `hero-tables.test.ts`: heroes columns `pick_rate` and `win_rate` have `bar` and rows carry `hue` from a supplied colour map.
- [ ] **Step 2: Run** `npx vitest run tests/header-art.test.ts tests/hero-tables.test.ts` → FAIL.
- [ ] **Step 3: Implement** helpers, `PageHeader` compact layout (padding-top `--space-4`, title `--text-xl`, subtitle one-line clamp ≥ 640 px, art strip right-aligned with scrim) and wire pages.
- [ ] **Step 4: Run** `npm run check && npm test && npx playwright test e2e/j6-hero.spec.ts e2e/j4-event-standings.spec.ts e2e/layout-header-coverage.spec.ts` → PASS (update height/offset assertions in `layout-header-coverage.spec.ts` to the new header).
- [ ] **Step 5: Commit** `git commit -m "Compact headers with hero art; bars and hero colours on pages (visual refresh 4)"`.

### Task 5: Home "latest event" panel

**Files:**
- Create: `site/src/lib/latest-event.ts`, `site/src/components/LatestEventPanel.astro`
- Modify: `site/src/pages/index.astro`, gallery
- Test: `site/tests/latest-event.test.ts`, `site/e2e/j1-home-match.spec.ts`

**Interfaces:**
- Consumes: `loadHome()`, `loadEvent()`, `heroColours()`, `headerArt`, `mostPickedHero`.
- Produces: `latestEventPanel(event: PageEvent): LatestEventPanel | null` with
  `LatestEventPanel = { event: { id: string; name: string; start: string | null; end: string | null }; regions: { region: string | null; leader: { team_id: string; name: string; series_wins: number; series_losses: number }; final: { winner: string; loser: string; score: [number, number] } | null }[]; heroes: { hero_id: number; name: string; portrait: string | null; picks: number }[] }`. `regions` from `event.standings` (one entry per standings group, leader = rank 1); `final` from the series in that region with `stage === 'finals'` and a known winner, else null; `heroes` = top 3 of `event.hero_picks` by `pick_rate.numerator`. Returns null when the event has no standings and no hero picks.
- `LatestEventPanel.astro` props `{ panel: LatestEventPanel; art: { background: string; accent: string | null } | null; colours: Map<number, string> }`; winner shown with the word "won" and weight, never colour alone; heroes as 40 px ringed portraits with "N picks", each hero tile with a 1 px top edge in its hero colour (instead of the white lit edge); whole panel links to `event/<id>/`.

- [ ] **Step 1: Write failing tests** `latest-event.test.ts`: from a fixture event with two regions and a `finals` series → two regions, `final.score` matches; an event whose series are all stage `other` → `final` null and leader present; event with no `hero_picks` → `heroes` empty; no standings and no picks → null; top 3 ordering by numerator, ties by lower hero_id.
- [ ] **Step 2: Run** `npx vitest run tests/latest-event.test.ts` → FAIL.
- [ ] **Step 3: Implement**; panel is the first section on `/` (above "Latest results"); gallery states: two regions with finals, single region without finals, no heroes.
- [ ] **Step 4: Extend** `j1-home-match.spec.ts`: the panel heading links to the latest event page, shows each region's leader name from the fixture event, and the three hero names; axe clean.
- [ ] **Step 5: Run** `npx vitest run tests/latest-event.test.ts && npx playwright test e2e/j1-home-match.spec.ts` → PASS.
- [ ] **Step 6: Commit** `git commit -m "Home latest event panel (visual refresh 5)"`.

### Task 6: Roster-first team pages

**Files:**
- Create: `site/src/lib/roster-cards.ts`, `site/src/components/RosterCards.astro`
- Modify: `site/src/pages/team/[id].astro`, gallery
- Test: `site/tests/roster-cards.test.ts`, `site/e2e/j1-player-team.spec.ts`

**Interfaces:**
- Consumes: `loadPlayerFacts()`, `summarizePlayerRows`, `heroColours()`, hero refs for portraits (from `loadHeroes()` rows: `hero_id → { name, portrait }`).
- Produces: `rosterCards(roster: PageTeam['current_roster'], rows: readonly PlayerMatchRow[], teamId: string, heroes: Map<number, { name: string; portrait: string | null }>): RosterCard[]` with `RosterCard = { account_id: number; name: string; games: number; win_rate: Rate; kda: Stat; heroes: { hero_id: number; name: string; portrait: string | null; games: number }[] }`; rows filtered to `row.team_id === teamId && row.account_id === player`; `heroes` = top 3 by games, ties lower hero_id; order = roster order (games desc). A player with no rows → `games: 0`, empty heroes, `win_rate`/`kda` from the empty summary (value null).
- `RosterCards.astro` props `{ cards: RosterCard[]; team: string; colours: Map<number, string> }`: card = linked name, "N games with <team>", win rate (with low-sample badge when flagged), KDA, three 32 px ringed portraits; grid 3 across ≥ 1024 px, 2 across ≥ 640 px, 1 below.
- Team page order: header → two-column block (Record summary left, "Current roster" cards right; stacked < 1024 px) → By patch → Series → Hero pool → Objective habits → Head-to-head → Roster history (moved down, table of the full history). The old "Roster" DataTable is replaced by the cards.

- [ ] **Step 1: Write failing tests** `roster-cards.test.ts`: two players, rows across two teams → games and win rate counted only for `teamId`; KDA equals `summarizePlayerRows(filtered).kda`; top heroes ordered with tie rule; a roster player with no rows → `games: 0` and `heroes: []`.
- [ ] **Step 2: Run** `npx vitest run tests/roster-cards.test.ts` → FAIL.
- [ ] **Step 3: Implement** helper, component, page reorder; gallery states (full card, low sample, no games).
- [ ] **Step 4: Extend** `j1-player-team.spec.ts`: at 1280×800 the "Current roster" heading and the first card are within the viewport without scrolling; each card links to its player page; card count equals the fixture team's `current_roster` length.
- [ ] **Step 5: Run** `npx vitest run tests/roster-cards.test.ts && npx playwright test e2e/j1-player-team.spec.ts` → PASS.
- [ ] **Step 6: Commit** `git commit -m "Roster-first team pages with player cards (visual refresh 6)"`.

### Task 7: Team logos

Owner decision 2026-12-19: use the 22 logos dlns-stats hosts (including The Uncs) plus AUSKR from Liquipedia (public domain); skip Requiem and Pulsar Esports; every other team keeps a letter badge. Research results: `/private/tmp/claude-501/s/820040405149/scratchpad/logos/logos.json` (fields `team_id`, image URL, page URL, source type, confidence).

**Files:**
- Create: `data/nightshift/team_logos.csv` (curated, reviewed: `team_id,source_url,page_url,credit`; 23 rows), `data/assets/teams/<team_id>.webp`, `data/assets/teams/manifest.json`, `src/dlns/export/team_logos.py`
- Modify: `tools/refresh_assets.py` (new `team-logos` subcommand), `contracts/defs.schema.json` (`team_ref.logo`: string or null, site-relative path like `hero_ref.portrait`), `docs/schema.md`, contract version → 1.3.0 (SCHEMA_VERSION, examples, `npm run gen:types`), the export code that builds `team_ref`s, `site/src/components/EntityChip.svelte` (team logo 24 px, fallback to the text badge), DataTable team cells, `site/src/pages/team/[id].astro` header (64 px logo beside the title), `site/src/components/AppShell` footer + `site/src/pages/data/index.astro` credits, README credits, gallery
- Test: `tests/test_refresh_assets.py`, `tests/export/test_team_logos.py`, `site/tests/…` for the chip, `site/e2e/…` team page

**Interfaces:**
- Produces: `refresh_team_logos(client: httpx.Client, registry_dir: Path, target: Path) -> str`: reads `team_logos.csv`, downloads each `source_url`, converts to WebP max 128×128 (keep transparency; Pillow, same helpers as hero images), writes `data/assets/teams/<team_id>.webp` and a manifest `{team_id: {source_url, page_url, credit, sha256, width, height}}`; unchanged images not rewritten; a failed download keeps the previous file and is reported (exit 1).
- Produces: export copies only manifest-listed logos to `<out>/teams/<team_id>/logo.webp` and fills `team_ref.logo` (`data/teams/<team_id>/logo.webp`) wherever a team ref is exported; null otherwise.
- Display: logos sit on `--surface-2` (white/grayscale-alpha logos stay visible on the dark theme); `alt=""` beside the visible team name (decorative), `loading="lazy"`, fixed width/height (no layout shift).
- Credits: footer "Team logos: each team's own mark, via dlns-stats (AUSKR via Liquipedia)"; Data page lists each logo's source page.

- [ ] **Step 1: Write failing tests**: refresh with a fake client writes 128 px WebP + manifest and keeps the old file on a failed download; export test: a team with a manifest entry gets `team_ref.logo` and the file is copied, a team without gets null; site test: chip renders `<img>` for a logo and the text badge without one.
- [ ] **Step 2: Run** `uv run pytest -q tests/test_refresh_assets.py tests/export/test_team_logos.py` → FAIL.
- [ ] **Step 3: Implement**; create `team_logos.csv` from the research JSON (owner-approved list above); run `uv run python tools/refresh_assets.py team-logos` (network) and commit the images; contract change first, then `npm run gen:types`; regenerate the site fixture data (`tests/fixtures/data`) the way the hero-art work did.
- [ ] **Step 4: Run** all Python checks and `npm run check && npm test && npx playwright test e2e/j1-player-team.spec.ts` → PASS.
- [ ] **Step 5: Commit** `git commit -m "Team logos from dlns-stats and Liquipedia (visual refresh 7)"`.

### Task 8: Full verification, docs and screenshots

**Files:**
- Modify: `docs/review-log.md` (decision rows: hero colours + art, bars, compact headers, home panel, roster cards, ratings hidden), `docs/implementation-plan.md` §13 (header, bars, portraits, home panel), `docs/performance.md` if numbers change, `README.md` if it mentions ratings
- Test: whole suite

- [ ] **Step 1: Run** every CLAUDE.md check: `uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest -m "not network"`; `cd site && npm run check && npm run lint && npm test && npm run test:e2e && npx playwright test -c playwright.qa.config.ts` → all PASS; `git checkout site/docs/gallery.png`.
- [ ] **Step 2: Run** Lighthouse on the budgeted templates (`docs/performance.md` procedure) with full data → within budget; record numbers.
- [ ] **Step 3: Build** with full data (`npm run build` after `uv run python -m dlns.export --db data/dlns.duckdb`), screenshot before (live site) / after (local preview) at 1280 and 375 for: home, heroes list, events, team page (Cloud9), player page, leaderboards → save under the scratchpad `visual-refresh/` folder.
- [ ] **Step 4: Commit** docs `git commit -m "Visual refresh: docs and decisions (visual refresh 7)"`.
