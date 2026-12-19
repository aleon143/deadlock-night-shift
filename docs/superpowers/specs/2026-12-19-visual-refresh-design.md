# Visual refresh, team pages and team logos — design

Date: 2026-12-19. Owner: aleon143. Status: approved in conversation (items 1–6); item 7 (logos)
pending research.

## Intent

Before submission (deadline 2026-12-30) the site should look like it belongs to Deadlock rather
than a generic dark dashboard, and put the players in front on team pages. Owner's words: "more
vibrancy and colors that fit the same theme to make less bland", "use references to that of the
deadlock art as inspiration", and on team pages the current roster "is disregarding them in a
sense". The rating system is removed "until later on, where can create a better calculation
system".

## Goals

1. **Shorter page headers** on every page that uses `PageHeader`.
2. **Bars in tables**: a thin magnitude bar under the main number columns.
3. **Home "latest event" panel.**
4. **Bigger hero portraits** with a hero-colour ring.
5. **Colour from hero colours and official art** (owner chose this over art-deco brass, 2026-12-19).
6. **Team pages: roster up top, as player cards; rating system hidden from the site.**
7. **Team logos** on team pages and team chips, from public sources (owner request, 2026-12-19).

## Non-goals

- No change to statistics, the pipeline's numbers or the JSON contracts' meaning (contract
  changes only if item 7 needs a `logo` field).
- No light theme, no new fonts, no animation beyond §13 motion rules.
- Rating code is not deleted: `src/dlns` Elo, `ratings.json` export and `lib/ratings.ts` stay so a
  better system can return. Only the site stops showing it.

## Anti-goals (a failure even if it works)

- Colour that carries meaning on its own, or hero colour used as text or as a side colour
  (amber/sapphire stay reserved and symmetric).
- A busy page: art behind data, bars that compete with the numbers.
- Slower pages: Lighthouse budgets (docs/performance.md) and the 3-viewport QA sweep must still pass.
- Any imagery not from an official or team-published source; no AI-generated images.

## Constraints

- §13 tokens and gallery components only; this work **extends §13** (new tokens, components and
  gallery states) and records the owner decisions in `docs/review-log.md`.
- Contrast: all text pairs keep WCAG AA (the token test enforces it). Non-text fills that are the
  only visible cue need ≥ 3:1; bars are supplementary (the number is always shown), so they are
  decorative (`aria-hidden`).
- Hero colours come from `data/assets/heroes.json` `accent_hex` (official deadlock-api data),
  already exported as `art.accent` / per hero.
- Static site, Astro + Svelte; base path `/deadlock-night-shift/`.

## Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| A. Hero colours + dimmed official hero art | Colour from Valve's own data; keeps the teal/slate base and fair sides | **Chosen by owner** |
| B. Art-deco brass ornament | Closest to Deadlock's menus, but warm gold clashes with the amber side colour, which would need recolouring | Rejected |
| C. Both | Richest, most work, risk of busy pages | Rejected |

Build approach: extend the existing tokens and shared components (`PageHeader`, `DataTable`,
entity chip, home page) so every page inherits the change. A separate theme layer was rejected:
it would duplicate §13 and drift.

## Design

### 1. Shorter headers (`PageHeader.astro`)

- Height roughly halves (~200 px → ~110 px on desktop): padding-top `--space-10` → `--space-4`,
  title `--text-2xl` (40 px) → `--text-xl` (28 px) on list pages, eyebrow and title stay stacked
  but tight; subtitle clamps to one line on desktop (full text still in the DOM), two on phones.
- A right-aligned **meta slot** for key numbers (already exists on team pages; used on list pages,
  e.g. Events "70 events · 548 counted games", Heroes "65 heroes · 548 matches").
- **Hero art strip**: optional `art` prop: one hero background, `object-fit: cover`, right-aligned,
  dimmed under the same scrim rule as `HeroBanner` (text zone ≤ 16 % art strength), lazy, low
  priority (never the LCP element). Each page picks a fixed hero chosen at build time from the data
  (e.g. Heroes: most-picked hero; Events/Matches: most-picked hero of the latest event; team page:
  the team's most-played hero; player page: the player's most-played hero). No art → today's
  beam.
- Hero page keeps `HeroBanner`.

### 2. Bars in tables (`DataTable`)

- New optional column property `bar: { max?: number; mid?: number; colour?: 'accent' | 'hero' }`.
  The cell renders the number as today plus a 3 px bar beneath it, width = value / max (max
  defaults to the column's maximum over all rows, not the page), `aria-hidden`.
- `mid` draws a 1 px tick (win rate: 0.5).
- Colour: `--accent` at reduced opacity by default; in rows with a hero, the hero colour
  (`--row-hero` custom property set per row).
- Columns: Heroes list pick rate + win rate; Records/leaderboards value; Players and Teams lists
  games; hero pool tables on player/team pages (games). Ratings columns are gone (item 6).
- Sorting, paging and the phone column toggle unchanged.

### 3. Home "latest event" panel

- First section on the home page, full width card above "Latest results".
- Background: dimmed official background art of the event's most-picked hero (same scrim rule).
- Content: event name + dates (link to the event page); per region the final's winner, score and
  loser in large type (winner emphasised, not by colour alone: "won" text and weight); the three
  most-picked heroes as 40 px portraits with names and pick counts.
- Data: from the existing `home.json` / event page JSON at build time; if the latest event has no
  resolved final, show its standings leader per region with "leads"; if no data, the panel is
  omitted.

### 4. Bigger portraits

- `--portrait-size` 24 → 32 px in tables (row height grows to 40 px only where a portrait is
  present), 40 px on the Heroes list and in the home panel.
- Each portrait gets a 2 px ring in the hero colour (`box-shadow`), with the existing initials
  fallback ringed in `--border-strong`.

### 5. Colour rules (new §13 subsection "Hero colour")

- New token `--hero` (per element, set from `art.accent`), and a helper that lifts dark hero colours
  to a minimum lightness so a ring/bar stays visible on `--surface-1` (target ≥ 3:1; decorative
  anyway). Never used for text, never for amber/sapphire meaning.
- Cards that represent a hero (hero pool cards, home panel heroes, hero chips) get a 1 px top edge
  in the hero colour instead of the white lit edge.
- Teal remains the interaction colour (links, focus, selection).

### 6. Team pages and ratings

**Roster first.** Directly under the header, a two-column block on desktop (stacked on phones):
left the existing Record summary (series and game record, side split); right **Current roster** as
player cards. Each card: player name (link), games for this team, overall win rate, KDA, and the
player's three most-played heroes as 32 px ringed portraits (from the player page JSON, read at
build time; missing player page → name and games only). Cards in a responsive grid (2–3 across on
desktop, 1–2 on phones), sorted by games for the team. Roster history stays further down.

**Ratings hidden.** Remove from the site: the Ratings nav item and `/ratings/` page (not built;
the old URL serves the 404 page), the rating section and chart on team pages, rating columns on
the teams list and match pages, rating text in the glossary and the Data page, and any home
mentions. Keep the pipeline, export and `lib/ratings.ts` with their tests (a comment marks them
as dormant). Journeys and QA checks that assert ratings are removed or rewritten; a test asserts
no page links to `/ratings/`.

### 7. Team logos (pending research)

- A research pass (running) lists, per team, a logo the team itself publishes (X/Twitter avatar,
  Liquipedia infobox, DeadlockTV page, dlns-stats asset), with its source URL and licence note.
- If adopted: logos pinned into `data/assets/teams/<team_id>.webp` (small, e.g. 128 px) with a
  manifest recording source URL and licence, exported like hero art, shown on the team page header
  (64 px) and team chips (24 px). Teams without a logo keep a monogram badge. Credits line in the
  footer/Data page: "Team logos belong to their teams; sources listed on the Data page".
- §13 currently limits imagery to official game assets: adopting logos is an owner decision to
  record. Exact scope decided after the research report.

## Testing and acceptance

- Unit tests for bar width/max/mid, hero colour lifting, roster card data join, header art choice.
- Gallery states for every new component and variant (header with/without art, bars, home panel
  with/without final, roster card with/without player page, ringed portrait and fallback).
- Playwright: journeys updated (J-list for ratings removed), new checks for the home panel, team
  roster position (roster visible above the fold at 1280×800), no `/ratings/` links.
- QA sweep (375/768/1280) and axe pass; Lighthouse budgets hold on budgeted templates.
- Before/after screenshots sent to the owner before anything is pushed.

## Left to the builder

Exact spacing values within the token scale, the lightness floor for hero colours, the bar
opacity, which hero each list page uses for its header art (rule above), card grid breakpoints.

## Builder check: answers and calls (2026-12-19)

A reviewer read this design before planning. Its questions, settled:

1. **Roster card numbers are team-scoped** (lead's call): games, win rate, KDA and top heroes are
   computed at build time from `facts/player_match.json` rows with this `team_id` (same formulas
   as `lib/metrics.ts`), labelled "with <team>". This matches the "games for this team" figure
   and adds no client JavaScript. All current-roster players get a card (at most 6 today).
2. **Missing hero colour** (`accent` null): ring falls back to `--border-strong`, bars and edges to
   `--accent`.
3. **Hero colour in tables** only where the row is a hero (Heroes list, hero pool tables); all
   other tables use `--accent`. Bar max is over all rows of the table **before** filtering, so
   bars don't jump as filters change (in `HeroesExplorer` that is the unfiltered scope's rows).
4. **Header numbers and art** are computed in each page's frontmatter from JSON it already loads
   (or small page JSON at build time; nothing extra shipped to the browser). Pages without an
   obvious hero (Data, Glossary, Coverage, Compare, Search, 404) keep the beam and no art.
5. **Ratings hidden**: delete the `pages/ratings/` route (old URL → 404), drop its nav and search
   index entries, filter rating terms out of the glossary and Data page at render time (the export,
   `page-ratings` contract, pipeline and their tests stay, marked dormant). Rating columns on teams
   list and match pages go. Tests asserting ratings are updated or removed; a new check asserts no
   link to `/ratings/`.
6. **Home panel event and "final"**: the latest event by start date. Per region (or one block if
   the event has no regional series): the standings leader with series record, and the final's
   score when a series with stage `finals` exists; otherwise the leader's line reads "1st". Mixed
   or partial events show what standings exist. Data from the event page JSON at build time.
7. **Logos are a separate, later step**, after the research report and an owner decision; this
   plan does not touch contracts.
8. **Above the fold** means the first row of roster cards at 1280×800. One branch
   (`visual-refresh`); before/after screenshots go to the owner before the push; after the owner's
   OK, one PR with auto-merge once Codex is clean.

## Logos: owner decision (2026-12-19)

Research found logos for 25 of 46 teams. Owner chose: the 22 logos hosted by dlns-stats
(`cdn.dlns-stats.co.uk/public/images/teamLogos/`), including The Uncs (owner chose to use its
photo-style logo), plus AUSKR from Liquipedia (public domain). Requiem and Pulsar Esports
(copyrighted on Liquipedia, uncertain match) are skipped. Other teams keep a letter badge. Credit:
"each team's own mark, via dlns-stats". Implemented as plan Task 7; this supersedes "Builder check"
answer 7 (logos are now in this plan, with contract 1.3.0 adding `team_ref.logo`).
