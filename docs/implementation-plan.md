# Implementation plan: Night Shift analytics dashboard

Status: **draft v2 for approval**, 2026-12-16 (AI-for-UI and dlns-stats decisions applied); independently reviewed by Codex in four rounds (14 findings, all resolved; see [review-log.md](review-log.md)). Submission target 2026-12-30 (hackathon deadline 2027-01-01).
Supersedes phase 1 of [design.md](design.md) once approved; design.md phases 2–3 (win probability, OCR) stay as stretch goals.

Evidence markers used throughout:

- **[V]** verified by a call or query we ran (date 2026-12-15/16)
- **[D]** documented by the source but not exercised
- **[A]** assumption we are acting on
- **[Q]** open question; who answers it is named

---

## 1. Executive summary and product vision

A fast, static analytics site for Deadlock Night Shift that answers the questions casters, players and viewers actually ask: who is winning, who is playing well, which heroes the league trusts, and how two teams or players compare. It covers every Night Shift match we can identify, and it updates itself weekly. The confirmed historical baseline is **407 weekly-league games** with teams, sides and full API data, plus **63 Night Shift Open 1 games** that are in the API but have no side data in the source, so they count for player and hero stats only (one more Open game, 85629356, is pending in the API) [V, §10]. Counts are of ids served by the bulk endpoint; each still has to pass full-payload validation on ingest.

What makes it worth building next to dlns-stats.co.uk, which is already rich (see §3):

1. **Clean competitive identity.** One team id per team across renames and spelling variants (dlns-stats lists "Melee Creeps", "MELEE CREEPS" and "melee creeps" separately [V]). Proper standings, series records and head-to-head per event and region, which dlns-stats lacks ("season totals are being reworked" [V]).
2. **Broadcast kit.** A series preview page per upcoming or past series: head-to-head, recent form, hero pools, player matchups, plus the same data as JSON for overlays and bots. This targets the hackathon's stated aim, "projects that will enhance our broadcast and wider community".
3. **Honest statistics.** Sample sizes on every rate, Wilson intervals on win rates, minimum-game thresholds, a metric glossary, and a data-coverage page. Unavailable data is shown as unavailable, never as zero.
4. **Objective and side analytics** built from the full timelines: first guardian, mid boss control, soul lead at 12:00, comeback rate, side balance.
5. **Speed and durability.** Pre-rendered static pages, no server to keep alive on event night, free hosting, shareable URLs for every filter.

Stretch (only after the above ships): the post-match win-probability chart from design.md phase 2.

## 2. Existing repository assessment

[V] Repository `aleon143/deadlock-night-shift`, `main` at `08fa5d5`:

| Path | State | Relevance |
|---|---|---|
| `docs/design.md` | Draft v3 (static site, curated registry, phases 1–3) | Basis for this plan; phase 1 is replaced by this document |
| `docs/labeling.md`, `data/labels/`, `tools/extract_events.py`, `tests/test_extract_events.py` | VOD frame labeling for the OCR phase; 52 passing tests | Out of scope for the dashboard; kept, not extended |
| `.gitignore` | Python template plus video, screenshots, `data/raw/` | Keep; add `site/dist/`, `node_modules/`, `*.duckdb` |
| Packaging, CI, `src/` | **None yet** | Created in phase 1 |

Environment [V]: Python 3.14 in WSL, uv, ruff, mypy, pytest available; Node 26 via nvm (Codex CLI 0.177.4 runs on it); gh CLI authenticated; no ffmpeg in WSL (irrelevant here). Collaborator AlbertHender has merge rights (merged PR #1).

## 3. DLNS Stats feature audit

Full audit with evidence URLs: [research/dlns-stats-audit.md](research/dlns-stats-audit.md); API research: [research/deadlock-api.md](research/deadlock-api.md) (source: 26 polite requests to dlns-stats.co.uk plus its MIT repo `Jonesyboy07/dlns-stats-site`; robots.txt disallows `/db/`, which we never called) [V].

**Who and how.** Run by one volunteer ("Jonesy"); match entry is manual ("We are looking for someone to help submit matches weekly!") [V]. Flask + SQLite + React. Data from deadlock-api plus Steam names, not credited on the site [V]. Code and API spec are MIT [V]. Friendly with but separate from the organizers [A].

**Pages** [V]: home, match list, match detail, week, players, player, player×hero, teams, team, heroes, hero, items, item, stats (overview / heroes / records / leaderboards), search, community, help, privacy, updates, interviews.

**Notable strengths** [V from source]: very deep match page (lane scoreboard, souls and damage graphs, builds, ability order, a map replay from position trails, event timeline, laning tab, bans, VODs); hero and item analytics (pick/ban/win, matchups, meta trend, pick-vs-win scatter); player profiles (teammates, opponents, tenure, personal bests); URL-persisted filters on `/stats`; spoiler-free mode.

**Notable weaknesses** [V]: duplicate team identities; inconsistent stage labels (`Finals`, `FINALS`, `EU - FINALS`…); thin match list (Week / Match / Winner, 20 per page, no sorting); placeholder tabs on the week page; no standings model; bans only for some games; no pick order; about 13 XHR calls per match page; EU/NA only (no APAC, so Shift #06 APAC matches are absent [V]); public data feed lags the site by about 7 weeks.

### Feature comparison matrix

Retain = match it; Improve = do it better; Expand = new; Defer = not in the hackathon build; N/A = data we can't get.

| Area | dlns-stats | Decision | Reason |
|---|---|---|---|
| Match list | Week/Match/Winner, paged, filters, no sort | **Improve** | Series score, date, event, region, stage, duration, patch, heroes; sortable, URL filters |
| Match scoreboard | Rich | **Retain** | Core |
| Souls / damage graphs | Yes | **Retain** (souls lead chart) | From stats snapshots |
| Objective timeline | Event feed | **Improve** | Typed timeline by lane, side, time, plus mid boss |
| Builds, ability order | Yes | **Defer** | Large surface, little broadcast value per hour spent |
| Map replay (position trails) | Yes | **Defer** | 700 KB per match of paths; high effort |
| Laning tab | Yes | **Defer** (lane soul diff at 12:00 kept as a stat) | |
| Bans, draft | Some games, hand-entered | **Retain** (from SLMN.GG drafts, decided 2026-12-19) | The API has no bans for tournament lobbies [V]; SLMN.GG drafts are fetched into a reviewed `drafts.csv` and used where picks match our match data |
| VOD links | Yes | **Retain** where the registry has them | `match_vod` present for 99 of 428 entries [V] |
| Week page | Results + placeholders | **Improve** → Event page | Standings, series, top performers |
| Standings | Missing | **Expand** | Per event and region |
| Head-to-head | Partial (hero matchups) | **Expand** | Teams and players |
| Series preview / broadcast kit | No | **Expand** | Hackathon aim |
| Players list | Games, record, win rate | **Improve** | Per-minute stats, thresholds, sortable |
| Player profile | Rich | **Retain core** (record, hero pool, teams, form, history) | Personal bests and teammates kept; death profile deferred |
| Player × hero | Yes | **Retain** (as a section of the player page) | |
| Teams list | Duplicated names | **Improve** | Identity resolution |
| Team profile | Roster, series, hero pool | **Improve** | Roster history, objective habits, side split |
| Heroes / hero | Pick/ban/win, matchups, trend | **Retain** pick/win, top players, trend; **defer** synergy/counter | Small samples; flagged |
| Items / item | Yes | **Defer** | |
| Stats leaderboards / records | Yes | **Retain** with thresholds | |
| Comparisons (player vs player) | No | **Expand** | |
| Global search | Yes | **Retain** | Client-side index |
| Metric glossary, sample sizes, coverage page | No | **Expand** | Trust |
| JSON exports | Private `/db/` API | **Expand** | Public, versioned, static |
| Spoiler-free mode | Yes | **Defer** | |
| Interviews, community, login | Yes | **Out of scope** | |

## 4. Deadlock API endpoint and data availability matrix

Spec: https://api.deadlock-api.com/openapi.json (UI at https://api.deadlock-api.com/docs) [V]. Note: `assets.deadlock-api.com` no longer resolves; assets moved to `api.deadlock-api.com/v1/assets/*` with images on `assets-bucket.deadlock-api.com` [V].

### Cross-cutting

| Topic | Finding |
|---|---|
| Auth | Optional `X-API-KEY`; only raises limits [V no-key works] |
| Match metadata limits | 100 req/10 s per IP from storage; **2 req/h per IP if it must fall back to Steam** [D] |
| Analytics / bulk limits | Shared budget, 26,000 MB/min and 65,000 MB/h compressed reads per IP; `ratelimit-*` headers [V] |
| Caching | Match metadata `max-age=604800`; analytics about 1 h [V] |
| CORS | `*` on API, image bucket, data lake [V] |
| Paging | `limit`/`start` or id/time windows; no cursors [D] |
| Pitfalls | Bulk and analytics endpoints default to `match_mode=ranked,unranked` (private lobbies return 404 or `[]` unless `match_mode=private_lobby`); `min_matches` defaults to 20 [V] |

### Endpoints we use

| Endpoint | Use | Status |
|---|---|---|
| `GET /v1/matches/{id}/metadata?disable_steam=true` | **Primary ingest**: full match (1.4 MB JSON, about 300 KB gzipped) | [V] works for private lobbies, including week 1 (2025-08-14) |
| `GET /v1/matches/metadata?match_ids=…&match_mode=private_lobby` | Cheap existence and summary check, up to 1000 ids per call | [V] 470 of the 472 unique dlns-stats ids returned (one id is listed twice in the source file) |
| `GET /v1/players/steam?account_ids=…` | Current Steam name and avatar, fallback display name | [V] |
| `GET /v1/assets/heroes`, `/items`, `/ranks` | Hero names and images, item names | [V] |
| `GET /v1/assets/steam-info/all`, `GET /v2/patches` | Map match time to game build and patch | [V] |
| Analytics (`hero-stats`, `scoreboards/players`, …) | **Not used for league stats**: they filter by id/time range, not an id list, and about 887 private lobbies happened on 2026-12-11 alone [V] | Cross-check only |

### Data availability (per match, from `/metadata`)

| Data | Available | Notes |
|---|---|---|
| Result, duration, start time, mode | Yes [V] | |
| Per-player K/D/A, net worth, last hits, denies, level, hero, lane, slot, team | Yes [V] | Top-level K/D/A can differ from the last snapshot (slot 12: 4 vs 6 deaths); **we use top-level**, which matches `death_details` [V] |
| Stats snapshots (souls by source, damage, healing, shots, …) | Yes [V] | At 180, 360, 540, 720, 900, then every 300 s, plus the end. **No 600 s sample**, so "at 10:00" stats are defined at 720 s (12:00) |
| Objectives with destroy and first-damage time | Yes [V] | `team` = side that **lost** it; `destroyed_time_s = 0` = never destroyed. The per-match endpoint gives **numeric** `team_objective_id` 0–15 (0 = `Core`, 1/3/4 = `Tier1Lane1/3/4`, …); the bulk endpoint gives names. We keep the raw id and map it through a tested enum built from the bulk names (§9). Objective lanes 1/3/4 are a different numbering from player `assigned_lane` 1/4/6; both map to one canonical lane (§9) |
| Objective damage | **Objective level only** [V] | `objectives[].player_damage` has no player id, so it is never attributed to players. Player snapshots carry `boss_damage`, which does not equal the objective totals (Team0 30,505 vs 39,995 in match 152324662) and is withheld until its meaning is validated |
| Mid boss (killer, claimer, time) | Yes [V] | |
| Deaths (time, killer slot, positions, respawn) | Yes [V] | |
| Item purchases and sells | Yes [V] | Deferred feature |
| Damage matrix | Yes [V] | Deferred feature |
| Position paths (1 s) | Yes [V] | Deferred feature |
| Pauses | Yes [V] | Shown on match page |
| **Player names** | **No** [V] | Curated handles + Steam fallback |
| **Team names, event, series, stage** | **No** [V] | Curated registry |
| **Patch / build** | **No** [V] | Derived from date |
| **Bans, pick order** | **No** from the API for our matches [V]; **yes** from SLMN.GG drafts (454 games) | Needs a demo in the API; `replay_salt` is null. SLMN.GG supplies bans and, for some games, pick order |
| **Rank** | **No** (private lobby) [V] | |

## 5. Proposed feature set, prioritized

P0 = needed for a submittable product; P1 = full dashboard; P2 = advanced; P3 = stretch.

| # | Feature | Priority |
|---|---|---|
| F1 | Match registry with automated discovery, validation, dedupe | P0 |
| F2 | Ingest, raw archive, normalized database, weekly incremental sync | P0 |
| F3 | Match list (sortable, URL filters) and match page (scoreboard, objectives, souls lead chart) | P0 |
| F4 | Players list and player page (record, per-minute stats, hero pool, teams, history) | P0 |
| F5 | Teams list and team page (record, roster history, series, hero pool) | P0 |
| F6 | Event pages with standings and series results | P0 |
| F7 | Home / overview (latest results, current event, top performers, coverage) | P0 |
| F8 | Metric glossary, coverage page, credits and disclaimers | P0 |
| F9 | Heroes list and hero page (pick and win rates with intervals, top players, trend) | P1 |
| F10 | Head-to-head (team vs team) and series preview (broadcast kit) | P1 |
| F11 | Leaderboards with thresholds, and records | P1 |
| F12 | Global search | P1 |
| F13 | Public JSON exports (versioned contract) | P1 |
| F14 | Objective and side analytics (first guardian, mid boss control, soul lead at 12:00, comebacks) | P1 |
| F15 | Player vs player comparison, percentiles | P2 |
| F16 | Team ratings (Elo) and rating history. Hidden on the site, code and export dormant (owner decision 2026-12-19, see review log) | P2 |
| F17 | Trends across patches and events (meta evolution) | P2 |
| F18 | Win-probability chart on match pages (design.md phase 2), key moments and the biggest-swing record. Built 2026-12-21 with the frozen research model v5 ([winprob.md](winprob.md)); comeback record and team comebacks and throws added 2026-12-21 (contract 1.7.0); top players of each key moment added 2026-12-21 (contract 1.8.0) | P3 (done) |
| F19 | Builds, map replay, item analytics, draft (if data appears) | Deferred |

## 6. MVP scope and subsequent enhancements

**MVP (target Dec 22, deployed):** F1–F8 on the historical baseline (407 weekly-league games with teams and sides; Open 1 games in player and hero stats only) plus every newer match we can source, in the visual system from §13.

**Then, in cut order from last to first:** F9 and F12 (Dec 23–24), F10, F11, F13, F14 (Dec 24–26), F15–F17 (Dec 26–27), F18 only if everything else is done.

**Cut order if behind** (first cut first): F18, F17, F16, F15, F14, F11, F10. Never cut F1, F2, F8, tests or the deployed site.

## 7. Recommended technology stack

The dataset is small: about 500 matches, about 6,000 player-match rows, about 600 players, 40–70 teams, 44 heroes. Matches never change after they finish. Traffic is a community site with spikes on event nights. That points to a **build-time pipeline and a static site**, not a server.

| Layer | Choice | Why | Rejected |
|---|---|---|---|
| Pipeline language | **Python 3.12+** (uv, ruff, mypy strict, pytest) | Matches existing repo and tools; strong data libraries | — |
| Storage | **DuckDB** file built from the raw archive; Parquet exports | Embedded, fast SQL, no service to run; same engine as the data lake | Postgres/Supabase: a server for 6k rows; ongoing cost and ops |
| Validation | **pydantic** models for API responses and registry rows | Fails loudly on schema drift | — |
| Stats | **DuckDB SQL produces additive facts** (counts and sums per player-match, team-match, hero-match); **final formulas (ratios, Wilson intervals, percentiles) live in one TypeScript `metrics` module** used both at build time and in the browser | Filtered views need recomputation in the browser; additive sums make that exact, and one formula module means one implementation (see "Filtering model" below) | Formulas in SQL *and* in the browser (two implementations that drift); DuckDB-WASM (several MB of JS for a few thousand rows) |
| Data contract | **JSON files + JSON Schema**, generated per page and entity | The site, bots and overlays read the same files | A REST server |
| Frontend | **Astro** (static output, TypeScript) with small **Svelte** islands for interactive tables, filters, charts, search, comparison | Pre-renders hundreds of entity pages from JSON at build time; ships JS only where interaction is needed; first-class TypeScript | Next.js/SvelteKit SPA (more JS, more moving parts); Jinja2 + hand-rolled JS (re-invents tables, routing, type safety) |
| Charts | **Observable Plot**, themed from the §13 tokens | Small, declarative, accessible SVG | Chart.js (canvas, harder to make accessible), D3 directly (more code) |
| Tables | Small in-house sortable/filterable table component (Svelte), URL-state helper | Few hundred rows: no virtualisation library needed | AG Grid (heavy, opinionated look) |
| Search | Prebuilt JSON index + **MiniSearch** in the browser | Under 1,000 entities | Algolia (external service) |
| Tests | pytest (pipeline), Vitest (components, URL state), **Playwright** (critical journeys, axe accessibility checks) | | |
| Hosting | **GitHub Pages**; Actions for CI, scheduled sync, deploy | Free, no server, Night Shift can fork it | Vercel/Netlify (fine, but another account) |

### Filtering model (decided in phase 1, before contracts freeze)

- **Scope dimensions are finite:** event, region, stage, patch, side, and "last N events". There is **no free date-range filter**, which keeps every scope expressible as a set of matches the browser already knows.
- **Exported facts:** `facts/player_match.json`, `facts/team_match.json` and `facts/hero_match.json` hold one row per entity per eligible match with only additive fields (games, wins, kills, deaths, assists, souls, damage, healing, duration_s, …) and the scope keys. About 6,000 player rows × ~20 numbers is roughly 300 KB gzipped [A, measured in phase 1]; each list page loads only the facts file it needs.
- **One formula implementation:** `site/src/lib/metrics.ts` turns filtered sums into every displayed number (ratios of sums, Wilson intervals, percentiles, thresholds). Astro pages call it at build time for the default scope; islands call it in the browser for other scopes.
- **Differential test:** a pytest + Vitest pair computes 20 representative scopes in DuckDB SQL (reference implementation, test-only) and in `metrics.ts` from the exported facts; any difference fails CI.
- Detail pages (match, series) are not filtered; entity pages (player, team, hero) offer the same finite scopes.

[A] Astro + Svelte is a judgement call; the deciding factors are static pre-rendering of entity pages and TypeScript in the browser layer. If the user prefers one language, Jinja2 + a few hundred lines of TypeScript is the fallback, at the cost of writing table and routing behaviour ourselves.

## 8. System architecture

```mermaid
flowchart LR
  subgraph Sources
    DS[dlns-stats repo<br/>data/matches.json MIT]
    WK[dlns-stats /week/N pages<br/>robots-allowed, low rate]
    ORG[Organizers / VODs<br/>manual entries]
    API[(deadlock-api<br/>/v1/matches/id/metadata)]
    AST[(deadlock-api assets,<br/>steam-info, patches)]
  end
  subgraph Pipeline [Python pipeline - GitHub Actions]
    DISC[discover: adapters → candidates.csv]
    REG[registry: matches.csv, teams.csv,<br/>players.csv, events.csv - reviewed in PRs]
    ING[ingest: fetch once, archive raw .json.gz]
    NORM[normalize + validate → DuckDB]
    STATS[stats SQL views]
    EXP[export JSON + JSON Schema]
  end
  subgraph Site [Astro static site]
    PAGES[pre-rendered pages]
    ISL[Svelte islands: tables, filters,<br/>charts, search, compare]
  end
  DS --> DISC
  WK --> DISC
  ORG --> REG
  DISC -->|PR for review| REG
  REG --> ING
  API --> ING
  AST --> NORM
  ING --> NORM --> STATS --> EXP --> PAGES
  EXP --> ISL
  PAGES --> GHP[GitHub Pages]
  EXP --> GHP
```

Ordinary navigation never calls deadlock-api: every page and JSON file is built ahead of time. Hero images are copied into the build at a pinned version rather than hot-linked [A: pending organizer answer on asset use, §18].

## 9. Database schema and entity relationships

Two layers: **curated** (committed CSV, human-reviewed) and **derived** (rebuilt from the raw archive every run).

```mermaid
erDiagram
  EVENT ||--o{ SERIES : contains
  EVENT ||--o{ GAME : "includes"
  SERIES |o--o{ GAME : "game 1..n (ungrouped games have none)"
  GAME |o--o| MATCH : "played as (nullable match_id)"
  TEAM ||--o{ TEAM_ALIAS : "known as"
  MATCH ||--|{ MATCH_SIDE : "two sides"
  TEAM ||--o{ MATCH_SIDE : plays
  MATCH ||--|{ PLAYER_MATCH : "12 rows"
  PLAYER ||--o{ PLAYER_MATCH : plays
  PLAYER ||--o{ PLAYER_ALIAS : "known as"
  HERO ||--o{ PLAYER_MATCH : picked
  PLAYER_MATCH ||--o{ SNAPSHOT : "every 3-5 min"
  PLAYER_MATCH ||--o{ DEATH : dies
  MATCH ||--o{ OBJECTIVE : "26 rows"
  MATCH ||--o{ MID_BOSS : kills
  MATCH ||--o{ PAUSE : pauses
  PATCH ||--o{ MATCH : "played on"
```

Curated tables (`data/nightshift/*.csv`):

| Table | Key | Columns |
|---|---|---|
| `events` | `event_id` | name, kind (`week`, `shift`, `open`, …), region list, start/end date |
| `series` | `series_id` | event_id, region, stage (normalized enum), team_a, team_b, format (bo1/bo3/bo5 or unknown), **status** (`scheduled`, `in_progress`, `completed`, `unresolved`), **awarded_winner** (nullable; set only from an official source, e.g. forfeits), vod |
| `games` | `game_key`: `<series_id>-g<n>` for grouped games; `<event_id>-m<match_id>` for **ungrouped** games. Opaque once assigned: it never changes, even if the game is later attached to a series | event_id (required), **series_id (nullable: ungrouped games such as the 49 unique flat Open 1 qualifier records, e.g. 85619599 [V])**, game number (nullable when ungrouped), **match_id (nullable)**, amber_team, sapphire_team (nullable until resolved), **status** (see below), source, source_ref (feed path or URL), vod |
| `objective_kinds` | raw `team_objective_id` | name (`Tier1Lane1`, `Core`, …), kind (`guardian`, `walker`, `base_guardian`, `shrine`, `patron_phase`, `patron`), objective lane (1/3/4 or null); built from bulk-endpoint names on fixture matches and tested; an unknown id fails normalization loudly |

**Game status** separates structural facts from API enrichment, so one missing match never blocks a batch:

| Status | Meaning | Counts in |
|---|---|---|
| `pending_api` | Tournament game with a match_id not yet served by the API (or the fetch failed) | Coverage only; first attempt on the merge that adds it, then retried by the weekly `sync` when due (§10) |
| `eligible` | Archived, 12 players, Normal private lobby, teams and sides resolved | All stats |
| `eligible_no_sides` | Archived and valid, but teams or sides unknown (e.g. Open 1 qualifiers) | Player and hero stats; **not** team, standings, head-to-head or side stats |
| `forfeit` | Administrative result, no match_id | Series result only (through `awarded_winner`) |
| `unavailable` | Played but no data obtainable (source flag or permanent API absence) | Coverage only |
| `rejected` | Fails checks (wrong mode, not 12 players, duplicate) | Nothing; kept with the reason |
| `teams` | `team_id` (slug) | display name |
| `team_aliases` | (alias, valid_from, valid_to) | team_id; normalized case-insensitive lookup; date-bounded renames (Melee Creeps → Cloud9 at week 64 [V]) |
| `players` | `account_id` | handle (curated display name) |
| `patches` | `patch_id` | label, **effective_utc** (timestamp, not a date), provenance (build id from `/v1/assets/steam-info/all`, patch-note link), is_gameplay (bool) |

Derived tables (DuckDB): `match` (start_time, duration_s, winning_side, patch_id, has_pauses), `match_side` (match_id, side, team_id), `player_match` (match_id, account_id, side, team_id, hero_id, lane, k, d, a, net_worth, last_hits, denies, level, damage, healing, abandoned_s; no objective damage, see §4), `snapshot` (match_id, account_id, t_s, net_worth, kills, deaths, boss_damage, …), `objective` (match_id, raw_objective_id, kind, objective_lane, lost_by_side, taken_by_side, destroyed_s nullable (raw 0 → NULL), first_damage_s, player_damage at objective grain), `mid_boss` (match_id, claimed_by_side, killed_by_side, t_s), `death`, `pause`, `hero`, plus `roster_spell` (team_id, account_id, first_match, last_match, games) derived from appearances.

**Canonical lanes.** Every lane is stored as `left`, `center` or `right` as seen on the broadcast minimap (amber at the bottom), alongside both raw values:

| Canonical | Objective lane (raw) | Player lane |
|---|---|---|
| left | 1 [V] | observed |
| center | 3 [V] | observed |
| right | 4 [V] | observed |

**Player lanes are observed, not translated** (resolved in phase 1, evidence in [research/lane-mapping.md](research/lane-mapping.md)). The raw `assigned_lane` (1/4/6) does not say where a player laned: in three matches every value covered all three lanes, even within one team [V]. Instead, a player's lane is the lane they spent most of game time 60–300 s in, from `match_paths` positions. It was clear-cut for all 36 player-matches checked, and every team split 2/2/2 [V]. The lane is `NULL` when no lane holds at least 60% of that window or paths are missing. `assigned_lane` is stored for reference only. Lane statistics are enabled on the observed lane; phase 2 reports the share of `NULL` lanes across the full dataset as a check that the method holds beyond three matches.

Stable identifiers: `match_id` and `account_id` from the API; `hero_id` from the API; `team_id`, `event_id`, `series_id`, `game_key` are our slugs and never reused. Placeholder ids in the source (negative numbers) are never stored as `match_id`; they map to a `game_key` with `match_id = NULL`.

## 10. Data ingestion and synchronization strategy

```mermaid
sequenceDiagram
  participant Cron as Weekly Action (Thu 06:00 UTC) or manual
  participant Disc as discover
  participant Repo as Git (registry CSVs)
  participant Ing as ingest
  participant API as deadlock-api
  participant Arc as Raw archive (release assets)
  Cron->>Disc: run adapters
  Disc->>Repo: open PR "N new candidate matches" (diff of candidates)
  Note over Repo: a person reviews teams and stages, merges
  Repo->>Ing: merge to main that changes data/nightshift/ → sync --new-only
  Note over Ing: code-only merges and PR CI run build (offline) instead
  Ing->>Arc: which match_ids are already archived?
  Ing->>API: GET metadata for never-attempted ids (--new-only) or due retries (weekly sync); disable_steam=true, ≤5 req/s, backoff
  API-->>Ing: JSON
  Ing->>Arc: upload <match_id>.json.gz (immutable)
  Ing->>Ing: validate, normalize, build DuckDB, stats, JSON, site
  Ing->>Ing: deploy to Pages; write coverage report
```

- **Discovery adapters** (each a small, tested module producing the same `Candidate` record):
  1. `dlns_repo`: reads `data/matches.json` from the MIT repo at a pinned commit. The feed has **two record shapes** [V]: nested (`games[].matches[]` with `team_a_side`, all 408 weekly entries) and flat (a game carrying `match_id` directly, 50 of the 65 Open 1 entries, no teams or sides). Both are parsed; flat records become `eligible_no_sides` candidates. `team_a_side` 0/1 maps to amber/sapphire. Negative placeholder ids become `forfeit` or `unavailable` games without a match_id; placeholders without a flag (two in week 46 [V]) become `unavailable` with a note for review. The pin is advanced by a weekly PR showing the upstream diff, never silently. Credit in README and on the site.
  2. `dlns_week_pages`: reads `/week/{n}` HTML (robots allows it; `/db/` is never called). Each run **reconciles a rolling window** of the last four weeks plus every event with an unresolved or in-progress series, so games added late to an existing week are picked up, and metadata corrections show as diffs. At most one page per second, a descriptive User-Agent without personal data. Use cleared by the project owner (2026-12-16).
  3. `manual`: rows typed from organizers or VODs (our two Shift #06 APAC matches).
- **Deduplication:** `match_id` (when present) and `game_key` are both unique across all adapters; an identical candidate already in the registry is skipped; a conflicting one (different teams or side for the same id) goes into the PR as a visible change for review, never applied silently. Known case: match 85822371 appears in both feed shapes [V] and must collapse to one game.
- **Two-stage validation:**
  - *Structural* (CI on every registry PR, offline): keys unique; ungrouped games need `event_id`, `source` and `source_ref` and may have no teams (they can only be `pending_api`, `eligible_no_sides`, `unavailable` or `rejected`); attaching an ungrouped game to a series later is a reviewed edit that sets `series_id`, game number and teams on the same `game_key`, never a new row (fixture: 85619599); teams resolve through date-bounded aliases, game numbers are unique within a series (gaps are **allowed** and keep the source numbering: the Open 1 "On Stream" series Lowkey W vs Floormen has only Game 3, match 85835174 [V]; it is a regression fixture, and gaps appear as diagnostics in the coverage report and make the series `unresolved` unless an official result exists), statuses are legal, required fields per status present. A game whose match_id the API doesn't serve yet still merges, as `pending_api`.
  - *Enrichment* (on ingest): the match must be a 12-player Normal private lobby; sides must agree with the roster's previous appearances (a swap is flagged, not auto-fixed). Passing promotes `pending_api` → `eligible`/`eligible_no_sides`; failing marks `rejected` with the reason. One bad game never blocks the rest of a batch.
- **Two modes, one trigger table** (this is authoritative; the diagram above follows it):

| Trigger | Mode | Network |
|---|---|---|
| PR CI (any change) | `build` | None |
| Merge to `main` changing only code or docs | `build` + deploy | None |
| Merge to `main` changing `data/nightshift/` | `sync --new-only` (first attempt for games never attempted), then `build` + deploy | Only newly added games |
| Weekly schedule (Thu 06:00 UTC) or manual dispatch | `sync` (all games whose retry is due), then `build` + deploy | Due retries only |

  `build` is a pure function of (registry, archive, fetch state, code version). Newly approved games are enriched within minutes of the merge, not a week later.
- **Idempotent ingest:** an archived match is never fetched again; a pending game is attempted at most once per ISO week; writes go to a temporary file, then rename.
- **Fetch state** (`data/nightshift/fetch_state.csv`, committed by the sync job's PR): `game_key`, `attempts`, `consecutive_failed_weeks`, `last_attempt_week` (ISO week), `next_retry_utc`, `last_error`. After four consecutive failed weeks a game moves to `unavailable` with the error kept; a later manual reset puts it back to `pending_api`. Tests: two runs in the same week (one attempt), four failed weeks (becomes unavailable), recovery on week three (eligible).
- **Recoverable:** a failed fetch leaves the game as `pending_api` in the committed registry (so it persists independently of any fetch) and it is retried next run; `disable_steam=true` makes a not-yet-stored match fail fast instead of eating the 2 req/h Steam budget.
- **Observable:** each run writes `coverage.json` (matches listed, archived, pending, failed with reason) shown on the coverage page and as an Actions job summary; the job fails if any previously archived match is missing.
- **Raw archive:** about 470 × 300 KB ≈ 140 MB gzipped [V sizes]. Stored as GitHub Release assets (one immutable file per match, or one tarball per backfill batch), cached in Actions between runs. Not committed to git history.
- **Historical backfill:** one run over the ~470 known ids at ≤5 req/s takes under 2 minutes of API time. Two known ids are absent from the API today (51316473 weekly, 85629356 Open 1 [V]); they start as `pending_api` and follow the fetch-state rules above.
- **Freshness risk:** a match not yet in deadlock-api's storage can only come through the Steam fallback (2 req/h) [D]. Weekly runs soon after events keep this rare; failures stay pending, never silently dropped.

## 11. Statistical definitions and calculation methodology

Additive facts come from `src/dlns/stats/*.sql`; every final formula below lives once in `site/src/lib/metrics.ts` (see "Filtering model", §7) with a matching glossary entry. The sample size is shown once per table or section, and beside a number only when it differs (owner, 2026-12-21). Team, standings, head-to-head and side metrics use only `eligible` games; player and hero metrics also use `eligible_no_sides`.

| Metric | Definition |
|---|---|
| Games, wins, win rate | Count of played matches; `wins / games`; **Wilson 95% interval** shown on Compare, head-to-head and trend charts |
| Series result | `awarded_winner` if set (official, e.g. forfeit); else inferred **only** when the series is `completed` and a team reached the format's win condition (2 in a bo3, 3 in a bo5) from eligible games; otherwise the series is `unresolved` and excluded from series records, standings and head-to-head. Tested cases: forfeit, partial series, missing deciding game, unknown format |
| KDA | `(kills + assists) / max(1, deaths)` per game; aggregated as `(Σk + Σa) / max(1, Σd)` |
| Per-minute rates | `Σ stat / (Σ duration_s / 60)` (ratio of sums, not mean of ratios) |
| Souls | Top-level `net_worth`; souls/min as above |
| Damage, healing | Last stats snapshot `player_damage`, `player_healing`; [A] confirm against dlns-stats on 3 matches |
| Objective damage | **Team level only**: Σ `objectives[].player_damage` of objectives the team attacked. No per-player objective damage until `boss_damage` semantics are validated (§4) |
| Soul lead at 12:00 | Team Σ`net_worth` difference at the 720 s snapshot (no 600 s snapshot exists [V]) |
| First guardian | `taken_by_side` of the destroyed objective of kind `guardian` with the smallest non-null `destroyed_s` (raw `destroyed_time_s = 0` means not destroyed and is excluded); undecided if both sides took one in that same second. Regression fixture: match 152324662, Team0 took the first guardian at 442 s [V] |
| Mid boss control | Share of mid boss claims by a team, over matches where any mid boss was claimed |
| Comeback win | Win by a team behind by ≥ X souls at any snapshot; X = 10% of combined team souls at that snapshot [A, tune]. Rate = comeback wins ÷ wins where the snapshots can tell |
| Side win rate | Amber (Team0) vs Sapphire (Team1) wins, with interval |
| Pick rate (hero) | No side filter: eligible matches with the hero on either side ÷ eligible matches in scope. Side filter (amber or sapphire): eligible matches with the hero **on that side** ÷ eligible matches in scope; `eligible_no_sides` games are excluded from both numerator and denominator when a side filter is set. Both cases are in the differential tests (fixture: match 152324662, hero 25 is amber-only and hero 67 is sapphire-only) |
| Hero win rate | Wins ÷ picks, with interval; heroes under 10 picks carry `low_sample` in the exports (no marker on the site) |
| Ban rate | Bans ÷ drafted matches in scope (SLMN.GG drafts, contract 1.4.0); unavailable (`no_draft`) when no match in scope is drafted; a ban counts for the side that made it. See `docs/metrics.md` |
| Percentile | Rank among players with ≥ 10 games in scope (threshold user-adjustable on leaderboards) |
| Elo (P2) | Team rating, start 1500, K = 32 per game, no margin; documented as illustrative, not predictive. Hidden on the site, dormant (owner decision 2026-12-19, see review log) |
| Patch of a match | Latest gameplay patch with `effective_utc ≤ start_time` (compared as UTC timestamps, so same-day boundaries resolve; `steam-info` build times carry no zone and are US Pacific, checked against big-day and news timestamps: build 6913 went live 2026-12-12 04:14 UTC, about 18 h after match 152324662 [V], see `docs/build.md`). Effective times come from build history (`steam-info/all`), not news `pub_date`, which can lag by weeks (`06-30-2026 Update` published 2026-07-28 [V]). Matches before the first covered patch get `patch = unknown`. Boundary tests just before and after an update |

Missing values: a stat absent from a match is `NULL`, excluded from both numerator and denominator, and the denominator shown is the number of matches that had it. Abandoned players (`abandon_match_time_s > 0`) are kept in results and excluded from per-minute averages for that match.

Validation: every metric gets a fixture test with hand-computed values; ten representative matches are cross-checked against dlns-stats match pages (K/D/A, souls, damage, duration, winner) and the API's analytics endpoints with tight id windows.

## 12. Site map and page-level wireframes

Wireframes below list **content and order only**. Visual layout, styling, typography and colour are designed by the user (see §13).

```mermaid
flowchart TD
  H[Home] --> ML[Matches] --> M[Match]
  H --> EV[Events] --> E[Event: standings, series]
  E --> S[Series preview / result]
  S --> M
  H --> PL[Players] --> P[Player]
  H --> TL[Teams] --> T[Team]
  T --> HH[Head-to-head]
  H --> HL[Heroes] --> HE[Hero]
  H --> LB[Leaderboards & records]
  P --> CMP[Compare players]
  M --> P
  M --> T
  M --> HE
  P --> HE
  H --> G[Glossary / Coverage / About]
```

Every page has: global search, breadcrumb, scope filters (event, region, stage, patch, side, last N events; the finite set from §7) stored in the URL, and a sample-size line.

- **Home**: latest event (each region's MVP and the most picked heroes; the results follow below) → latest series results → current event standings → top performers (last event) → hero pick leaders → coverage line (eligible games, events covered, pending count).
- **Matches**: filter bar (event, region, stage, team, player, hero, patch, last N events) → sortable table (date, event, stage, series score, teams, winner, duration, patch) → pagination.
- **Match**: header (event, stage, series, game, date, duration, patch, VOD) → series strip (other games) → scoreboard per side (player, hero, K/D/A, souls, souls/min, damage, healing, last hits/denies, level) → soul lead chart with objective markers → objective timeline by lane → mid boss → pauses.
- **Event**: recap (each region's winner and MVP, biggest comeback, best single games; owner 2026-12-22) → standings per region (series W–L, game W–L, game diff) → series list with scores → top performers → hero picks.
- **Series preview / result**: teams header → games as overview cards, each opening its match page → roster with each player's hero pool and per-minute stats → head-to-head history (the latest 3 earlier series, the rest on the head-to-head page; order: owner, 2026-12-22).
- **Players**: threshold control → sortable table (handle, current team, games, win rate ± interval, KDA, souls/min, damage/min).
- **Player**: header (handle, current team, teams history) → record and averages → teams → hero pool table → match history (sortable, filterable) → form chart by event → by patch (latest 5, newest first) → teammates.
- **Teams / Team**: record, current roster → match history (the last 5 series, all behind "Show all"; the only list of series here, and not on series pages: owner, 2026-12-22) → hero pool → by patch → objective habits (first guardian %, mid boss control %, soul lead at 12:00) → comebacks → bans → roster history → head-to-head links.
- **Head-to-head**: series history, game record, stat comparison table.
- **Heroes / Hero**: pick rate, win rate ± interval, trend by patch, top players (threshold), matches.
- **Leaderboards & records**: one Statistic menu (player leaderboards and single-game records) with one table under it; average vs total and threshold where they apply; no Games board. The page is titled Records, like its nav link.
- **Compare**: two players (or teams) side by side, shared-scope filters, percentile bars.
- **Glossary / Coverage / About**: every metric's formula; coverage table per event; credits (deadlock-api, dlns-stats data), Valve disclaimer.

## 13. UI/UX design direction

**Decision (project owner, 2026-12-16): AI is used for the UI as well as the code.** Claude designs and builds the interface: visual system, components, pages, charts. This overrides the earlier split in design.md and draft v1 of this plan. The published rule still reads "any (suspected) use of AI for assets, UI, art, etc. will lead to disqualification" [V, hackathon.dlns.gg], so the owner keeps the organizers' permission on record (see §18). No AI-generated *images* (logos, illustrations, hero art) are used: imagery is limited to official game assets from deadlock-api and text.

### Visual system: "the Patron's hall"

**Mood reference** (owner, 2026-12-16): the Archmother in her hall. A dark, cool stone interior with a tall robed figure in pale spectral teal, a beam of icy light falling from above onto a glowing ring of runes on the floor. We take three things from it: **cool slate darkness**, **spectral light as the only bright thing on screen**, and **thin architectural linework**. The image itself is Valve art and is **not** used on the site; everything below is made with CSS.

**Team neutrality.** The Archmother is the Sapphire side's patron. So the spectral teal accent is kept clearly distinct from the sapphire side colour (contrast between them 2.1:1, different hue). Amber (warm gold) is the only warm hue on the page, so both sides stand out equally against the cool theme. Side colours are always used symmetrically.

**Tokens** (all text pairs verified for WCAG AA against every surface they appear on, 2026-12-16; a CI test keeps it that way):

| Token | Value | Role | Contrast |
|---|---|---|---|
| `--bg` | `#070b10` | Hall darkness (page) | — |
| `--surface-1` | `#111d28` | Stone: cards, tables | — |
| `--surface-2` | `#182a38` | Raised: table header, hovered row | — |
| `--surface-3` | `#21384b` | Popover, tooltip, menus | — |
| `--border` | `#30495c` | Hairline ribs (decorative) | — |
| `--border-strong` | `#6f93ab` | Input and control outlines | ≥ 3.2:1 on every surface (UI ≥ 3:1) |
| `--text` | `#f3f8fb` | Ice-white text | ≥ 11.5:1 |
| `--text-muted` | `#a8bccb` | Labels, secondary | ≥ 5.4:1 |
| `--accent` | `#5ef2ea` | Spectral teal: links, focus, selection, active tab | ≥ 9.1:1 |
| `--glow` | `rgb(94 242 234 / 0.45)` | Focus and active-state glow | — |
| `--wash-teal` / `--wash-violet` | `rgb(94 242 234 / 0.10)` / `rgb(120 90 220 / 0.12)` | Fixed page-background wash, top-left and top-right (decorative, never text) | — |
| `--depth` / `--th-tint` | card shadow / teal table-header gradient | Soft depth under cards and tables; teal-tinted header fill (decorative) | — |
| `--amber` | `#f29a3a` | Amber side (Hidden King) | ≥ 6.1:1 |
| `--sapphire` | `#7aa2ff` | Sapphire side (Archmother) | ≥ 5.1:1 |
| `--positive` / `--negative` | `#5ad19a` / `#ff7b7b` | Gains and losses (always with a sign or arrow) | ≥ 7.1 / ≥ 4.9:1 |
| `--win` / `--loss` | `var(--positive)` / `var(--negative)` | Results: winner green, loser red on result cards, match tables, scoreboards, W/L columns (Win/Awarded tag, bold winner and "won"/"lost" text always stay) | ≥ 7.1 / ≥ 4.9:1 |
| `--win-tint` / `--loss-tint` | `rgb(90 209 154 / 0.16)` / `rgb(255 107 107 / 0.12)` | Decorative result washes (never text) | — |
| `--warning` | `#e9d66b` | Partial-data notes (always with text) | ≥ 9.2:1 |

**Hero colour** (owner decision, 2026-12-19). Each hero's colour comes from the official deadlock-api data (`art.accent` in the hero page JSON). It is used only as a fill: portrait rings, table bars and card top edges. It is never text and never stands for the amber/sapphire sides. Dark colours are lifted (HSL lightness, same hue) to at least 3:1 against `--surface-1`. When a hero has no colour, the ring uses `--border-strong` and bars and edges use `--accent`. Related non-colour tokens: `--portrait-size` 32 px (tables), `--portrait-lg` 40 px (Heroes list, home panel), `--hero-fallback` (`--border-strong`), `--bar-height` 3 px, `--bar-opacity` 0.7.

**Visual refresh** (owner decisions, 2026-12-19). Page headers are compact (one row at desktop) and show the page's art dimmed to at most 16 % strength where it has any (hero, event, team); pages without art keep the beam. From 1024 px a header with a hero also shows that hero's card art (head and shoulders, decorative, hidden on narrower screens) at the right, in the zone the text never reaches, its left edge faded into the background. Tables show a thin magnitude bar under chosen numbers, scaled to the maximum of all rows before filtering; bars are `aria-hidden` and the number is always shown. Portraits are 32 px in tables and 40 px on the heroes list and the home panel, with a 2 px ring in the hero colour; rows grow to 40 px only in tables that show portraits (48 px on the heroes list), others keep `--row-height`. A team column that mixes teams with and without a logo reserves the 24 px logo slot in every row. The home page shows a "latest event" panel (leader, final, most picked heroes). Team pages lead with the current roster as player cards scoped to that team. The rating system is hidden from the site (no page, nav item, search entry, column or glossary mention); its code, export and contract stay, dormant.

**Signature details** (CSS only, used sparingly):

- **The beam.** Page headers carry a soft, narrow radial gradient of `--accent` at about 6% opacity falling from the top centre, like the light shaft in the hall. One per page, never behind data.
- **The rune ring.** A thin circular frame with tick marks (`conic-gradient` + border) used in exactly three places: the loading indicator (slow rotation, static under reduced motion), the headline counters on the home page, and the win-probability gauge if F18 ships.
- **Lit edges.** Cards are flat `--surface-1` with a 1 px `--border` and a 1 px lighter top edge (`inset 0 1px 0 rgb(255 255 255 / 0.04)`), like stone edges catching light from above. No drop shadows.
- **Spectral glow** marks interaction only: the focus ring (2 px `--accent` + 8 px `--glow`), the active tab underline and the selected row. A static page has no glow, so the glow always means "you are here".

**Typography.** Page titles and section headings use **Cinzel** (OFL, self-hosted), a carved, inscription-style capital face that echoes the hall's stonework. It's used only at 20 px and above, with letter-spacing +0.04em. Everything else uses **Inter** (OFL) with `tabular-nums` on all numbers. 6-step type scale (12 / 14 / 16 / 20 / 28 / 40 px); data pages use 14 px body text for density. **Brand (2026-12-20):** the top-bar title is Cinzel 900 at 1.6rem (1.25rem below 640 px), +0.06em tracking, with "Stats" in `--accent` at 800, beside a 32 px crescent mark in a 2 px `--accent` ring with a `--glow` halo; the home h1 is Cinzel 900. Small moon-phase icons are not used anywhere; the moon appears only in the header art (Moon over the city) and the logo.

**Data colours.** Side comparisons use amber and sapphire. Magnitude uses a single teal ramp from `--surface-2` to `--accent`. Leads use a diverging sapphire ↔ neutral ↔ amber ramp. At most 6 categorical colours, and colour is never the only carrier of meaning.

**Unchanged from the base spec:** dark only (no light theme); compact tables (~36 px rows) on a 4 px spacing grid; max content width ~1280 px; a 12-column grid that collapses to 1 column under 640 px; sticky first column on wide tables.

**Navigation** (owner decision, 2026-12-20). The main nav has eight links: Matches, Events, Players, Teams, Heroes, Records, Compare and About the data. "About the data" groups the glossary (titled "How it's counted"), coverage and data pages, which keep their own URLs and share a tab strip of real links (`AboutTabs`) with the current page marked; the nav link is active on all three.

**Finding your way** (owner, 2026-12-22: "easy to navigate"). Team, player, hero, event, series and match pages carry an "On this page" bar (`SectionNav`): anchor links to every section in page order, sticky under the site header, the section being read underlined in `--accent`. Every link brings its section to the top of the screen (sections side by side share one view): short sections don't go last, and the last one has room to reach the bar. Phones show the whole main nav on wrapped rows. A page's main list (Matches, Events, Players, Teams, Heroes, Records) has no scroll box: it scrolls with the page and, from 1280 px, its column headings stay under the site header (`DataTable` `withPage`). Dates read "18 Dec 2026" everywhere; a game without a league stage shows no "Other".

**Components** (built once, reused everywhere): app shell (top navigation and global search); data table (sort, filter, paginate, sticky header); stat tile (value, unit, sample size, interval); entity chip (32 px official hero portrait + name; team as a text badge); entity links (player and team names) keep the text colour with a faint accent underline at rest and turn teal with a full underline on hover and focus; side-coloured scoreboard; URL-bound filter bar; tabs; tooltip; chart frame (title, legend, "show as table" toggle); empty, loading, error and partial-data states. **Region chips and grand finals** (owner, 2026-12-20): a region chip (bordered `--surface-3` box, `--border-strong` edge, bold `--text`) prefixes event names in the events table and the event header, and starts each series card's meta line; a region's grand final (stage `finals`) gets a `--warning` (gold) card border and glow, keeping the win/loss inset edges, with a "★ Grand final" badge (`--bg` text on `--warning`, the star `aria-hidden`); in the matches table the Stage cell shows "★ Final" and the row's first cell a 3 px gold edge. Stage `other` (weeks without stage data) is never highlighted.

**Hero imagery.** Small official hero portraits from deadlock-api assets, copied into the build at a pinned version, with a text-only fallback. Hero pages add a banner with the official card art and the name over the hero's dimmed background, with no stats in it (owner, 2026-12-18). The pinned copies live in `data/assets/heroes/` (`tools/refresh_assets.py hero-images`) and reach the site through the export (`docs/schema.md`, "Hero art"). No AI-generated images anywhere.

**Motion.** 120–200 ms ease-out on hover, tab and filter changes; the beam and glow fade in over 200 ms; nothing decorative loops except the loading ring; everything stops under `prefers-reduced-motion`.

**Responsive.** Desktop first (analysts, casters). Tablets keep full tables with horizontal scroll. Phones show prioritised columns with a "more columns" toggle.

### Interaction principles

Every entity name is a link; filters persist in the URL and survive reload and sharing; tables sort on header click with keyboard support and `aria-sort`; numbers carry units; each fact shows once: the sample size sits in the games column or the section line, intervals only on Compare, head-to-head and trend charts, and no low-sample markers (owner, 2026-12-21); charts have text alternatives (the table toggle); focus is always visible; keyboard-only use is a tested journey (§17).

### Design process

Phase 1 produces the token file and a component gallery page (`/dev/components`, excluded from the sitemap) rendered from fixture data, so every component and state can be reviewed in one place before pages are built. Codex reviews accessibility and consistency issues at the phase 3 checkpoint; visual taste is the owner's call.

## 14. Agent responsibilities and coordination

The brief's seven-agent swarm is more than a two-week, one-person project needs; each extra agent costs tokens and loses detail at hand-offs. Proposed:

| Agent | When | Owns | Interface it must respect |
|---|---|---|---|
| Claude (lead) | Throughout | Plan, contracts, integration, reviews, merges into the working branch | — |
| Research agent | Phase 0 (done) | DLNS Stats audit, API matrix | — |
| Data agent | Phase 2 | `src/dlns/registry`, `src/dlns/discover`, `src/dlns/ingest` | Registry CSV schema, raw archive layout, pydantic models |
| Analytics agent | Phase 2–4 | `src/dlns/stats` SQL and its fixture tests | DuckDB schema (§9), metric table (§11) |
| Frontend agent | Phase 3–5 | `site/` components and pages | JSON contract schemas in `contracts/`, tokens and component gallery |
| Headless-logic agent | Phase 2–3 | `site/src/lib/` (metrics, URL state, search, table logic), no markup | Contracts; differential tests |
| QA agent | End of phases 3, 4, 6 | Playwright journeys, axe checks, cross-check script vs dlns-stats | Built site, contracts |
| UI/UX agent | Phase 1 and 3 | Design tokens, component specs and gallery, accessibility review of each page template | §13 visual system; WCAG AA |

Coordination rules: contracts (`contracts/*.schema.json`, `docs/schema.md`) are written and reviewed **before** parallel work; each agent works in its own git worktree and branch, touching only its directories; Claude merges and runs the full check suite after each hand-off. Parallel agents run only where work is independent (data and frontend can run in parallel once contracts and fixture JSON exist).

## 15. Claude–Codex feedback loop

Codex is installed (codex-cli 0.177.4, authenticated) [V]. Codex never edits code: it runs with `--sandbox read-only`.

- **Plan and architecture reviews:** `codex exec -s read-only -C <repo> -o docs/reviews/<phase>-<n>.md "<review prompt>"`, with the prompt carrying the P0/P1/P2 rubric from the brief and the rule "report only medium or higher; otherwise reply exactly: No medium-or-higher priority issues found."
- **Code reviews per phase:** `codex review --base main` with the same rubric as custom instructions, on the phase branch before its PR.
- **Loop:** Claude evaluates each finding (confirm / dispute with evidence), fixes confirmed ones with a regression test, reruns checks, then asks Codex to re-review with the previous findings attached. At most three rounds per disagreement; then it goes to the user with evidence.
- **Review log:** `docs/review-log.md`, one row per finding: id, phase, severity, summary, decision (fixed / disputed / accepted risk), commit, verified-by-Codex (yes/no).

```mermaid
flowchart LR
  S[Scope + acceptance criteria] --> W[Agents implement]
  W --> I[Claude integrates, runs checks]
  I --> R[Codex review, read-only]
  R --> D{Medium+ findings?}
  D -- yes --> E[Claude evaluates, fixes, adds tests] --> R
  D -- no --> P[PR to main, user merges]
```

## 16. Phased roadmap and dependencies

| Phase | Dates | Deliverables | Depends on |
|---|---|---|---|
| 0 Discovery | Dec 15–16 (done) | This plan, audit, API matrix, availability check | — |
| 1 Architecture | Dec 16–17 | Scaffold (uv, ruff, mypy, pytest, Astro, Vitest, Playwright, CI); `contracts/` JSON Schemas; `docs/schema.md`; registry CSV formats; fixture matches (2–3 trimmed real matches); Codex architecture review | Plan approved |
| 2 Data foundation | Dec 17–19 | Discovery adapters, registry import of dlns-stats data with team normalization, validation, ingest + archive, DuckDB build, core stats SQL with tests, coverage report | Phase 1 |
| 3 Core dashboard | Dec 19–22 | Site shell, home, matches, match, players, player, teams, team, events, glossary, coverage; URL filters; deploy to Pages; scheduled sync. | Phase 2 contracts; fixture JSON; tokens and component gallery from phase 1 |
| 4 Entity analytics | Dec 23–25 | Heroes, hero, leaderboards, records, search, head-to-head, series preview, JSON exports | Phase 3 |
| 5 Advanced | Dec 26–27 | Comparisons, percentiles, Elo (later hidden, dormant: owner decision 2026-12-19, see review log), trends; (stretch) win-probability chart | Phase 4 |
| 6 Production readiness | Dec 28–29 | Full Playwright and axe pass, stats cross-check, performance budget, docs, final Codex review (no demo video: the live link is the submission, owner 2026-12-18) | All |
| Submit | Dec 30 | Form submission | User |

User tracks in parallel: keep the organizers' UI permission and Jonesy's data permission on record (Dec 16); ask organizers for weeks 60+ and Shift match IDs; review the component gallery (Dec 18) and each deployed phase.

## 17. Testing and quality assurance

- **Unit (pytest):** registry parsing and validation, team alias resolution with date bounds, each discovery adapter on saved fixtures, ingest normalization on trimmed real matches, every stat on hand-computed fixtures. No network in unit tests.
- **Contract tests:** every exported JSON validates against its schema; the frontend's TypeScript types are generated from the same schemas.
- **Integration:** an end-to-end pipeline run on fixtures (registry → archive → DuckDB → JSON) in CI.
- **Statistical cross-check:** script compares ten real matches with dlns-stats and the API's analytics (tight id window + roster filter); differences must be explained in the log.
- **Frontend:** Vitest for table sorting, filter/URL state, search. Playwright journeys are added in the phase that delivers their pages, and each phase must pass the **cumulative** suite for what it delivered:

| Journey | Phase |
|---|---|
| J1 home → match → player → team | 3 |
| J2 matches filtered by team and event via URL, reload keeps filters | 3 |
| J3 empty state for a filter with no results; a small scope shows its count | 3 |
| J4 event page standings → series → match | 3 |
| J5 search finds a player alias, a team alias and a match id | 4 |
| J6 match → hero page → top player | 4 |
| J7 series preview from an event page | 4 |
| J8 compare two players, URL shared and reloaded | 5 |
- **Accessibility:** axe-core in Playwright on every page template; keyboard-only journey.
- **Performance:** Lighthouse CI budget on three templates (home, match, player): JS ≤ 100 KB gzipped per page, LCP ≤ 2.5 s on mobile emulation.
- **Static checks:** ruff, mypy `--strict` on `src/`, `tsc --noEmit`, `astro check`, eslint.

## 18. Risks, assumptions and mitigations

| Risk / assumption | Impact | Mitigation |
|---|---|---|
| AI-made UI conflicts with the published rule text | Disqualification | Owner's decision (§13), based on permission the owner reports; keep that permission in writing and link it in the submission; no AI-generated images |
| Building on dlns-stats data could read as copying | Community goodwill, judging | Use is cleared (project owner, 2026-12-16; data is MIT); credit prominently on the site and README; offer our cleaned team identities back as a PR |
| Judges see a duplicate of dlns-stats | Weak entry | Lead with standings, broadcast kit, honest stats, APAC coverage, exports (§1) |
| Matches after week 59 and Shift events lack an ID source | Incomplete recent data | Week pages (with permission), organizers, VODs; coverage page shows gaps [Q] |
| A new match isn't in deadlock-api storage yet | Pending matches | `disable_steam`, retry weekly, show as pending |
| deadlock-api schema drift | Broken ingest | pydantic models fail loudly; raw archive allows re-normalizing |
| Hero art is Valve IP | Takedown, rule question | Non-commercial, disclaimer, credit; ask organizers [Q]; site works with text only |
| Small samples mislead | Wrong conclusions | Intervals, thresholds, sample sizes |
| Side mapping wrong in the registry | Wrong team stats | Roster-consistency check in validation |
| Steam names change or are offensive | Bad display names | Curated `players.csv` handles; Steam name only as fallback |
| Personal data (realname, country) | Privacy | Never stored or shown |
| Schedule slip | Unfinished entry | Cut order in §6; MVP by Dec 22 |

## 19. Deployment and maintenance

- **Deploy:** GitHub Actions builds on every merge to `main` and weekly (Thursday 06:00 UTC, after Wednesday events [A]); publishes `site/dist/` to GitHub Pages.
- **Adding matches:** the weekly discovery PR, or a manual row in `matches.csv` via the GitHub web editor; CI validates before merge. Documented in `docs/operations.md`.
- **Monitoring:** Actions failure emails; the coverage page; a job summary listing pending and failed matches.
- **Hand-over:** MIT licence; everything needed to run is in the repo plus public APIs; no secrets required (an optional deadlock-api key raises limits).

## 20. Acceptance criteria per phase

| Phase | Done when |
|---|---|
| 1 | CI green on a clean clone (ruff, mypy strict, pytest, tsc, astro check, Vitest, one Playwright smoke test); JSON Schemas for every page payload exist; Codex architecture review has no open medium+ findings |
| 2 | Registry passes structural validation with zero errors and holds the verified baseline: ≥ 400 `eligible` weekly-league games (407 available today) plus the Open 1 games as `eligible_no_sides`; every game has a status, and every non-eligible game has a reason; the counts are reached **after enrichment** (ids that fail full-payload validation are `rejected` with a reason and reduce the count; the gate is ≥ 400 eligible weekly games); growth beyond the baseline depends on new ID sources (Q2, Q3); a `build` rerun makes zero API calls, and a second `sync` in the same week makes zero calls; stats tests pass; ten-match cross-check documented with all differences explained |
| 3 | Site deployed at a public URL; every page uses only §13 tokens and gallery components; token contrast test passes; every P0 page renders for every entity; URL filters survive reload; journeys J1–J4 pass; no axe violations of serious or critical impact; Codex review clean |
| 4 | Heroes, leaderboards, search, head-to-head, series preview and JSON exports live; J1–J7 pass; search finds any player handle, team name or alias, hero, or match id; Codex review clean |
| 5 | Comparison works for any two players with shareable URLs; J1–J8 pass; trends render per patch; Elo documented (later hidden from the site, dormant: owner decision 2026-12-19, see review log); Codex review clean |
| 6 | Lighthouse budgets met; every glossary metric has a test; README, operations doc and model/metric docs done; final Codex review clean; live link submitted |

## Open questions

| # | Question | Who | Blocking |
|---|---|---|---|
| 1 | ~~Can AI be used for UI?~~ **Answered 2026-12-16: yes (project owner); keep the permission on record** | — | — |
| 2 | Can they share match IDs and team names for weeks 60+ and the Shift events (EU/NA/APAC)? | Organizers | Recent data |
| 3 | ~~OK to build on dlns-stats data?~~ **Answered 2026-12-16: yes (project owner)** | — | — |
| 4 | Can we show hero portraits from the game files? | Organizers | No (text fallback) |
| 5 | ~~Does the form want a live URL, a demo video, or both?~~ Owner: live link only, no video (2026-12-18) | Owner | No |
| 6 | ~~Event taxonomy: how do "weeks" relate to "Shifts"?~~ Owner: each week is one Night Shift, "Night Shift #NN"; APAC numbered separately (2026-12-18) | Owner | Event pages |
