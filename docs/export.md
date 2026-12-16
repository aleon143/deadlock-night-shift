# JSON export

`dlns.export` turns the DuckDB database into the JSON files the site reads. It writes only the
files that need **no rates**. Every ratio, Wilson interval, percentile and low-sample flag is
computed once, in `site/src/lib/metrics.ts` (plan §7, "Filtering model"). The pages that show
rates (home, players, player, teams, team, event) are put together by the site from the facts
files.

```
python -m dlns.export --db build/dlns.duckdb [--out site/public/data] \
    [--generated-at 2026-12-16T06:00:00Z] [--steam-names data/assets/steam_names.json]
```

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
| `pages/glossary.json` | `page-glossary` | `src/dlns/export/glossary.json` (plan §11) |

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
| Coverage | Counts every status per event and overall. Every game that does not reach `v_match_scope` is listed with a reason: the registry note, else a default for its status, plus `last fetch error: …` when `fetch_state.csv` recorded one. Diagnostics list each series without a counted result and the series-result rule's reason. `last_sync_utc` is `null` because the database does not record sync times |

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
  place. JSON files under `facts/` and `pages/` that the export did not write (for example, the
  page of a match that left the registry) are deleted. Other files in the output directory are
  kept.
