# Less Clutter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show less up front on the team, hero, home and match pages while keeping every number one click away.

**Architecture:** One new gallery component, `Disclosure.astro` (native `<details>`/`<summary>`), wraps the long or secondary content; pages slice what shows first. Home top performers are grouped per stat by a pure helper in `site/src/lib/`. Site only: no contract, pipeline or data change.

**Tech Stack:** Astro 5 + Svelte 5, TypeScript, Vitest, Playwright (fixture data in `site/tests/fixtures/data`).

**Spec:** `docs/superpowers/specs/2026-12-19-declutter-design.md`

## Global Constraints

- No data, column, page or metric removed; no change to `contracts/`, `src/dlns/` or `data/`.
- Existing §13 tokens only; the one new component (`Disclosure.astro`) gets a gallery entry in `site/src/pages/dev/components.astro`.
- Collapsed content uses native `<details>`/`<summary>`: works without JS; summary is keyboard-focusable and shows the global focus ring.
- Summary copy pattern: `Show all {N} series`, `Show all {N} patches`, `Show all {N} objectives`, `Show roster history`, `Show the table`.
- A list at or under its visible count shows no disclosure (no "Show all 3 series" when all 3 are visible).
- Visible counts: team series **6**, team patches **5** (the latest five), home top performers **3 per stat**.
- "X won" result lines: visually hidden (class `visually-hidden`, already in `base.css`) only when the series has a counted winner (`seriesOutcome(s).a !== 'none'`); other result text stays visible.
- Before pushing, the owner gets before/after screenshots (controller's job, not a task).
- Run checks from `site/`: `npm run check && npm run lint && npm test && npm run test:e2e`; restore `site/docs/gallery.png` after Playwright (`git checkout -- docs/gallery.png`).

## Review Focus

- A team with ≤ 6 series or ≤ 5 patches: no disclosure is rendered, nothing is duplicated.
- Content inside a closed `<details>` with a `client:visible` island (DataTable) must render and hydrate once opened; the server-rendered table is present in the DOM while closed.
- Home tile with fewer than 3 players for a stat, and a stat whose value is unavailable (`stat.value === null`) still shows its reason text.
- Mixed low samples on home (some players ≥ 10 games): per-row flag stays; all-low case shows one note.
- 375 px: summaries and tiles don't overflow horizontally.

---

### Task 1: Disclosure component and the team page

**Files:**
- Create: `site/src/components/Disclosure.astro`
- Modify: `site/src/pages/team/[id].astro` (sections `h-series`, `h-by-patch`, `h-history`)
- Modify: `site/src/pages/dev/components.astro` (gallery entry with `id="disclosure-sample"`)
- Test: `site/e2e/declutter.spec.ts` (new)

**Interfaces:**
- Produces: `Disclosure.astro` with props `{ summary: string; open?: boolean }` and a default slot. Renders `<details class="disclosure"><summary>{summary}</summary><div class="disclosure-body"><slot /></div></details>`. Summary styled as a quiet button-like row (accent text, chevron that rotates when open, `--space-*` padding, `--border` top/bottom hairline optional); `summary::-webkit-details-marker` hidden.

- [ ] **Step 1: Write the failing e2e tests** in `site/e2e/declutter.spec.ts`. Pick, from `tests/fixtures/data/pages/team/*.json`, one team with > 6 series if any exists, else assert on the team with the most series. Tests:
  - `team: shows the 6 latest series and the rest behind "Show all N series"`: count `section[aria-labelledby="h-series"] > ul.series-list > li` (visible list) === `min(6, N)`; if N > 6, `summary` with text `Show all ${N} series` exists, the `details` is closed, and after clicking it the hidden list's items are visible and total cards === N.
  - `team: a team with at most 6 series has no disclosure` (use a fixture team with ≤ 6): `section[aria-labelledby="h-series"] details` count 0.
  - `team: by patch shows the latest 5 patches`: the visible table (id `by-patch-recent` when N > 5, else `by-patch`) has `min(5, N)` body rows; when N > 5 a `Show all ${N} patches` summary holds table `#by-patch` with N rows.
  - `team: roster history starts collapsed`: `section[aria-labelledby="h-history"] details` has no `open` attribute; summary text `Show roster history`; the timeline is attached in the DOM.
  - `gallery: disclosure opens with the keyboard`: on `/dev/components/`, focus `#disclosure-sample summary`, press Enter, `details` gets `open`.
- [ ] **Step 2: Run** `npx playwright test e2e/declutter.spec.ts` — expect FAIL (no disclosure).
- [ ] **Step 3: Implement `Disclosure.astro`**, then on the team page: series → `SeriesList` with `t.series.slice(0, 6)` and, when longer, a `Disclosure summary={`Show all ${t.series.length} series`}` holding `SeriesList` of `t.series.slice(6)` (label `Older series of ${name}`); by patch → visible `DataTable id="by-patch-recent"` with the last 5 rows of `byPatch` (rows are oldest first; keep that order) and the full `DataTable id="by-patch"` inside `Show all N patches`; when ≤ 5 rows, just the single `by-patch` table as today. Roster history → `RosterTimeline` inside `Disclosure summary="Show roster history"`. Add the gallery entry.
- [ ] **Step 4: Run** the new spec plus `e2e/j1-player-team.spec.ts` (it reads team pages) — expect PASS; fix any existing assertion that needs the disclosure opened first.
- [ ] **Step 5: Commit** `site/src/components/Disclosure.astro site/src/pages/team/[id].astro site/src/pages/dev/components.astro site/e2e/declutter.spec.ts` (plus any adjusted spec) with message `Declutter: Disclosure component; team page shows 6 series, 5 patches, roster history collapsed`.

### Task 2: Hero trends and match objectives

**Files:**
- Modify: `site/src/pages/hero/[id].astro` (the `trends.map` sections)
- Modify: `site/src/pages/match/[id].astro` (section `objectives-title`)
- Test: `site/e2e/declutter.spec.ts`, `site/e2e/j6-hero.spec.ts` if it needs the table opened

**Interfaces:**
- Consumes: `Disclosure.astro` `{ summary: string; open?: boolean }` from Task 1.

- [ ] **Step 1: Write failing tests** in `declutter.spec.ts`:
  - `hero: each trend leads with its chart; the table is behind "Show the table"`: on a fixture hero page, inside `section[aria-labelledby="h-patch"]` and `h-event`, the chart frame precedes a closed `details` whose summary is `Show the table`; table `Pick and win rate by patch` is attached (not visible) until the summary is clicked, then visible.
  - `match: objectives start collapsed`: on `/match/40948993/`, `section[aria-labelledby="objectives-title"] details` is closed with summary `Show all ${n} objectives` where n = the fixture's objective row count; clicking shows table `Objectives`. If a fixture match has 0 objectives, the EmptyState shows with no disclosure.
- [ ] **Step 2: Run** — expect FAIL.
- [ ] **Step 3: Implement:** hero — `FormChart` first, then `Disclosure summary="Show the table"` wrapping the existing `DataTable` (unchanged props). Match — wrap the objectives `DataTable` in `Disclosure summary={`Show all ${objectiveRows.length} objectives`}` when `objectiveRows.length > 0`; otherwise render the table as today (its empty state).
- [ ] **Step 4: Run** `npx playwright test e2e/declutter.spec.ts e2e/j6-hero.spec.ts e2e/j1-home-match.spec.ts` — expect PASS (adjust existing assertions that expect these tables visible: open the disclosure first or assert `toBeAttached`).
- [ ] **Step 5: Commit** with message `Declutter: hero trends lead with the chart, match objectives collapsed`.

### Task 3: Home top performers and quiet "won" lines

**Files:**
- Create: `site/src/lib/top-performers.ts`
- Modify: `site/src/pages/index.astro` (top performers section, latest results `.result` line)
- Modify: `site/src/components/SeriesList.astro` (`.result` line)
- Test: `site/tests/top-performers.test.ts` (new), `site/e2e/declutter.spec.ts`, `site/e2e/winners.spec.ts`

**Interfaces:**
- Produces: `export interface PerformerGroup { metricId: string; rows: TopPerformer[] }` and `export function groupTopPerformers(rows: TopPerformer[], perMetric = 3): PerformerGroup[]` — groups by `metric_id` in first-seen order, keeps input order within a group (the export already ranks), caps each group at `perMetric`. Also `export function allLowSample(rows: TopPerformer[], threshold = LOW_SAMPLE_GAMES): boolean` — true when every row's `stat.n` is under the threshold (`isLowSample` from `lib/metrics`); false for an empty list.

- [ ] **Step 1: Write failing unit tests** in `site/tests/top-performers.test.ts`:
  - `groups by metric in first-seen order and caps at 3`: 12 rows across `kda`×3, `souls_per_min`×3, `damage_per_min`×3, `healing_per_min`×3 plus a 4th `kda` row at the end → 4 groups, ids in that order, each length 3, the 4th kda row dropped.
  - `keeps a short group`: `kda`×1 → one group of length 1.
  - `allLowSample`: all n=2 → true; one n=12 → false; `[]` → false.
- [ ] **Step 2: Run** `npx vitest run tests/top-performers.test.ts` — expect FAIL.
- [ ] **Step 3: Implement** `top-performers.ts`.
- [ ] **Step 4: Run** it — expect PASS.
- [ ] **Step 5: Write failing e2e tests** in `declutter.spec.ts`:
  - `home: one tile per stat with up to 3 players`: tile count === number of distinct `metric_id` in fixture `pages/home.json` `top_performers`; each tile lists ≤ 3 player links; the first row's value is the large `.value`.
  - `home: one low-sample note when all are low`: if `allLowSample` holds for the fixture, the section has exactly one low-sample badge/note and no per-row badges; otherwise per-row flags only on low rows.
  - `result cards: "X won" is visually hidden for counted winners but stays in the accessibility tree`: for a counted home card, `.result` has class `visually-hidden` and `getByText(/ won$/)` is attached; for an uncounted card (if the fixture has one) the text is visible.
- [ ] **Step 6: Implement** the home tile: eyebrow (metric link, as today), the leader's value large plus name · team, then rows 2–3 as a compact list `name · team … value` (value `num`, muted team); per-row `LowSampleBadge` only when `!allLowSample(...)` and that row is low; when all low, one `LowSampleBadge`-style note in the section heading line (`Low sample: every player here has under 10 games`). Unavailable values keep `REASON_LABELS`. Add `visually-hidden` to the `.result` paragraph on home cards and `SeriesList` when the series has a counted winner. Update `winners.spec.ts` assertions that expected the "won" line visible to `toBeAttached()`.
- [ ] **Step 7: Run** the full site checks: `npm run check && npm run lint && npm test && npm run test:e2e` — expect all PASS; restore `docs/gallery.png`.
- [ ] **Step 8: Commit** with message `Declutter: home top performers per stat, one low-sample note, quiet won lines`.
