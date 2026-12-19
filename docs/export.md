# JSON export

`dlns.export` turns the DuckDB database into the JSON files the site reads: the additive facts
files and one payload per page. For any filtered scope, every ratio, Wilson interval, percentile
and low-sample flag is computed in the browser by `site/src/lib/metrics.ts` (plan §7, "Filtering
model") from the facts files. The pages that show rates (home, event, players, player, teams,
team) also carry the **default scope's** numbers, so they render without JavaScript. Those come
from `dlns.export.metrics`, a line-for-line mirror of `metrics.ts` run on the very rows the facts
files hold (same sums, same order of operations, same Wilson constant and unavailable reasons).
A formula changes in both files or in neither.

```
python -m dlns.export --db build/dlns.duckdb [--out site/public/data] \
    [--generated-at 2026-12-16T06:00:00Z] [--steam-names data/assets/steam_names.json] \
    [--hero-art data/assets/heroes] [--heroes data/assets/heroes.json] \
    [--team-logos data/assets/teams]
```

`--hero-art` is the directory of pinned hero images and `--heroes` the pinned hero file (read for
the accent colours). Both are optional inputs: without the directory every `portrait`, `art.card`
and `art.background` is `null`, without the file every `art.accent` is. The export copies the
images its documents refer to (and no others) into `<out>/heroes/<hero_id>/`, replaces changed
ones and removes stale ones; they are not listed in `index.json`. Paths and their convention are
in `docs/schema.md`, "Hero art".

`--team-logos` is the directory of pinned team logos, also optional: without it every
`team_ref.logo` is `null`. The export copies the logos listed in its `manifest.json` that
documents refer to into `<out>/teams/<team_id>/logo.webp` and removes stale ones (`docs/schema.md`,
"Team logos").

The database is opened read-only. The exit code is 0 on success, 1 when a document breaks its
contract (nothing is written) and 2 when the database file is missing.

## Files

The paths come from each contract's `x-export-path` annotation (`docs/schema.md`, "Files").

| File | Contract | Source |
|---|---|---|
| `facts/player_match.json` | `facts-player-match` | `v_player_match_facts`, ordered by match, account |
| `facts/team_match.json` | `facts-team-match` | `v_team_match_facts`, ordered by match, side |
| `facts/hero_match.json` | `facts-hero-match` | `v_hero_match_facts` and `v_match_scope` (`scope_matches`) |
| `pages/matches.json` | `page-matches` | every counted match, newest first |
| `pages/match/{match_id}.json` | `page-match` | one page per counted match |
| `pages/coverage.json` | `page-coverage` | every registered game |
| `pages/source_notes.json` | `source-notes` | `source_note` (from the optional `data/nightshift/source_notes.csv`) with each note's game |
| `pages/glossary.json` | `page-glossary` | `src/dlns/export/glossary.json` (plan §11) |
| `pages/home.json` | `page-home` | latest series, newest event's standings and top performers, hero pick leaders, coverage counts |
| `pages/event/{event_id}.json` | `page-event` | one page per registered event, with or without counted matches |
| `pages/players.json` | `page-players` | one row per player with a counted game |
| `pages/player/{account_id}.json` | `page-player` | one page per player with a counted game |
| `pages/heroes.json` | `page-heroes` | one row per hero with a counted pick |
| `pages/hero/{hero_id}.json` | `page-hero` | one page per hero with a counted pick |
| `pages/teams.json` | `page-teams` | one row per team with an `eligible` game or a series |
| `pages/team/{team_id}.json` | `page-team` | one page per team of the teams list |
| `pages/h2h/{team_a}--{team_b}.json` | `page-head-to-head` | one page per pair of teams in the team facts (met in an `eligible` game) |
| `pages/series/{series_id}.json` | `page-series` | one page per registered series |
| `pages/leaderboards.json` | `page-leaderboards` | player facts rows (both counted statuses) |
| `pages/ratings.json` | `page-ratings` | team facts rows (`eligible` games only) and match start times (`v_match_scope`) |
| `search/index.json` | `search-index` | players with a counted game, teams of the teams list with `team_alias`, picked or banned heroes, registered events, counted matches |
| `index.json` | `exports-index` | every file above written by this export, by path (written last, validated like the rest) |

The facts rows are the view rows selected with `*`. The contracts forbid extra columns, so a
drift between the SQL and a schema fails the export instead of shipping. Every facts file
carries the same `dimensions` block, which also appears in `pages/matches.json`. The block holds
the events, regions, stages and patches that at least one counted match has. Events carry
`order` (0 = oldest) for "last N events".

## Page rules

| Topic | Rule |
|---|---|
| Teams | Named only for `eligible` games. An `eligible_no_sides` match has `team: null` on both sides of its match page, and `amber`/`sapphire` are `null` in the matches list, even when the registry row guesses teams |
| Series score | Eligible game wins of the whole series, from `dlns.registry.series_result.eligible_game_winners`. The same score is shown on every game's row. It is keyed by the registry's `team_a`/`team_b`, not by side (team A plays sapphire in about two games out of five), so `series.team_a` and `series.team_b` name the teams next to the score, the same shape as `series_summary`. Named team refs rather than scores keyed by team id: a fixed shape types cleanly in the site, and an `eligible_no_sides` row (no `amber`/`sapphire` team) can still show whose score is whose |
| Series strip | Every registered game of the series in game-number order. Each game names its `winner` team directly, so no side-to-team mapping is needed. A winner (team) is named only for `eligible` games. The winning side is also given for `eligible_no_sides` games. Ungrouped games have an empty strip |
| VOD | The game's VOD, else the series VOD |
| Souls lead | Team net worth at each snapshot where all six players of both sides were recorded, with `lead` = amber − sapphire. A partial snapshot would show a false swing, so it is left out |
| Objectives | Destroyed objectives first, in destruction order. The others follow, by first damage, then owner and raw id. Missing values: `not_destroyed`, `not_damaged`; objectives without a lane: `not_applicable` |
| First guardian | From `v_first_guardian`. With no guardian destroyed the reason is `not_destroyed`. When both sides took one in the same second (no first) the reason is `not_applicable` |
| Player values | Missing `damage`/`healing` (no stats sample) → `no_snapshot`; missing observed lane → `lane_unclear`; unknown patch → `patch_unknown` |
| Player names | Curated handle from `players.csv` (`curated`), else the pinned Steam name (`steam`), else the account id (`account_id`) |
| Default scope | Entity pages are computed for all counted games (`scope.label` "All events"); an event page's scope is its event. Other scopes are the site's job (`metrics.ts` on the facts) |
| Statuses | Players and heroes count `eligible` and `eligible_no_sides` games. Teams, side splits, standings and head-to-head count `eligible` games only. Team names (player `current_team`, `teams`, match history `team`/`opponent`, top performer `team`) appear only for `eligible` games. No page carries a side filter, so the side rule (drop `eligible_no_sides`) never applies to a payload |
| Rates | Low-sample threshold 10 games (picks for heroes); pick rate has none. Wilson 95% intervals, except mid boss control (claims in a game are not independent trials). Denominators: win rate = games; hero win rate = picks; pick rate = counted matches of the page's scope; first guardian = `first_guardian_decided` games; mid boss control = all mid boss claims in the team's games; comeback rate = `comeback_decided_wins`. Per-minute rates drop abandons and missing values from both terms, and `n` counts the rows used |
| Standings | Per region of the series (vocabulary order, unstated region last). Series W–L only from series with a counted result (`dlns.registry.series_result`: awarded, or inferred from a completed series); game W–L from the series' `eligible` games, which count even when the series is unresolved. Ranked by series wins, game difference, game wins; ties share a rank and are listed by name |
| Series list | `series_summary`: `result_source` is `awarded`, `inferred` or `none` (unresolved); `first_start_time` is the earliest game with match data. Home lists the 8 most recently started series; a team page lists its series newest first, unplayed last |
| Current event | Home's current event is the newest event with a counted match (last of `dimensions.events`); its standings and top performers are shown |
| Top performers | For `kda`, `souls_per_min`, `damage_per_min`, `healing_per_min`: the top 3 players of the event with at least 2 games there (players play 2–4 games a week, so the season threshold of 10 would leave every event empty) and an available value; ties go to more games, then the lower account id. `team` is the team of the player's latest `eligible` game in the event |
| Hero picks | Event: every hero picked in the event. Home: the 10 most picked heroes over all counted matches. Most picks first, then wins, then hero id |
| Player | `current_team` and `teams` from `roster_spell` (most recent first). Hero pool most games first; form per event, oldest first; teammates = same side of the same counted match (so `eligible_no_sides` games count), most games first; match history newest first |
| Hero | Heroes list most picks first, then wins, then hero id; `scope_matches` = counted matches (pick-rate denominator). Hero page: `by_patch` (unknown patch first, then oldest patch first) and `by_event` (oldest first) list only patches and events with a pick, each with the counted matches of that patch or event as pick-rate denominator; `top_players` = players with at least 3 games on the hero (`top_players_min_games`: a player rarely plays one hero 10 times), most games first, then wins, then account id; `recent_matches` = the 20 newest games with the hero |
| Team | `current_roster` = the players of the team's latest `eligible` game, with the games of their current spell; `roster_history` = every spell, most recent first. Hero pool = picks by the team's players in `eligible` games. Head-to-head: game W–L from the team facts (ungrouped eligible games included), series W–L from counted results; most games first |
| Head-to-head | Teams in team id order (`team_a` < `team_b`). Series record from counted results only, `unresolved` counts the rest; game record from the team facts (ungrouped eligible games included). Series newest first, unplayed last. Comparison = `summarize_team_rows` over each team's eligible games against the other |
| Series page | `cutoff` (exclusive): the series' `first_start_time` when any game has match data. `null` (everything counts) only for a genuinely upcoming series: no registered game, status `scheduled` or `in_progress`, and its event's start is the newest of all events. Any other series without match data (completed with missing payloads, or never played in an older event) gets its event's start boundary: the earlier of the registry `start_date` (00:00 UTC) and the first start of any game of the event with match data, the more conservative of the two. Every event has a `start_date` (`NOT NULL`), so such a series always has a boundary and its history is never unrestricted. Head-to-head = earlier series between the two that started before the cutoff, each cut at the cutoff (`SeriesRecord.as_of`): games starting at or after it, and data-less games numbered after the first such game, are dropped from score, result and strip, and a series cut that way is shown `in_progress` with no counted result; game record from games before the cutoff. Recent form = each team's last 5 series started before the cutoff, newest first, from its point of view (`won`, `lost`, `unresolved`), cut the same way. Roster = the team's players in this series' eligible games, else in its latest eligible game before the cutoff (`roster_source`). Each player's numbers (`summarize_player_rows`, any team, every counted game) and hero pool cover the window from the oldest recent-form series' start to the cutoff; without recent form the window is empty and the values are `no_games` |
| Leaderboards | Boards for `games`, `win_rate`, `kda`, `souls_per_min`, `damage_per_min`, `healing_per_min`. Average = the `summarize_player_rows` metric for players with at least 10 games (`min_games_default`); total = Σ of the facts column (`games`, `wins`, `net_worth`, `damage`, `healing`) over the rows that recorded it, no threshold; games has no average and KDA no total (`null`). Players without a value are not ranked and are counted in `unranked`. Order: value descending, more games, lower account id; competition ranks (ties share a rank); top 25. Win-rate entries carry the Wilson interval; `n` is the observations behind the value (games for win rate; rows that recorded the stat, abandons excluded from per-minute rates, for the others). `low_sample` = `n < 10`, independent of the `min_games` eligibility threshold (which counts games) |
| Records | Single player-match values of kills, deaths, assists, souls, damage, healing, last hits and denies, and match duration (one value per match, `player`/`hero` null); highest first, ties by match id then account id; top 10; rows without the stat are counted in `unrecorded`. The site's island (`site/src/lib/leaderboards-model.ts`) applies the same rules to other scopes and is tested to reproduce this file from the facts |
| Ratings | Team Elo, illustrative, not predictive (`dlns.export.elo`, glossary `elo`). Every `eligible` game (the team facts; `eligible_no_sides` games have no teams) is replayed once in `start_time` order, ties by match id. A team enters at 1500 on its first game; after each game the winner gains and the loser loses `32 × (1 − E)`, with `E = 1 / (1 + 10^((R_loser − R_winner) / 400))` the winner's expected score; no margin of victory, so every game is zero-sum. Full precision in the replay, two decimals in the file. `peak` = highest rating held, the 1500 start included; `last_change` = `after − before` of the latest game; `rank` = competition rank by rating (equal ratings share it); teams by rating, then team id; `history` oldest first, each step with the opponent's rating before the game so the site can recompute it (`site/src/lib/ratings.ts`, `payload-parity.test.ts`). Regions rarely meet, so the page says ratings compare best within a region. The team page reads its history from this file at build time |
| Search | Players: name per "Player names", aliases = pinned Steam name and account id (minus the name); `detail` = current team. Teams: display name, aliases = every `team_alias` name; heroes (every hero with a page: picked or banned), events (`detail` = start date) and matches (`name` "Match <id>", `detail` = event and amber vs sapphire teams for `eligible` games). Entries by kind (player, team, hero, event, match), then id. Heroes link to `hero/<id>/` (the heroes slice) |
| Coverage | Counts every status per event and overall. Every game that does not reach `v_match_scope` is listed with a reason: the registry note, else a default for its status, plus `last fetch error: …` when `fetch_state.csv` recorded one. Diagnostics list each series without a counted result and the series-result rule's reason. `last_sync_utc` is `null` because the database does not record sync times |
| Source notes | One entry per `source_note` row: where an outside source disagrees with the registry about a match (owner 2026-12-18: keep ours, say so). Each carries the link to the match on the source (`https://dlns-stats.co.uk/matches/{match_id}`), the note, and the game's event, series, game number and teams per side as the registry has them; `start_time` is null without match data; `in_stats` = the match is in `v_match_scope` (its match page exists). Newest match first, matches without data last. The match page shows the note under its header; the coverage page lists every note |

## Steam names

`--steam-names` points at the file `tools/refresh_assets.py steam-names` pins (format and reader in `dlns.build.steam_names`: `{source, fetched_at, names: {"<account_id>": "<name>"}}`). The file is optional: when
it is missing, players without a handle show their account id. A malformed file fails the
export, because it would silently rename players.

## Guarantees

- **Validated before written.** Every document is checked against its contract
  (`dlns.contracts`, offline `$ref` resolution, format checking on) before the first file is
  written. A failure names the contract, the file and the JSON pointer of the error, e.g.
  `page-glossary in pages/glossary.json at /entries/1/unit: 'furlongs' is not one of [...]`.
- **Deterministic.** The same database gives the same bytes. Rows are ordered in SQL, keys are
  sorted, timestamps are formatted as UTC in SQL (whatever the session time zone), NaN is
  refused and every file ends with a newline. An object or array that holds only scalars is
  written on one line, so each facts row is one diff line. `generated_at` comes from
  `--generated-at`, else `SOURCE_DATE_EPOCH`, else the clock.
- **Atomic.** Each file is written to a temporary file in its own directory and renamed into
  place. JSON files under `facts/`, `pages/` and `search/` that the export did not write (for example, the
  page of a match that left the registry) are deleted. Other files in the output directory are
  kept.
