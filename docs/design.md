# Design: Night Shift live win-probability overlay

Status: draft v2, 2026-12-15. Deadline: submit by 2026-12-30 (one day of buffer before Jan 1, 2027).

## Goal

A live OBS overlay for the Deadlock Night Shift broadcast that shows each team's chance of winning, worked out from the current match state by a trained and honestly evaluated model. The match state is read **automatically from the broadcast picture** (OCR), and an operator panel can correct or replace it. Secondary tabs show hero win rates, lane matchups and player stats.

The win-probability model is the core of the project. deadlock-api's Stream Kit already covers general stat overlays, so the stats tabs are supporting features.

## Constraints

- Only finished projects are accepted, so every milestone below must leave something that can be submitted.
- AI may write code but not assets, art or UI design. The overlay ships as plain markup with class hooks, and a person does all the visual styling by hand. The vision side is classic OCR and template matching, not an AI-generated model.
- Code quality is judged: tests, types, linting and CI from day one.
- Night Shift tournament games are **private lobbies**:
  - The SourceTV live feed probably can't reach them, so we don't depend on it.
  - The finished matches do show up in deadlock-api afterwards (checked: match 152324662, Shift #06 APAC map 1, `match_mode = PrivateLobby`).
  - Private lobbies have no rank data.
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

## Live match state from the broadcast (OCR)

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

## Model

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

## Architecture (Python 3.12)

```
src/dlns/
  state.py        MatchState dataclass: the one shared contract (+ per-field confidence)
  data/           data-lake download, feature building -> parquet; API timeline for one match
  model/          train, evaluate, predict, ablation, model card plots
  vision/         layout config, frame capture, region OCR, smoothing -> MatchState
  sources/        OcrSource, OperatorSource (overrides), ReplaySource (API timeline, for demos/tests)
  stats/          hero / lane / player stats (SQL + cached REST)
  server/         FastAPI: WebSocket /ws pushes {state, p_win}; operator panel; /api/stats/*
tools/            extract_events.py and other one-off scripts
overlay/          plain HTML + vanilla JS (overlay views, operator panel); styling done by hand
tests/            pytest; small committed fixture crops, no network in unit tests
```

Data flow: OCR and operator overrides produce a `MatchState`, the server calls `predict`, and the result is broadcast over the WebSocket to the overlay (an OBS Browser Source).

**Tooling.** uv, ruff, mypy (strict on `src/`), pytest, GitHub Actions CI. TDD for all code in `src/`. OCR engine: Tesseract via `pytesseract` to start, with digit-only settings. If it's too slow or inaccurate, fall back to template matching on the HUD's fixed font.

## Milestones

| Dates | Milestone | Ships |
|---|---|---|
| Dec 16 | Repo scaffold, CI, `extract_events.py` tests; data spike (download a few partitions, check fields) | Confirmed data contract |
| Dec 17–19 | Feature pipeline, baselines, evaluation, ablation, model card | Trained model and honest evaluation |
| Dec 20–22 | FastAPI server, operator panel, ReplaySource, bare win-probability overlay | **Minimum submittable product** |
| Dec 23–25 | OCR for clock, team souls, respawn timers and per-player souls; matching frames to the API; OCR accuracy report | Automatic live state |
| Dec 26 | Tournament test set; mid boss icons | Tournament evaluation |
| Dec 27–28 | Hero win-rate and lane-matchup tabs; kill-feed objectives (stretch); player tab (stretch) | Stats tabs |
| Dec 29 | Hand styling, README, demo video/GIF, cleanup | Polish |
| Dec 30 | Submit through the form | Done |

Cut order if behind: player tab, kill-feed objectives (the operator enters objectives instead), lane tab, hero tab. The operator panel is never cut, because it is the guaranteed fallback.

Out of scope: the SourceTV live feed (it can't reach private lobbies), and items or damage features.

## Open questions for the organizers (#hackathon on Discord)

1. Does AI-written HTML/CSS/JS count as "UI" under rule 6, if a person does all the visual design?
2. Can we use hero icons taken from the game files?
3. Is the broadcast layout stable across shifts and regions, and can we get a clean (overlay-free) observer feed during events?
4. Can we use frames from their VODs in the repo's tests and in the demo video?
5. Does the submission form ask for a demo video or a live URL?
