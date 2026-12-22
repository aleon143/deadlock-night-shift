# Data model and contracts

This document describes the DuckDB database (`src/dlns/db/schema.sql`) and the JSON contracts
the site, bots and overlays read (`contracts/*.schema.json`). It is the reference for
[implementation-plan.md](implementation-plan.md) sections 7 (filtering model), 9 (schema) and
11 (metric definitions). If this file and the SQL or schemas disagree, the code wins. Please
report the mismatch.

```
registry CSVs ─┐
               ├─► DuckDB: curated tables + derived tables ─► fact views ─► facts/*.json ─┐
raw archive ───┘                                          └─► page queries ─► pages/*.json ┴─► site
```

## Conventions

| Topic | Rule |
|---|---|
| Sides | `amber` = API `Team0` (Hidden King), `sapphire` = API `Team1` (Archmother). The raw value (`raw_team`, `raw_winning_team`, …) is stored next to the side, and a CHECK keeps the two consistent. |
| Lanes | Canonical `left` / `center` / `right` as seen on the broadcast minimap, with amber at the bottom. Objective lanes map raw `1/3/4` to `left/center/right` (enforced by a CHECK). Player lanes are **observed** from minimap positions in the first minutes; they are NULL when the player did not hold one lane. The API's `assigned_lane` does not predict the played lane and is kept for reference only (`research/lane-mapping.md`). |
| Times | Times inside a match are whole seconds since the match started (`_s` suffix). Wall-clock times are `TIMESTAMPTZ` in the database and RFC 3339 UTC strings in JSON. |
| Missing values | NULL in SQL and `null` in facts mean "not recorded". They are never 0. API sentinel zeros (`destroyed_time_s = 0`, `first_damage_time_s = 0`, `abandon_match_time_s = 0`) become NULL, and CHECKs (`> 0`) reject a stored 0. |
| Ids | `match_id`, `account_id` and `hero_id` come from the API. `team_id`, `event_id`, `series_id` and `game_key` are our lowercase slugs and are never reused. |
| Additivity | Fact columns are counts or sums, so summing them over any set of rows is meaningful. Ratios, intervals and percentiles are computed only in `site/src/lib/metrics.ts` (plan §7). |

## Entity relationships

```mermaid
erDiagram
  EVENT ||--o{ SERIES : contains
  EVENT ||--o{ GAME : includes
  SERIES |o--o{ GAME : "game 1..n (ungrouped games have none)"
  GAME |o--o| MATCH : "match_id (nullable)"
  TEAM ||--o{ TEAM_ALIAS : "known as"
  TEAM ||--o{ SERIES : "team_a / team_b"
  PATCH |o--o{ MATCH : "played on (NULL = unknown)"
  MATCH ||--|{ MATCH_SIDE : "2 sides"
  TEAM |o--o{ MATCH_SIDE : plays
  MATCH ||--|{ PLAYER_MATCH : "12 rows"
  HERO ||--o{ PLAYER_MATCH : picked
  PLAYER_MATCH ||--o{ SNAPSHOT : "stats samples"
  PLAYER_MATCH ||--o{ DEATH : dies
  OBJECTIVE_KIND ||--o{ OBJECTIVE : classifies
  MATCH ||--o{ OBJECTIVE : "26 rows"
  MATCH ||--o{ MID_BOSS : kills
  MATCH ||--o{ PAUSE : pauses
  TEAM ||--o{ ROSTER_SPELL : fields
```

`player` (curated handles) joins `player_match` on `account_id` without a foreign key. A player
can appear in matches before anyone adds a curated handle.

## Curated tables

These tables are loaded verbatim from the reviewed registry CSVs in `data/nightshift/`. The
registry code owns the CSV formats, and these tables mirror them.

| Table | Key | Columns and rules |
|---|---|---|
| `event` | `event_id` | `name`; `kind` ∈ week, shift, open, other; `regions` (list); `start_date`, `end_date` (end ≥ start) |
| `team` | `team_id` (slug, CHECKed) | `display_name` |
| `team_alias` | (`alias`, `team_id`, `valid_from`) | Date-bounded names, e.g. Melee Creeps → Cloud9. Lookup is case-insensitive in the registry code |
| `player` | `account_id` | `handle`: curated display name; NULL falls back to the Steam name, then to the account id |
| `patch` | `patch_id` | `label`, `effective_utc` (build time, not news date), `build_id`, `notes_url`, `is_gameplay` |
| `series` | `series_id` | `event_id`; `region` ∈ EU, NA, APAC, SA, GLOBAL (NULL if unknown); `stage` ∈ qualifier, group_stage, challenger, on_stream, playoffs, finals, other; `team_a` ≠ `team_b`; `format` ∈ bo1, bo3, bo5, unknown; `status` ∈ scheduled, in_progress, completed, unresolved; `awarded_winner` (official only, must be one of the two teams) |
| `game` | `game_key` | `event_id` (required); `series_id` + `game_number` (both NULL for ungrouped games; unique within a series, gaps allowed); `match_id` (unique, nullable); `amber_team_id`, `sapphire_team_id`; `status`; `note`; `source`, `source_ref`, `vod_url`; `reported_winner` (side, as the source states it); `last_fetch_error` (from `fetch_state.csv`) |
| `draft` | (`match_id`, `hero_id`) | From the optional `drafts.csv` (SLMN.GG, written by `tools/fetch_drafts.py`): one row per ban or pick of a game. `draft_order` is the step (1..N, unique per match) or NULL for every row of a match when SLMN.GG gave no order; `side` amber/sapphire; `kind` ban/pick. Each side has 1-3 bans (equal counts) and six picks, and the picks equal that side's heroes in `player_match` (the build fails otherwise). `match_id` must be a registered game's |
| `source_note` | (`match_id`, `source`) | From the optional `source_notes.csv`: where an outside source (`source` ∈ dlns-stats) disagrees with the registry about a match, and why ours stands (`note`). `match_id` must be a registered game's |
| `objective_kind` | `raw_objective_id` | `name` (bulk-endpoint name, unique), `kind`, `raw_objective_lane` ∈ 1, 3, 4 or NULL. An unknown raw id fails to load into `objective` because of the foreign key |

**Game status rules** (CHECKs on `game`, plan §9):

| Status | match_id | Teams | Note | Counts in |
|---|---|---|---|---|
| `pending_api` | required | optional | — | coverage only |
| `eligible` | required | **both required** | — | all stats |
| `eligible_no_sides` | required | optional | — | player and hero stats only |
| `forfeit` | **must be NULL** | optional | — | series result only (via `awarded_winner`) |
| `unavailable` | optional | optional | — | coverage only |
| `rejected` | optional | optional | required | nothing |

## Derived tables

These tables are rebuilt from the raw archive on every `build`. Field sources refer to the
`/v1/matches/{id}/metadata` payload ([research/deadlock-api.md](research/deadlock-api.md) §3).

### `match`: one row per archived match

| Column | Unit / values | Source and meaning |
|---|---|---|
| `match_id` | id | `match_info.match_id` |
| `start_time` | UTC timestamp | `match_info.start_time` (unix seconds) |
| `duration_s` | s, > 0 | `match_info.duration_s` |
| `raw_winning_team`, `winning_side` | 0/1, side | `match_info.winning_team` |
| `match_mode`, `game_mode` | raw enums | 2 = PrivateLobby, 1 = Normal (enrichment validation) |
| `patch_id` | FK, nullable | Latest gameplay patch with `effective_utc ≤ start_time`; NULL = before the first known patch (§11 "Patch of a match") |
| `has_pauses` | bool | `match_pauses` is non-empty |

### `match_side`: two rows per match

`(match_id, side)`, `raw_team`, `team_id`. `team_id` is NULL in `eligible_no_sides` games.

### `player_match`: twelve rows per match

| Column | Unit | Source and meaning | Feeds (§11) |
|---|---|---|---|
| `account_id`, `player_slot` (1–12) | id | `players[]` | — |
| `raw_team`, `side`, `team_id` | | `players[].team`; team from `match_side` | team rollups |
| `hero_id` | id | unique per match | pick rate, hero win rate |
| `raw_assigned_lane`, `lane` | raw integer, canonical | `assigned_lane` (reference only); `lane` observed from `match_paths`, NULL if unclear | lane stats |
| `kills`, `deaths`, `assists` | count | **top-level** values, which agree with `death_details` (plan §4) | KDA |
| `net_worth` | souls | top-level `net_worth` | Souls, souls/min |
| `last_hits`, `denies`, `level` | count | top-level | |
| `damage`, `healing` | HP | last `stats[]` sample `player_damage`, `player_healing`; NULL if there is no sample | Damage, healing |
| `abandoned_s` | s, > 0 or NULL | `abandon_match_time_s` (0 → NULL) | Excluded from per-minute rates |
| `mvp_rank` | 1–3 or NULL | `mvp_rank` (0 or absent → NULL) | The game's own MVP and next two; not in payloads before January 2026. `v_match_mvp` picks each counted match's MVP from it, else estimates |

There is deliberately **no per-player objective damage**. `objectives[].player_damage` carries
no player id (plan §4, PLAN-4).

### `snapshot`: one row per player per stats sample

Samples are taken at 180, 360, 540, 720 and 900 s, then every 300 s, plus one at the end. **There
is no 600 s sample**, so "at 12:00" uses `t_s = 720`. Columns: `net_worth`, `kills`, `deaths`,
`assists` (required); `last_hits`, `denies`, `level`, `player_damage`, `player_healing`,
`boss_damage` (nullable). `last_hits` is NULL for every row today: samples carry `creep_kills`
and `neutral_kills`, whose sum is not the top-level `last_hits`. `boss_damage` is kept for validation but **not exported** until its
meaning is understood (it does not equal the objective totals: 30,505 vs 39,995 for amber in
match 152324662).

### `objective`: 26 rows per match (13 per side)

| Column | Meaning |
|---|---|
| `raw_objective_id`, `raw_team` | Raw payload values. `raw_team` is the **owner**, which is the side that lost the objective |
| `lost_by_side`, `taken_by_side` | Derived from `raw_team`; always different |
| `kind`, `raw_objective_lane`, `lane` | From `objective_kind`: Tier1 = guardian, Tier2 = walker, BarrackBoss = base_guardian, TitanShieldGenerator = shrine, Titan = patron_phase, Core = patron |
| `destroyed_s` | NULL = never destroyed (raw 0) |
| `first_damage_s` | NULL = never damaged (raw 0) |
| `player_damage`, `creep_damage` | Damage dealt **to** this objective, at objective grain |

Primary key: `(match_id, raw_team, raw_objective_id)`.

### `mid_boss`, `death`, `pause`, `hero`, `roster_spell`

| Table | Key | Columns |
|---|---|---|
| `mid_boss` | (`match_id`, `kill_index`) | `t_s`, raw and side values for killer and claimer (`team_killed`, `team_claimed`) |
| `death` | (`match_id`, `account_id`, `death_index`) | `t_s`, `killer_slot` (0 = non-hero unit), `time_to_kill_s` (raw −1 = not recorded → NULL), `death_duration_s`, death position |
| `pause` | (`match_id`, `pause_index`) | `t_s`, `duration_s` (0 = unpause/ready event), `player_slot` |
| `hero` | `hero_id` | `name`, `class_name` from the pinned `data/assets/heroes.json`; `image_small_url` is unused and always NULL: which pinned image a document refers to is decided by the export ("Hero art" below) |
| `roster_spell` | (`team_id`, `account_id`, `first_match_id`) | One contiguous stint of a player on a team: first/last match and start time, `games`. Built from `eligible` games in start order; an appearance for another team ends the stint (A, B, A = three rows) |

### DuckDB note for loaders

DuckDB rejects an `UPDATE` of a row that another table references through a foreign key, even
when the key does not change. Load tables in the order of `dlns.db.TABLES` and insert final rows.
Do not patch rows after insertion.

## Views

| View | Grain | Purpose |
|---|---|---|
| `v_match_scope` | match | Matches whose game is `eligible` or `eligible_no_sides`, with scope keys. `region` comes from the series; an ungrouped game takes its event's only region, else NULL. `stage` is NULL for ungrouped games. Also the **denominator of pick rate**. `drafted` is 1 when the match has rows in `draft` (the **denominator of ban rate**), else 0 |
| `v_hero_ban_facts` | ban × match | One row per ban in a counted match: `match_id`, `hero_id`, `side` (the banning side), scope keys, and `team_id` (`match_side.team_id` of the banning side; NULL for `eligible_no_sides`) |
| `v_player_match_facts` | player × match | → `facts/player_match.json` |
| `v_hero_match_facts` | hero × match | → `facts/hero_match.json` |
| `v_team_match_facts` | team × match (`eligible` only) | → `facts/team_match.json` |
| `v_first_guardian` | match | Destroyed guardian with the smallest `destroyed_s` and its `taken_by_side`; no row if both sides took one in that second |
| `v_side_souls_720` | side × match | Team souls at the 720 s snapshot |
| `v_side_max_deficit` | side × match | Largest `(opponent − own) / combined` souls share over complete snapshots |

### Fact columns and the metrics they feed

Every fact row carries these **scope keys**: `status`, `event_id`, `region`, `stage`,
`series_id`, `patch_id`, plus `side` (and `team_id` where relevant). "Last N events" is resolved
through `dimensions.events[].order`.

| Facts file | Columns | Metrics (§11) |
|---|---|---|
| player_match | `games`, `wins` | games, win rate (+ Wilson) |
| | `kills`, `deaths`, `assists` | KDA = (Σk + Σa) / max(1, Σd) |
| | `net_worth`, `last_hits`, `denies`, `damage`, `healing`, `duration_s` | per-minute rates = Σ stat / (Σ duration_s / 60). Rows with `abandoned = 1` are excluded, and rows with a NULL stat leave both terms |
| | `mvp`, `mvp_estimated` | match MVPs (Σ `mvp`), of which our estimate (Σ `mvp_estimated`) |
| | all | percentile (rank among players with ≥ 10 games) |
| team_match | `games`, `wins`, `side` | team win rate, side win rate, standings and series inputs |
| | `objective_damage` | objective damage (team level only) |
| | `first_guardian`, `first_guardian_decided` | first guardian rate = Σ first_guardian / Σ decided |
| | `mid_boss_claims`, `match_mid_boss_claims` | mid boss control = Σ claims / Σ match claims |
| | `soul_lead_720` | soul lead at 12:00 = mean over non-NULL rows |
| | `comeback_wins`, `comeback_decided_wins` | comeback rate = Σ comeback_wins / Σ comeback_decided_wins (threshold 10% [A]). A win is decided when a comeback was seen, or when every expected snapshot (`v_expected_snapshot`: 180, 360, 540, 720, 900 s, every 300 s, and the end) has all 12 players; otherwise it is in neither |
| | `objectives_taken`, `objectives_lost`, `guardians_taken` | objective habits |
| hero_match | `picks`, `wins`, `side`, `status` + `scope_matches` | pick rate, hero win rate (see below) |

**Pick rate side rule** (PLAN-13). With no side filter: Σ `picks` over all rows ÷ count of
`scope_matches`. With a side filter: Σ `picks` where `side` matches and `status = 'eligible'`
÷ count of `scope_matches` with `status = 'eligible'`. Tested with heroes 25 and 67 in
`tests/db/test_facts.py`.

## JSON contracts

All schemas are JSON Schema 2020-12. Each has an `$id` under
`https://aleon143.github.io/deadlock-night-shift/contracts/`, which is also where the site
publishes them. Each also has an `x-export-path` annotation with the file it describes. Tests
resolve `$ref`s through an offline registry (`dlns.contracts`). Every document
carries `schema_version` (`1.x.y`; a breaking change bumps the major version).

### Unavailable is not zero

A value that may be missing is an object `{ "value": …, "unavailable_reason": … }`:

- `value: null` **requires** `unavailable_reason`;
- a real value **forbids** `unavailable_reason`, so `{ "value": 0, "unavailable_reason": … }` is invalid.

Reasons are listed in `defs.schema.json#/$defs/unavailable_reason`: `not_recorded`,
`no_snapshot`, `lane_unclear`, `patch_unknown`, `no_sides`, `not_destroyed`, `not_damaged`,
`no_games`, `no_data_source`, `withheld_unvalidated`, `pending_api`, `not_applicable`.

In the facts files, which are compact row data, a measure is simply `null` when not recorded. The
column descriptions say which columns can be null.

### Shared definitions (`defs.schema.json`)

| Def | Meaning |
|---|---|
| `match_id`, `account_id`, `hero_id`, `team_id`, `event_id`, `series_id`, `game_key`, `patch_id` | Identifiers |
| `side`, `lane`, `objective_kind`, `game_status`, `fact_status`, `series_status`, `series_format`, `region`, `stage`, `event_kind` | Enums, matching the SQL CHECKs |
| `maybe_number`, `maybe_integer`, `maybe_lane`, `maybe_side`, `maybe_patch` | Nullable values with a reason |
| `stat` | `{value, n, unavailable_reason?}`: a value with its sample size (games actually used) |
| `rate` | `{value 0–1, numerator, denominator, interval, low_sample, unavailable_reason?}`. A null value forces a null interval |
| `wilson_interval` | `{low, high, level: 0.95}` |
| `scope`, `scope_dimensions` | The applied finite scope (null = unfiltered) and the values a filter can take |
| `team_ref`, `player_ref`, `hero_ref`, `event_ref`, `patch_ref` | Display references. `player_ref.name_source` ∈ curated, steam, account_id |
| `game_summary`, `series_summary`, `standings_row`, `standings_group`, `top_performer`, `hero_pick_row` | Reused page fragments |
| `payload_base` | `schema_version`, `generated_at`, `page`, `scope`: required in every page payload |

`series_summary.result_source` is `awarded` (official), `inferred` (completed series that met
the format's win condition) or `none` (unresolved: excluded from records, standings and
head-to-head).

### Files

| Contract | Exported file | Content |
|---|---|---|
| `facts-player-match` | `facts/player_match.json` | `dimensions` + one row per player per counted match |
| `facts-team-match` | `facts/team_match.json` | one row per team per `eligible` match |
| `facts-hero-match` | `facts/hero_match.json` | one row per hero per counted match, plus `scope_matches` |
| `page-home` | `pages/home.json` | latest series; `current_events`: standings of every event in the newest event's ISO week (by `start_date`), newest first (only the newest event when it has no `start_date`); `current_event`: the newest event (the first of `current_events`), kept for compatibility; top performers (newest event), hero pick leaders, coverage line |
| `page-matches` | `pages/matches.json` | every counted match: date, event, stage, series score, teams, winner, duration, patch, heroes |
| `page-match` | `pages/match/{match_id}.json` | header, series strip, two sides with scoreboards and totals, souls lead points (amber − sapphire), win probability (frozen model, amber's chance at 0:00 and each snapshot before the end) and up to 3 key moments (largest swings ≥ 10 points, with the kills, structures and mid boss claims in each stretch, and the favoured side's top 3 players), objectives (sorted by destruction time), first guardian, mid boss, pauses |
| `page-players` | `pages/players.json` | per player: record, win rate, KDA, souls/min, damage/min, low-sample flag |
| `page-player` | `pages/player/{account_id}.json` | teams history, record, averages, hero pool, form by event, teammates, match history |
| `page-heroes` | `pages/heroes.json` | per hero picked: picks, pick rate, win rate, KDA, souls/min, damage/min, low-sample flag, plus the pick-rate denominator |
| `page-hero` | `pages/hero/{hero_id}.json` | record (picks, pick rate, win rate), averages, trend by patch and by event, top players (minimum games), recent matches, and `art` (card, background, accent colour; see "Hero art") |
| `page-teams` | `pages/teams.json` | per team: aliases, record, series record, last played |
| `page-team` | `pages/team/{team_id}.json` | aliases, record, roster and roster history, series, hero pool, objective habits, comebacks and throws (win probability), side split, head-to-head |
| `page-event` | `pages/event/{event_id}.json` | standings per region, series, ungrouped games, top performers, hero picks |
| `page-head-to-head` | `pages/h2h/{team_a}--{team_b}.json` | one page per pair of teams that met in an `eligible` game, ids in sorted order: series record (counted results), game record, every series between them, stat comparison over their eligible games against each other |
| `page-series` | `pages/series/{series_id}.json` | one page per registered series: summary and games, `cutoff` (first game start; `null` only when upcoming; else the event's start boundary), head-to-head before the cutoff (earlier series cut at it), per team recent form (last 5 series before the cutoff), stats window, roster with hero pool and per-minute stats in that window |
| `page-glossary` | `pages/glossary.json` | per metric: definition, formula, unit, eligible statuses, facts columns, threshold, availability (ban rate: available, from SLMN.GG drafts) |
| `page-coverage` | `pages/coverage.json` | counts per status overall and per event, diagnostics, every game not in stats with its reason |
| `source-notes` | `pages/source_notes.json` | matches where an outside source (dlns-stats) disagrees with the registry (`data/nightshift/source_notes.csv`): source, link to the match there, the note, and the game's event, series, teams per side and start; `in_stats` says whether the match page exists |
| `page-leaderboards` | `pages/leaderboards.json` | per glossary player metric: top players by average (games threshold) and by total; top single-game records linking to their match (match-level: duration, biggest win-probability swing, biggest comeback with both teams); `match_swings` (each match's biggest swing), `match_comebacks` (each eligible match's comeback value and teams) and player and hero directories for recomputed scopes |
| `page-ratings` | `pages/ratings.json` | team Elo ratings (illustrative, not predictive): method (start 1500, K = 32, eligible games replayed), per team rank, current rating, games, wins, peak, last change, last played and the full history (match, start, event, series, opponent, result, before, after, opponent's rating before), highest rating first |
| `search-index` | `search/index.json` | every searchable entity with a page: kind, id, name, aliases (Steam name and account id for players, every `team_aliases.csv` name for teams), detail line |
| `exports-index` | `index.json` | every other exported file: path, contract, `schema_version`, schema URL (the contract's `$id`) |

Page payloads are computed for the default scope and may contain display-ready numbers. Other
scopes are recomputed in the browser from the facts files.

### Versions

Every exported file carries `schema_version` (`defs.schema.json#/$defs/schema_version`), the
semantic version of the contract set, currently `1.10.0` (`SCHEMA_VERSION` in
`src/dlns/export/common.py`). The site publishes every schema at its `$id`
(`/contracts/<name>.schema.json`) and lists the files in `index.json`.

| Change | Bump | Examples |
|---|---|---|
| Descriptions, examples or docs only; files unchanged | patch (`1.0.x`) | clearer field description |
| Additive: readers that ignore unknown fields keep working | minor (`1.x.0`) | new contract or file, new optional field, new enum value |
| Breaking: a field is removed, renamed, retyped or changes meaning | major (`2.0.0`) | every `$id` moves with it and the `schema_version` pattern changes |

Bump `SCHEMA_VERSION` and the pattern in `defs.schema.json` together, in the same PR as the
contract change, and note it in the review log.

History: `1.0.0` (phases 1–4); `1.1.0` (phase 5) adds the `source-notes` and `page-ratings`
contracts and files; `1.2.0` (hero art) adds the required `art` object to `page-hero` and fills
`hero_ref.portrait`, which was always `null` before (its type is unchanged); `1.3.0` (team logos)
adds the required `team_ref.logo` (string or `null`) to every document that names a team;
`1.4.0` (SLMN.GG bans) adds `unavailable_reason` `no_draft` and, all required: `drafted` on
`facts-hero-match` `scope_matches` and its new `ban_rows` (one row per ban, no team id);
`drafted_matches` and per-row `bans` and `ban_rate` on `page-heroes`; `bans`, `ban_rate`,
`drafted_matches` in `page-hero` `record` and the new `banned_by` (top 5 teams); `draft`
(`null` or `{ordered, entries[{order, side, kind, hero}]}`) on `page-match`; `bans`
(`drafted_games`, `made`, `against`, top 5 heroes each) on `page-team`; `totals.drafted` on
`page-coverage`; `1.5.0` (week standings) adds the required `current_events` to `page-home`
(every event in the newest event's ISO week, newest first) and keeps `current_event` unchanged
for compatibility; `1.6.0` (F18 win probability) adds the required `win_probability`
(maybe object: model name and version, points `{t_s, amber, lead}`) and `key_moments` (at most 3)
to `page-match`, the `biggest_swing` record and its `match_swings` (per match, for scoped
recomputation) to `page-leaderboards`, and the unit `percentage_points` to records and glossary
entries. See [winprob.md](winprob.md). `1.7.0` (comebacks and throws) adds the
`biggest_comeback` record (unit `percent`: the losing team's highest win chance; the winner's
lowest is `100 - value`), a required `teams` on every record entry (`{came_back, threw}` team
refs for `biggest_comeback`, `null` otherwise), `match_comebacks` (per eligible match with a win
probability, for scoped recomputation) to `page-leaderboards`; the required
`comebacks_and_throws` (`games`, `comebacks`, `throws`, `biggest_comeback` and `biggest_throw`
as `{match_id, chance, opponent}` or `null`) to `page-team`; and the unit `percent` to glossary
entries. `1.8.0` (player credit) adds the required `top_players` (1 to 3 of `{player, hero, kills,
assists, souls}`, the favoured side's) to every `page-match.key_moments` entry. `1.9.0` (MVPs) adds, all required: `mvp`
(`{player, hero, side, source}`, `source` `game` or `estimated`) to `page-match`; `mvp`
(`{player, team, match_mvps, games, estimated}` or `null`) to every series summary; `mvps`
(`match`, `match_estimated`, `series`, `series_estimated`) to `page-player`; `mvp` and
`mvp_estimated` (0 or 1) to every `facts-player-match` row; the board `mvps` (total only) and
`estimated` on every ranking entry (`null` on other boards) to `page-leaderboards`. `1.10.0`
(event recap) adds the required `recap` to `page-event`: `regions` (`{region, final, mvp}`; `final`
is `{series_id, winner, loser, score}` or `null`, `mvp` the series MVP's fields plus `heroes`,
`kills`, `deaths`, `assists` over the team's series games, or `null`), `biggest_comeback` (`{match_id, chance,
team, opponent}` or `null`) and `best_games` (`{record_id, value, tied, match_id, player, hero}`
for kills, damage and healing).

### Bans and drafts

Drafts come from the reviewed registry file `drafts.csv` (SLMN.GG, see the `draft` table above).
A match is *drafted* when it has rows there. Ban rate = bans / drafted matches in scope: one
denominator per scope, the same for every hero row, and unavailable (`no_draft`) when no match in
scope is drafted. A ban counts for the side that made it, so under a side filter an
`eligible_no_sides` game leaves both numerator and denominator. Heroes banned but never picked in
a scope still get a heroes row (picks 0, win rate unavailable) and a hero page. Team ban numbers
(`page-team` `bans`, `page-hero` `banned_by`) use `eligible` games only: the banning side's team
is known there. A hero page's ban count therefore covers every drafted game, while a team page
counts only the games with team records, and each is labelled with its own number.
`page-match` `draft.entries` follow the CSV order (order, then side, kind, hero); `ordered` is
false, and every `order` null, when SLMN.GG gave no pick order, in which case the entries group
bans and picks per team.

### Hero art

Official hero art (Valve's, served by deadlock-api) is pinned in `data/assets/heroes/<hero_id>/`
([build.md](build.md), "Heroes") and copied by the export into `heroes/<hero_id>/` of its output
directory, which the site serves as `data/`. Three fields refer to it:

| Field | File | Image |
|---|---|---|
| `hero_ref.portrait` (every document that names a hero) | `data/heroes/<id>/portrait.webp` | 128 × 128 portrait, the upstream file |
| `page-hero` `art.card` | `data/heroes/<id>/card.webp` | 280 × 380 hero card, the upstream file |
| `page-hero` `art.background` | `data/heroes/<id>/background.webp` | background scaled to 1280 px on its longest side, re-encoded (has transparency) |

**Path convention.** A path is *site-relative*: it has no leading slash and no host, and starts
with `data/`, the directory the site serves the export from. A reader joins it onto the site's
base URL: in the site that is `href(path)` or `assetHref(path)` (`site/src/lib/nav.ts`), which
gives `/deadlock-night-shift/data/heroes/15/portrait.webp` on GitHub Pages. This differs on
purpose from `dataUrl(path)` and from the paths in `index.json`, which are relative to the
`data/` directory itself (`pages/home.json`): strip the `data/` prefix to get a path of that
kind.

A field is `null` when no copy of that image is pinned (the hero has none upstream, or the
export ran without the pinned directory); the site then shows the hero's name only. A path is
only ever written when its file was copied in the same export, and only the images some document
refers to are copied. `art.accent` is the hero's colour as `#RRGGBB` (deadlock-api's
`colors.style_hex`) or `null`; it does not depend on the images.

The images follow no contract, so `index.json` lists the JSON documents only.

### Team logos

Each team's own mark (22 via [dlns-stats](https://dlns-stats.co.uk); AUSKR, Yfp, Ntmr and Pulsar Esports via
Liquipedia; Kastalia via its X account) is pinned in `data/assets/teams/<team_id>.webp` (at most 128 px, transparency kept) with a
`manifest.json` keyed by team id (`source_url`, `page_url`, `credit`, `sha256`, `width`,
`height`). The curated source list is `data/nightshift/team_logos.csv`; `tools/refresh_assets.py
team-logos` downloads it. The export copies the manifest-listed logos that documents refer to into
`teams/<team_id>/logo.webp` of its output directory and fills one field:

| Field | File |
|---|---|
| `team_ref.logo` (every document that names a team) | `data/teams/<team_id>/logo.webp` |

The path convention and `null` rule are those of hero art above: site-relative, written only when
the file was copied in the same export. `null` means no logo (no rights or no confident match, e.g.
Requiem is skipped on purpose), and the site shows the team's letter badge.
Marks are shown on `--surface-2` so white and grey ones stay visible on the dark theme.

### Examples

`contracts/examples/<contract>.json` holds one valid document per contract, built from real
match **152324662** (Night Shift #06 APAC, AUSKR amber vs Team Focus sapphire, sapphire won in
2591 s, amber took the first guardian at 442 s; real K/D/A, souls, damage, snapshots, objectives,
mid boss and pauses). These documents are fixtures, so they are honest about what we don't know:

- player names are account ids (`name_source: account_id`);
- the patch is unavailable (`patch_unknown`);
- lanes are the observed ones (see `research/lane-mapping.md`);
- the series is `unresolved` (game 2 is not registered).

Every rate there has n = 1 and is flagged `low_sample`.

`page-head-to-head` and `page-series` show several series, so their examples come from the site
fixture instead (`site/tests/fixtures/data`, real Night Shift weeks 3 and 4): Abrahams vs Buff
Enjoyers, and the week 4 EU finals with its recent form and rosters.
