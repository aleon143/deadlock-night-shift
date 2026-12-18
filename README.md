# Night Shift Stats

**Live site: <https://aleon143.github.io/deadlock-night-shift/>**

A statistics dashboard for the **Deadlock Night Shift** community tournaments: every counted
game since week 1, with match scoreboards, player and team records, hero pick and win rates,
event standings, series previews for casters, team ratings and player comparisons. It is a
static site, rebuilt every week, with no server to keep alive on event night.

The tournament record behind it (which game belongs to which week, series and team) comes from
**[dlns-stats](https://dlns-stats.co.uk)**, the community site that has kept Night Shift
results since the first week. Match statistics come from **[deadlock-api](https://deadlock-api.com)**.
See [Credits](#credits).

![Home page: latest series results and current standings](docs/images/home.png)

## What it does

- **Matches and match pages**: sortable, filterable list (event, region, stage, team, player,
  hero, patch, last N events) with every filter in the URL. Each match has a scoreboard
  per side, the soul lead over time with objectives, an objective timeline by lane, and links
  to the other games of its series.
- **Players**: record, per-minute averages with sample sizes, hero pool, form by patch and by
  event, teams over time and full match history. A threshold hides small samples instead of
  ranking them.
- **Teams**: record, roster history, series list, hero pool, objective habits (first guardian,
  mid boss, soul lead at 12:00, comebacks) and side split, with head-to-head pages for every
  pair that has met.
- **Events and series**: standings per region (series and game records), series results, and a
  **series preview** for casters: head-to-head history, recent form and each roster's hero
  pools.
- **Heroes**: pick and win rates with 95% Wilson intervals, trend by patch, top players.
- **Records**: leaderboards with minimum-game thresholds, and single-game records.
- **Ratings**: team Elo over every game with known sides, with a history chart per team
  (illustrative, not predictive).
- **Compare**: two players side by side over a shared scope, with percentiles among players
  with enough games.
- **Search** across players (handle, Steam name or account id), teams (any former name),
  heroes, events and match ids.
- **Honest numbers**: every rate shows its sample size, small samples are flagged in text, and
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
| **Ratings** | **Event, on a phone** | |
| ![Team Elo ratings](docs/images/ratings.png) | ![Event standings on a phone](docs/images/event-phone.png) | |

How each number is calculated is explained for casters and judges in
[docs/metrics.md](docs/metrics.md); page weight and speed budgets are in
[docs/performance.md](docs/performance.md).

## How the data flows

```mermaid
flowchart LR
  DS[dlns-stats<br/>results and week pages] -->|discover: proposed rows| REG
  ORG[Organizers, VODs] -->|rows by hand| REG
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
| `data/assets/` | Pinned heroes and Steam display names |
| `src/dlns/` | Python pipeline: `discover`, `ingest`, `build`, `export` |
| `contracts/` | JSON Schema for every exported file |
| `site/` | Astro + Svelte site; `e2e/` Playwright journeys, `tests/` Vitest |
| `tools/` | Archive sync, fixture builder, asset refresh, statistics cross-check |
| `docs/` | Plan, design, data and operations docs; review log |

## Accuracy

Ten real matches were checked against dlns-stats and deadlock-api's analytics, then every
counted match against dlns-stats: player statistics agree on all of them. Where dlns-stats shows
a game's sides or a team differently, this site keeps its own record, because the players on
each side play for the team named here, and says so on the match page and the coverage page.
Details: [docs/research/cross-check-full.md](docs/research/cross-check-full.md).

## Credits

- **[dlns-stats](https://dlns-stats.co.uk)** and its volunteers: the Night Shift tournament
  record (weeks, series, teams, sides, stages and forfeits) that this site's registry is built
  from, read from the public
  [dlns-stats-site repository](https://github.com/Jonesyboy07/dlns-stats-site) (MIT,
  Copyright (c) 2025 DLNS Stats) and its week pages. Thank you.
- **[deadlock-api](https://deadlock-api.com)**: match metadata, hero data, patch history and
  Steam display names.
- **The Night Shift organizers, casters and players**, who run the tournaments this site counts.

Night Shift Stats is a community project, not affiliated with or endorsed by Valve. Deadlock
and its assets are trademarks of Valve Corporation.

## Privacy

Players are shown by a curated handle, else their current Steam display name, else their
account id. Nothing else from Steam is stored or shown: no real names, countries, avatars or
profile links.

## Licence

The code is under the [MIT licence](LICENSE). Tournament metadata derived from dlns-stats is
used under its MIT licence (above). Match statistics are from deadlock-api; Deadlock game
assets belong to Valve.
