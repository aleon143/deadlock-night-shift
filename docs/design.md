# Design: Night Shift stats dashboard and win-probability model

Status: draft v3, 2026-12-15. **Phase 1 is superseded by [implementation-plan.md](implementation-plan.md)**, including its UI decision: as of 2026-12-16 the project owner decided AI is used for the UI too, so the "person does all the visual design" constraint below no longer applies. Deadline: submit by 2026-12-30 (one day of buffer before Jan 1, 2027).

## Goal

A stats dashboard for Deadlock Night Shift: every official match, every player and every team, built from full match data. It goes past scoreboards to timelines, objectives and lanes. It's built in three phases, and each one leaves something that can be submitted:

| Phase | What | Status in the hackathon |
|---|---|---|
| 1 | **Night Shift stats dashboard**: matches, player stats, team stats, heroes, weekly results | **Core of the submission** |
| 2 | **Win probability after the match**: a chart on each match page showing each team's chance of winning over the game, from the trained model | Planned, after phase 1 ships |
| 3 | **Live broadcast overlay**: the same model fed by OCR on the broadcast, with an operator override | Stretch; most likely after the hackathon |

### Why a dashboard first

- It directly serves the broadcast and the community (rule: "projects that will enhance our broadcast and wider community"), and it doesn't depend on anything live working on event night.
- The existing community site, dlns-stats.co.uk, is a scoreboard archive. Its match pages show K/D/A, souls, damage and result only. It has no timelines, objectives, lanes, per-minute stats, filters or head-to-head records. Some promised sections (standings, league stats, hero pick rates) are empty, and its team names are duplicated by spelling ("Melee Creeps" / "MELEE CREEPS"). We fill those gaps and do not copy its layout.
- Full data for Night Shift matches is in deadlock-api. Checked: dlns-stats match 143856448 (Cloud9 vs Yfp, week 66) is a 12-player private lobby with `duration_s = 1827`, the same 30:27 the site shows.

## Constraints

- Only finished projects are accepted, so every milestone below must leave something that can be submitted.
- AI may write code but not assets, art or UI design. **A dashboard is mostly UI, so this is the biggest rule risk:**
  - The site's code produces plain, semantic HTML with class hooks and no visual design of its own.
  - A person does all the visual design by hand: layout choices, colors, fonts, spacing, and any logo or icons.
  - Charts use a standard library's defaults until they are restyled by hand.
  - We confirm the boundary with the organizers before relying on it (open question 2).
  - Phase 3's vision side is classic OCR and template matching, not an AI-generated model.
- Code quality is judged: tests, types, linting and CI from day one.
- Night Shift tournament games are **private lobbies**:
  - The SourceTV live feed probably can't reach them, so we don't depend on it.
  - The finished matches do show up in deadlock-api afterwards (checked: match 152324662, Shift #06 APAC map 1, `match_mode = PrivateLobby`).
  - Private lobbies have no rank data.
  - Nothing in the API marks a match as Night Shift, so the dashboard depends on a curated match registry (see phase 1).
- Broadcast footage stays out of the public repo (it's large, and it's Night Shift's footage). `.gitignore` covers `*.mp4` and `screenshots/`.

## Data sources

| Need | Source |
|---|---|
| Exploration, checks | deadlock-api MCP (`https://api.deadlock-api.com/v1/mcp`): read-only DuckDB SQL; 30 queries/min, 400/day, at most 1,024 rows per query |
| Training data (bulk) | Public data lake (`data.deadlock-api.com/v1/manifest.json`), `match_player` parquet, read with DuckDB |
| Labels for Night Shift VODs | The same `match_player` rows, found by the match ID shown on screen |
| Hero win rates, lane matchups | Our own SQL over `match_player` (with confidence intervals). The REST `/v1/analytics/hero-stats` and `hero-counter-stats` endpoints are a cross-check |
| Player data | `/v1/players/{account_id}/match-history`, `/v1/players/hero-stats`; name search through `steam_profile_observed_names` |

Credit deadlock-api.com and include the "not affiliated with or endorsed by Valve" disclaimer.

### Facts about `match_player` (all checked)

- One row per player per match. Up to ~2% of rows are duplicates, so use `match_player_latest` when counts matter.
- Always filter on `start_time` or `match_id`. Any other filter scans every file.
- Stats snapshots (`stats.*`) are taken at 180, 360, 540, 720, 900, 1200, 1500, 1800, 2100… s, plus one at the end of the game (`duration_s`). They hold net worth, kills, deaths, level, and more. A match has about 10 snapshots; the median game lasts 36 min and the 90th percentile 47 min.
- Objectives (`objectives.team_objective`, `.team`, `.destroyed_time_s`):
  - `team` is the team that **lost** the objective.
  - `destroyed_time_s = 0` means it was never destroyed.
  - Only lanes 1, 3 and 4 appear, and that numbering differs from `assigned_lane` (1/4/6).
  - Names: `Tier1LaneN` = guardian, `Tier2LaneN` = walker, `BarrackBossLaneN` = base guardian, `TitanShieldGenerator1/2` = shrines, `Titan` = patron's first phase, `Core` = patron destroyed (end of game). Checked against two Night Shift maps.
  - API lane numbers on the broadcast minimap: lane 1 = left, lane 3 = center, lane 4 = right (checked against hand labels on map 2).
- Mid boss: `mid_boss.team_claimed` and `.destroyed_time_s`.
- Deaths: `death_details.game_time_s` and `.death_duration_s`. From these, kills and "players dead right now" can be worked out at any second.
- Rank: `average_badge` and `player_rank_initial_display_rank` are filled in for Ranked matches only (100% and 92%). The per-team `average_badge_team0/1` is always empty. Badge = tier × 10 + subrank.

## Phase 1: the dashboard

### Which matches count: the match registry

The API can't tell a Night Shift match from any other private lobby, and players also play private scrims (one regular player shows 5–17 private lobbies a week). So we keep a **curated match registry**, `data/nightshift/matches.csv`, and the dashboard only shows matches listed there.

| Column | Example | Notes |
|---|---|---|
| `match_id` | `152324662` | Required; must exist in the API as `PrivateLobby`, `Normal` |
| `event` | `shift06` / `week66` | Night Shift event (shift or week), as Night Shift names it |
| `region` | `APAC` | `EU`, `NA`, `APAC`, … |
| `stage` | `finals` | Optional (groups, playoffs, finals, …) |
| `series` | `shift06-finals-auskr-focus` | Groups the games of one best-of series |
| `game` | `1` | Game number within the series |
| `amber_team`, `sapphire_team` | `auskr`, `team-focus` | Team ids from `teams.csv` |
| `source` | `vod`, `organizers`, `dlns-stats` | Where the match ID came from |

Supporting files:

- **`teams.csv`** (`team_id`, `name`, `aliases`): one id per team. Different spellings are mapped through `aliases`, so "MELEE CREEPS" and "Melee Creeps" are the same team.
- **Rosters are derived, not typed in.** For each registry match, the API gives the six `account_id`s on each side, and the registry says which team was on that side.
- A validation step (with tests) fails the build if:
  - a match ID is missing from the API, isn't a 12-player Normal private lobby, or is listed twice
  - a team id is unknown
  - a series has a gap in its game numbers

Where match IDs come from, in order of preference:

1. **Night Shift organizers.** They create the lobbies, so ask on Discord for the list, or for a way to receive it each week.
2. **Broadcast VODs.** The match ID is on screen (`MATCH: …`, bottom right), so every broadcast map can be added by hand.
3. **dlns-stats.co.uk.** Its match pages carry match IDs. Use them only with the site owner's permission, and credit the site.

Candidate discovery (a helper, never automatic): find private lobbies in an event's time window whose players are mostly known roster players, then list them for a person to confirm.

### Pages

All built from the registry plus API data:

| Page | Contents | Beyond dlns-stats |
|---|---|---|
| Home | Latest results, the current event, top performers of the week | |
| Matches | Every match, filterable by event, region, team, player and hero | Filters |
| Match | Scoreboard (K/D/A, souls, damage, healing, last hits/denies, level), souls-difference chart over time, objective timeline (who took which guardian, walker, shrine, patron, and when), mid boss, series navigation. Phase 2 adds the win-probability chart. | Timelines, objectives, per-minute stats |
| Players | Sortable table with a minimum-games filter | Sorting, filters |
| Player | Record, averages per game and per minute, hero pool, teams played for, recent matches, form over time, lane results | Per-minute stats, lanes, form |
| Teams | Record table, without duplicate names | Clean team identity |
| Team | Record, roster (from match data), most-picked heroes, average game length, objective habits (first-guardian rate, mid boss control, average objective lead at 15 min), recent results | Objective stats |
| Head-to-head | Team vs team and player vs player: past series, results, stat comparison | New |
| Heroes | Night Shift pick rate, win rate (with confidence intervals), bans (`banned_hero_ids`), top players per hero | Pick rates, bans, intervals |
| Events | Results per shift or week, series scores | |

Each page shows sample sizes, and small samples are flagged rather than shown as bare percentages.

### How it's built

- **Ingest:** for every registry match, fetch the match metadata once from deadlock-api (REST `/v1/matches/{id}/metadata`), cache the raw JSON, and write normalized tables (matches, player-match rows, objectives, mid boss, stat snapshots, deaths) to DuckDB/Parquet. Finished matches never change, so each one is fetched once.
- **Stats:** SQL views in DuckDB for each page's numbers, all tested on small fixture matches.
- **Site:** a **static site** generated in Python with Jinja2 templates. No server, nothing to keep running on event night, free hosting on GitHub Pages, and Night Shift can keep using it after the hackathon with no cost.
- **Updates:** a GitHub Action rebuilds and deploys the site on a schedule (and on demand after an event), whenever `matches.csv` changes.
- **Charts:** a standard chart library with its default look; the styling is done by hand (see the UI rule).
- **Exports:** the same tables as JSON, so a broadcast overlay or bot can reuse them (and phase 3 can build on them).

## Phase 2: win-probability model

In phase 2 the model runs **after the match** on each registry match's API timeline. Its output is a chart on the match page: each team's chance of winning at every stats snapshot, with markers for objectives and team wipes. That's the most visible use of the model, and it needs nothing live. The same model can later power phase 3.

The registry matches double as the **tournament test set**: real Night Shift games with known outcomes, kept out of training.

### Features

Only features we can get live (from OCR or the operator), computed the same way from the API for training:

| Feature | Live source | Training source |
|---|---|---|
| `time_s` | Clock | Snapshot time |
| `souls_diff`, `souls_share` | Team souls | Sum of `stats.net_worth` |
| `kills_diff` | Kill feed or operator | `death_details` up to t |
| Objectives destroyed by type (guardian, walker, base guardian, shrine), as differences | Kill feed or operator | `objectives.*` up to t |
| Mid boss claims (difference), time since last claim | Rejuvenator icons or operator | `mid_boss.*` |
| Players dead per team, total respawn seconds | Portrait timers | `death_details` (`game_time_s` + `death_duration_s`) |
| Per-player soul spread (e.g. top player's share of team souls) | Per-player souls | `stats.net_worth` per player |

Experiments, kept only if they help on held-out data:

- level difference
- objectives by lane
- a pre-game estimate from hero picks

Rank is used to **filter** the training data (high-rank Ranked games, around Oracle and above, sample size permitting), not as a feature, because private lobbies have no rank.

### Excluded (leaks the result)

- The end-of-game snapshot
- Final totals (top-level `kills`, `net_worth`, …)
- `won`, `mvp_rank`, `accolades`, `player_rank_final_*`
- Any row at or after the patron is destroyed (`Core`); rows after its first phase (`Titan`) are kept, because the game can still turn

### Training rows

- One row per match per snapshot (before the end), at team level, with label `team0_won`.
- Filters: `game_mode = 'Normal'`, `match_outcome = 'TeamWin'`, Ranked, no abandons (`abandon_match_time_s = 0`), duplicates removed.
- Each match gets equal total weight, so long games don't dominate the late-game fit.

### Models

1. Constant 50% prior
2. Logistic regression on `souls_diff` only
3. Logistic regression on the core features, with time interactions
4. Gradient boosting (scikit-learn HistGradientBoosting), kept only if it beats model 3

### Evaluation

- Split by date (train on older matches, test on newer), keeping each match's rows together.
- Metrics: Brier score, log loss, AUC, reported overall and per game phase, plus a reliability (calibration) plot.
- **Ablation table:**
  - souls only
  - then adding kills, objectives and mid boss
  - then players dead and soul spread
  
  This shows what each signal adds, and what an operator-only setup gives up.
- **Noise test:** add OCR- or operator-like errors (souls off by a few percent, objectives a minute late) and check that predictions stay stable.
- **Tournament test set:** Night Shift VODs labeled through the API, compared with the pub-game test set.
- **Model card** in the README: data window, sample sizes, known failure modes (early game is close to a coin flip, no item or hero awareness in v1), and pub games vs tournament play.

## Phase 3: live match state from the broadcast (OCR)

This section and the next are kept from draft v2. They're on hold until phases 1 and 2 ship.

Night Shift's broadcast layout puts the values we need in fixed positions:

| Region | Value | Read with |
|---|---|---|
| Top center | Game clock | OCR |
| Top center | Team souls (e.g. 96k vs 99k) | OCR |
| Under each portrait | Per-player souls (3.9k, 18k) | OCR |
| On each portrait | Respawn timer on a dead hero | OCR, plus a check for a greyed-out portrait |
| Below team souls | Rejuvenator (mid boss) buff icons and timer | Template match, then OCR |
| Top-left kill feed | Kills and objective kills ("BISCHU → WALKER") | OCR of text (stretch) |
| Bottom-right | `MATCH: <id>` | OCR, read once per map |

Left side = Team0, right side = Team1 (checked against the API for match 152324662).

Design rules:

- **Screen positions live in a per-layout config file,** not in code. The overlay may change between shifts and regions (EU vs APAC), and we test on at least two VODs.
- **Values are smoothed:**
  - Keep the last good reading when a region can't be read (replays, camera cuts, overlay transitions).
  - Reject impossible changes (team souls never drop sharply; the clock moves forward except during pauses).
  - Show a confidence flag per field.
- **The operator panel can override any field,** and an override wins until it is cleared.
- Capture: OBS virtual camera or a window or screen grab during the event. For development, frames come from recorded VODs.

## Labels for free: matching VOD frames to the API

1. Read the match ID from the bottom-right corner, then fetch that match's `match_player` rows.
2. For every frame, read the game clock. Never assume a fixed VOD-to-game offset, because pauses break it (map 1 of the Shift #06 VOD drifts by about 7 s by the end).
3. At that game time, the API gives the true values: objectives destroyed, kills, players dead, mid boss, and team souls at the snapshots, with the winner known.

This gives us:

- **OCR accuracy tests** with no hand labeling (for example, the souls reading at 6:13 was 22k vs 23k, and the API has 21.6k vs 23.1k at 6:00).
- **A tournament test set** for the win-probability model: real Night Shift games with known outcomes.
- **A check on the hand-labeled events** in `events_map*.csv`. Some timestamps are a little off from the API times.

`tools/extract_events.py` pulls labeled frames from a VOD and will be extended to pull frames on a regular grid.

## Architecture (Python 3.12)

```
src/dlns/
  registry/       matches.csv / teams.csv loading and validation; candidate discovery helper
  ingest/         deadlock-api client, raw JSON cache, normalized tables (DuckDB/Parquet)
  stats/          SQL views: player, team, hero, head-to-head, event stats
  site/           static site build: page models, Jinja2 templates, JSON exports
  model/          phase 2: features, train, evaluate, predict, model card plots
  vision/         phase 3: layout config, region OCR, smoothing -> MatchState
tools/            extract_events.py and other one-off scripts
data/nightshift/  matches.csv, teams.csv (curated, committed)
data/labels/      VOD frame labels (phase 3)
site/             generated output (not committed; deployed to GitHub Pages)
tests/            pytest; small fixture matches, no network in unit tests
```

Data flow: `matches.csv` → ingest (API, fetched once per match) → DuckDB tables → stats views → static pages + JSON → GitHub Pages.

**Tooling.** uv, ruff, mypy (strict on `src/`), pytest, GitHub Actions for CI and deployment. TDD for all code in `src/`.

## Milestones

| Dates | Milestone | Ships |
|---|---|---|
| Dec 16 | Repo scaffold (uv, ruff, mypy, pytest, CI); registry format and validation; ask organizers for match IDs | Checked registry with the 2 known matches |
| Dec 17–18 | Ingest: API client, raw cache, normalized tables, tests on fixture matches; seed the registry with every match ID available | Night Shift match data in DuckDB |
| Dec 19–20 | Stats views: player, team, hero, event; head-to-head | Tested stats layer |
| Dec 21–22 | Static site: home, matches, match, players, player, teams, team; deploy to GitHub Pages with scheduled rebuild | **Minimum submittable product** (live URL) |
| Dec 23–24 | Match timelines (souls chart, objective timeline), heroes page, head-to-head pages, filters | Full dashboard |
| Dec 25–27 | Phase 2: training data, baseline models, evaluation on Night Shift matches, win-probability chart on match pages | Win probability |
| Dec 28 | Hand styling of the site (by a person, not AI) | Styled site |
| Dec 29 | README, model card, demo video/GIF, cleanup | Polish |
| Dec 30 | Submit through the form | Done |

Cut order if behind: head-to-head pages, phase 2 (ship the dashboard alone), heroes page, match timelines. Never cut the registry checks or the deployed site. Phase 3 (live OCR overlay) is out of scope for the hackathon unless everything above ships early.

Out of scope: the SourceTV live feed (it can't reach private lobbies), and item or damage features in the model.

## Open questions for the organizers (#hackathon on Discord)

1. **(Blocking for phase 1.)** Can they share the match IDs of their official matches (past shifts and weeks, and going forward), and the team names per match?
2. **(Blocking for phase 1.)** Does AI-written HTML/CSS/JS count as "UI" under rule 6, if a person does all the visual design? A dashboard is mostly UI, so this decides how much styling the user must do by hand.
3. Is dlns-stats.co.uk theirs or a community project, and would its owner agree to us using its match IDs (with credit)?
4. Can we use hero icons taken from the game files?
5. Does the submission form ask for a demo video or a live URL?
6. (Phase 3) Is the broadcast layout stable across shifts and regions, and can we get a clean (overlay-free) observer feed during events?
7. (Phase 3) Can we use frames from their VODs in the repo's tests and in the demo video?
