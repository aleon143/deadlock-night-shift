# Night Shift Stats

**Live site: <https://aleon143.github.io/deadlock-night-shift/>**

A statistics dashboard for the **Deadlock Night Shift** community tournaments: every counted
game since week 1, with match scoreboards, win-probability charts and their key moments, player
and team records, hero pick, ban and win rates, event standings, series previews for casters and
player comparisons. It is a
static site, rebuilt every week, with no server to keep alive on event night.

The tournament record behind it (which game belongs to which week, series and team) comes from
**[dlns-stats](https://dlns-stats.co.uk)**, the community site that has kept Night Shift
results since the first week. Match statistics come from **[deadlock-api](https://deadlock-api.com)**, and hero bans and
drafts from **[SLMN.GG](https://dlns.slmn.gg)**.
See [Credits](#credits).

![Home page: latest series results and current standings](docs/images/home.png)

## What it does

- **Matches and match pages**: sortable, filterable list (event, region, stage, team, player,
  hero, patch, last N events) with every filter in the URL. Each match has a scoreboard
  per side, the hero bans and picks, the soul lead over time with objectives, an objective
  timeline by lane, and links to the other games of its series.
- **Win probability and key moments**: each match charts both teams' chance of winning at every
  stats snapshot, and lists its biggest swings with what happened and the players who did the most
  in them. It is an estimate; the [model card](docs/winprob.md) says how it was trained and tested
  and where it falls short.
- **Players**: record, per-minute averages with sample sizes, hero pool, form by patch and by
  event, teams over time and full match history.
- **Teams**: record, match history, roster history, series list, hero pool, objective habits (first guardian,
  mid boss, soul lead at 12:00), comebacks and throws, bans and side split, with head-to-head pages for every
  pair that has met.
- **Events and series**: a recap of the night (each region's winner and MVP, the biggest comeback, the
  best single games), standings per region (series and game records), series results, and a
  **series preview** for casters: each game at a glance, head-to-head history and each roster's hero
  pools.
- **Heroes**: pick, ban and win rates, trend by patch, top players.
- **MVPs**: one for every match and every decided series: the game's own pick, or for 2025 matches, where the
  game recorded none, an estimate marked "est.", with totals on player pages and in Records.
- **Records**: one menu for every statistic: leaderboards with a minimum number of games, and
  single-game records such as the biggest comeback and the biggest swing.
- **Compare**: two players side by side over a shared scope, with percentiles among players
  with enough games.
- **Search** across players (handle, Steam name or account id), teams (any former name),
  heroes, events and match ids.
- **Honest numbers**: every section says how many games it counts, comparisons and trend charts show 95% intervals, leaderboards ask for a minimum number of games, and
  data that does not exist is shown as unavailable, never as zero. The
  [glossary](https://aleon143.github.io/deadlock-night-shift/glossary/) gives every formula and
  the [coverage page](https://aleon143.github.io/deadlock-night-shift/coverage/) lists every
  game that is not counted, and why.
- **Open data**: every page's numbers are published as versioned JSON with JSON Schema
  contracts ([Data page](https://aleon143.github.io/deadlock-night-shift/data/)), for overlays
  and bots.
- Works on a phone, by keyboard alone, and with a screen reader (WCAG 2.2 AA, checked with axe
  on every page template).

| Match | Player | Compare |
|---|---|---|
| ![Match page scoreboard](docs/images/match.png) | ![Player page record and averages](docs/images/player.png) | ![Two players compared](docs/images/compare.png) |
| **Win probability and key moments** | **Event, on a phone** | |
| ![A match's win-probability chart with its three key moments](docs/images/win-probability.png) | ![Event standings on a phone](docs/images/event-phone.png) | |

How each number is calculated is explained for casters and judges in
[docs/metrics.md](docs/metrics.md); page weight and speed budgets are in
[docs/performance.md](docs/performance.md).

## How the data flows

```mermaid
flowchart LR
  DS[dlns-stats<br/>results and week pages] -->|discover: proposed rows| REG
  ORG[Organizers, VODs] -->|rows by hand| REG
  SLMN[SLMN.GG<br/>bans and drafts, some games] -->|fetch_drafts, rows by hand| REG
  REG[Registry<br/>data/nightshift/*.csv<br/>reviewed in pull requests] --> ING
  API[(deadlock-api<br/>match metadata)] --> ING[ingest sync<br/>fetch once, keep raw payload]
  ING --> ARC[(Raw archive<br/>match-archive release)]
  ARC --> BUILD[build<br/>offline, deterministic]
  REG --> BUILD
  BUILD --> DB[(DuckDB)] --> EXP[export<br/>JSON validated against contracts]
  EXP --> SITE[Astro + Svelte<br/>static pages] --> GHP[GitHub Pages]
```

1. **Registry** ([docs/registry.md](docs/registry.md)). Plain CSV files list every event,
   series, game, team, team alias and patch. They are the source of truth: a person reviews
   every change in a pull request. Most rows are proposed by `discover`, which reads the
   dlns-stats results feed and week pages.
2. **Ingest** ([docs/ingest.md](docs/ingest.md)). For each new match id, `ingest sync` fetches
   the match once from deadlock-api, keeps the response unchanged in a raw archive, checks it
   is a 6 vs 6 private lobby, and records the outcome. `ingest reenrich` settles which team was
   on which side from the players' earlier games. The archive is stored as assets of the
   `match-archive` GitHub Release.
3. **Build** ([docs/build.md](docs/build.md)). Registry and archive become a DuckDB database,
   offline and byte-for-byte repeatable. Statistics are SQL views over it.
4. **Export** ([docs/export.md](docs/export.md), [docs/schema.md](docs/schema.md)). Every page's
   data is written as JSON and validated against the contracts in `contracts/`.
5. **Site** (`site/`). Astro pre-renders every page; small Svelte islands add sorting,
   filtering, charts, search and the comparison. Ordinary browsing never calls an API.

## Weekly update

Night Shift plays on Wednesdays. Every **Thursday at 06:00 UTC** the
[Sync and deploy](.github/workflows/deploy.yml) workflow pulls the archive, fetches any match
that is due, pushes new payloads to the archive release, rebuilds the database and the site and
deploys it. Changes to the registry (game statuses, fetch state) come back as a pull request for
review, never as a direct push. New games are added by running `discover` and merging its pull
request; the merge triggers a sync of just the new games and a redeploy. The full routine,
recovery steps and fixes are in [docs/operations.md](docs/operations.md).

## Run it locally

Needs Python 3.12+, [uv](https://docs.astral.sh/uv/), Node 22.23+ and, for the archive, the
GitHub CLI (`gh`) signed in.

```sh
git clone https://github.com/aleon143/deadlock-night-shift.git
cd deadlock-night-shift
uv sync
cd site && npm ci && npx playwright install chromium && cd ..
```

The site alone, on the small real-data fixture committed with the tests (no archive needed):

```sh
cd site
DLNS_DATA_DIR=tests/fixtures/data npm run build && npm run preview   # http://localhost:4321/
```

The full dataset:

```sh
tools/archive_release.sh pull                      # raw archive from the GitHub Release
uv run python -m dlns.build                        # registry + archive -> data/dlns.duckdb
uv run python -m dlns.export --db data/dlns.duckdb # -> site/public/data/
cd site && npm run dev                             # http://localhost:4321/
```

### Checks (what CI runs)

```sh
uv sync --locked
uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest -m "not network"
cd site && npm ci && npm run check && npm run lint && npm test && npm run test:e2e
```

The Playwright journeys (`site/e2e/`) cover the main paths through the site with an axe
accessibility check on each. `npx playwright test -c playwright.qa.config.ts` runs them, plus a
sweep of every page template (axe, keyboard only, no sideways scrolling, no personal data), at
375, 768 and 1280 px; set `DLNS_DATA_DIR` to a full export to run it on all the data.

## Repository map

| Path | What |
|---|---|
| `data/nightshift/` | The registry (CSV), reviewed in pull requests |
| `data/assets/` | Pinned heroes, hero art, team logos and Steam display names |
| `src/dlns/` | Python pipeline: `discover`, `ingest`, `build`, `export` |
| `contracts/` | JSON Schema for every exported file |
| `site/` | Astro + Svelte site; `e2e/` Playwright journeys, `tests/` Vitest |
| `tools/` | Archive sync, fixture builder, asset refresh, statistics cross-check |
| `docs/` | Plan, design, data and operations docs; review log |

## Accuracy

Ten real matches were checked against dlns-stats and deadlock-api's analytics, then all
548 matches counted on 2026-12-18 against dlns-stats: player statistics agree on all of them.
Matches added since from SLMN.GG were checked against its picks and winners instead. Where
dlns-stats shows a game's sides or a team differently, this site keeps its own record, because the players on
each side play for the team named here, and says so on the match page and the coverage page.
Details: [docs/research/cross-check-full.md](docs/research/cross-check-full.md).

## How it was built

This project was built by its owner working with AI agents. The owner holds the organizers'
permission to use AI for both code and design, and it is recorded in the
[review log](docs/review-log.md#decisions-by-the-project-owner).

**Roles**

- **The owner** decides scope, data questions and visual taste. Every decision is a dated row in
  the review log, such as publishing Steam names, naming weekly events "Night Shift #NN",
  keeping our side records where rosters contradict dlns-stats, and the two-row header.
- **A lead agent** ([Claude Code](https://claude.com/claude-code)) plans each phase
  (`docs/phase<N>-plan.md`), splits it into vertical slices and runs up to three implementer agents
  in parallel, each in its own git worktree. It integrates their work, runs every check and opens
  the pull request.
- **Implementer agents** work in specialised roles (data, analytics, frontend, headless logic,
  UI/UX and QA), defined in [`.claude/agents/`](.claude/agents/). Each owns a slice end to end:
  contract, exporter, page, journey test.
- **An independent reviewer** (OpenAI Codex, read-only, high reasoning effort) reviews every
  phase against [AGENTS.md](AGENTS.md)'s rubric. It reruns the code and reproduces problems on the
  real data.

**The loop** (written down in [CLAUDE.md](CLAUDE.md)), once per phase:

1. Contracts first. JSON schemas in `contracts/` are written before any parallel work, and
   TypeScript types are generated from them.
2. Implement with tests. Every fixed bug gets a regression test that fails before the fix.
3. Run every check: ruff, mypy, pytest, svelte-check, ESLint, Vitest, and the Playwright journeys
   with axe accessibility checks.
4. The reviewer reports findings by priority. Each one is confirmed or disputed with evidence,
   fixed, logged in [docs/review-log.md](docs/review-log.md), and re-reviewed until the reviewer
   finds nothing of medium or higher priority. The reviews themselves are in
   [docs/reviews/](docs/reviews/).
5. Once the review is clean and CI is green, the pull request merges and deploys. The final
   release is merged by the owner.

**What it caught.** The review loop found real statistical bugs before they shipped. Two examples:

- Series previews were leaking results from later weeks (a 5–3 head-to-head that was really 1–1).
- Leaderboard low-sample flags ignored missing observations.

Every finding and its fix is in the review log.

**What stays human.** The numbers are not generated by AI. They come from the match data through
deterministic SQL and one shared formula module, which was checked against dlns-stats on
548 matches and against deadlock-api on a sample. The registry of which games count is curated by
hand in reviewed CSV files.

## Credits

- **[dlns-stats](https://dlns-stats.co.uk)** and its volunteers: the Night Shift tournament
  record (weeks, series, teams, sides, stages and forfeits) that this site's registry is built
  from, read from the public
  [dlns-stats-site repository](https://github.com/Jonesyboy07/dlns-stats-site) (MIT,
  Copyright (c) 2025 DLNS Stats) and its week pages. Thank you.
- **[SLMN.GG](https://dlns.slmn.gg)** (tournament record): teams, rounds and match ids of the games
  added from it: APAC shifts, week 69 and some qualifiers.
- **[deadlock-api](https://deadlock-api.com)**: match metadata, hero data, patch history and
  Steam display names, and the official hero art it serves (portraits, hero cards and
  backgrounds, copies pinned in `data/assets/heroes/`).
- **[SLMN.GG](https://dlns.slmn.gg)**: the hero bans and drafts (which heroes each team banned and
  picked), kept in `data/nightshift/drafts.csv` and reviewed in pull requests.
- **Team logos**: each team's own mark, via [dlns-stats](https://dlns-stats.co.uk) (22 teams,
  the logos it hosts, scaled to 128 px), Liquipedia (AUSKR, Yfp, Ntmr, Pulsar Esports) and
  Kastalia's X account. Sources are listed
  in `data/nightshift/team_logos.csv` and on the site's Data page.
- **Valve**: the hero art is official Deadlock artwork, © Valve Corporation, shown unaltered
  apart from scaling and re-compressing the backgrounds. No AI-generated imagery is used.
- **The Night Shift organizers, casters and players**, who run the tournaments this site counts.

Night Shift Stats is a community project, not affiliated with or endorsed by Valve. Deadlock
and its assets are trademarks of Valve Corporation.

## Privacy

Players are shown by a curated handle, else their current Steam display name, else their
account id. Nothing else from Steam is stored or shown: no real names, countries, avatars or
profile links.

## Licence

The code and the exported JSON data files are under the [MIT licence](LICENSE); credit
deadlock-api (match data), dlns-stats (tournament schedules, series and match ids) and SLMN.GG
(hero bans and drafts, and the games added from it) when you
reuse the data. Tournament metadata derived from dlns-stats is used under its MIT licence
(above). The hero artwork is not covered by the MIT licence: the files pinned in
`data/assets/heroes/` and exported beside the data in `data/heroes/` (portraits, cards and
backgrounds) are official Deadlock artwork © Valve, served by deadlock-api.
