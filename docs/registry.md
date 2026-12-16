# The match registry: a guide for editors

The dashboard only counts games that are listed in the registry, a set of spreadsheet files
(CSV) in [`data/nightshift/`](../data/nightshift/). This guide explains every file and column
so you can add or fix games in the GitHub web editor.

## How to edit

1. Open the file on GitHub, click the pencil icon, and edit it as plain text.
2. One row per line. Cells are separated by commas. Leave a cell empty (two commas in a row)
   when you don't know the value or it doesn't apply.
3. If a cell contains a comma, wrap the whole cell in double quotes: `"Week 1, NA"`.
4. Don't change the first line (the column names). Columns may be in any order, but every
   column must be there and spelled exactly as below.
5. Save with "Propose changes". The checks on the pull request list every problem as
   `file:line: error: message`, so you can fix them all in one go. Lines marked
   `diagnostic` are notes, not problems: they never block a change.

**Ids** (`event_id`, `series_id`, `team_id`, ...) use lower-case letters, digits and single
hyphens: `shift06-apac`, `team-focus`. Once an id is used, never change or reuse it.

**Dates** are written `YYYY-MM-DD` (`2026-12-11`). **Timestamps** are UTC and end in `Z`:
`2026-12-11T20:30:00Z`.

**Regions** are short capital codes: `NA`, `EU`, `APAC`, `SA`.

## Files at a glance

| File | One row per | Who edits it |
|---|---|---|
| `events.csv` | Night Shift week, shift or open tournament | People |
| `series.csv` | Best-of series between two teams | People |
| `games.csv` | Game (map) played, forfeited or known to be missing | People, plus proposals from the import job |
| `teams.csv` | Team | People |
| `team_aliases.csv` | Name a team was known by, with dates | People |
| `players.csv` | Player whose display name we curate | People |
| `patches.csv` | Game patch | People |
| `fetch_state.csv` | Game the robot tried to download | The `sync` job only, never by hand |

## `events.csv`

| Column | Required | Example | Meaning |
|---|---|---|---|
| `event_id` | yes | `shift06-apac` | Id of the event |
| `name` | yes | `Night Shift #06 APAC` | Name shown on the site |
| `kind` | yes | `shift` | `week`, `shift`, `open` or `other` |
| `regions` | no | `NA;EU` | Regions played, separated by `;` |
| `start_date` | yes | `2026-12-11` | First day (UTC). Team names in aliases are looked up on this day |
| `end_date` | no | `2026-12-11` | Last day, not before `start_date` |

## `series.csv`

| Column | Required | Example | Meaning |
|---|---|---|---|
| `series_id` | yes | `shift06-apac-finals` | Id of the series |
| `event_id` | yes | `shift06-apac` | Event it belongs to |
| `region` | no | `APAC` | Must be one of the event's regions, if the event lists any |
| `stage` | yes | `finals` | `qualifier`, `group_stage`, `challenger`, `on_stream`, `playoffs`, `finals` or `other` |
| `team_a`, `team_b` | yes | `auskr`, `team-focus` | Team ids from `teams.csv`, two different teams |
| `format` | yes | `bo3` | `bo1`, `bo3`, `bo5`, or `unknown` if no source says |
| `status` | yes | `completed` | `scheduled`, `in_progress`, `completed`, or `unresolved` (the result can't be settled) |
| `awarded_winner` | no | `floormen` | **Only** from an official source, e.g. a forfeit decision. Must be `team_a` or `team_b` |
| `vod` | no | `https://youtu.be/...` | Link to the broadcast |

How the site decides who won a series:

1. If `awarded_winner` is filled in, that team won.
2. Otherwise, only if `status` is `completed` and one team won enough games for the format
   (1 in a bo1, 2 in a bo3, 3 in a bo5) in games with full data.
3. Otherwise the series is unresolved and left out of records, standings and head-to-head.
   An `unknown` format is always unresolved unless a winner is awarded.

## `games.csv`

| Column | Required | Example | Meaning |
|---|---|---|---|
| `game_key` | yes | `shift06-apac-finals-g1` | Id of the game, see below |
| `event_id` | yes | `shift06-apac` | Event it belongs to (same as the series' event) |
| `series_id` | no | `shift06-apac-finals` | Empty for a game that isn't part of a known series |
| `game_number` | in a series | `1` | Game number as the source numbers it, 1 to 99. Gaps are fine (a series may only list Game 3), but a series with a gap has no result unless `awarded_winner` is set; the same number twice is not allowed |
| `match_id` | depends on `status` | `152324662` | The in-game match id (on screen as `MATCH: ...`). Never a negative number: sources use those as placeholders, leave the cell empty instead |
| `amber_team` | no | `auskr` | Team on amber (the API's Team0, bottom of the minimap) |
| `sapphire_team` | no | `team-focus` | Team on sapphire (Team1). Fill both team cells or neither; both must be the series' teams |
| `status` | yes | `pending_api` | See the status table |
| `source` | yes | `manual` | `manual` (organizers, VODs), `dlns_repo` or `dlns_week_pages` (dlns-stats imports) |
| `source_ref` | for games without series | `matches.json#/series/1/weeks/0/games/0` | Where exactly the game was found: a feed path, a URL, a VOD and time |
| `vod` | no | `https://youtu.be/...` | Link to this game in the broadcast |
| `reported_winner` | no | `sapphire` | Winning side as the source reports it (`amber` or `sapphire`). The API result is used for stats; a mismatch is flagged for review |
| `note` | for `rejected` | `not a 12-player lobby` | Free text for reviewers |

### Game keys

A new game gets one of two keys, and keeps it forever:

- In a series: `<series_id>-g<game_number>`, e.g. `shift06-apac-finals-g2`.
- Not in a series: `<event_id>-m<match_id>`, e.g. `open-1-m85619599`.

If a game without a series is later found to belong to one, edit **the same row**: fill in
`series_id`, `game_number` and the teams, and keep the `-m...` key. Never add a second row
for the same game; the same `match_id` twice is an error.

If a game number turns out to be wrong, correct `game_number` and leave the key alone. The
check notes the mismatch but doesn't block it.

### Game status

| Status | Use it when | `match_id` | Teams |
|---|---|---|---|
| `pending_api` | A new game with a match id. The robot downloads it and moves it on | required | optional |
| `eligible` | Downloaded and checked, teams and sides known (set by the robot) | required | required |
| `eligible_no_sides` | Downloaded and checked, but teams or sides unknown (set by the robot) | required | optional |
| `forfeit` | Never played; decided by forfeit. Put the winner in the series' `awarded_winner` | must be empty | optional |
| `unavailable` | Played, but no data can be had (source says so, or the API never got it) | optional | optional |
| `rejected` | Not a valid tournament game (wrong mode, not 12 players, duplicate). Say why in `note` | optional | optional |

A game **without** a series can only be `pending_api`, `eligible_no_sides`, `unavailable` or
`rejected`, and needs a `match_id` and a `source_ref`.

Examples:

```csv
game_key,event_id,series_id,game_number,match_id,amber_team,sapphire_team,status,source,source_ref,vod,reported_winner,note
shift06-apac-finals-g1,shift06-apac,shift06-apac-finals,1,152324662,auskr,team-focus,pending_api,manual,broadcast VOD,,sapphire,
ns-week-40-na-finals-g1,ns-week-40,ns-week-40-na-finals,1,,floormen,cloud9,forfeit,dlns_repo,matches.json#/series/0/weeks/39/games/3/matches/1,,,source placeholder -791232009000
open-1-m85619599,open-1,,,85619599,,,pending_api,dlns_repo,matches.json#/series/1/weeks/0/games/0,,,
```

## `teams.csv`

| Column | Required | Example | Meaning |
|---|---|---|---|
| `team_id` | yes | `team-focus` | Id used everywhere else |
| `display_name` | yes | `Team Focus` | Current name shown on the site |

## `team_aliases.csv`

Sources spell team names in many ways ("MELEE CREEPS", "melee creeps") and teams get
renamed. Aliases map a name to a `team_id` for a period. Upper/lower case and extra spaces
don't matter. A team's `team_id` always works on its own and needs no alias row.

| Column | Required | Example | Meaning |
|---|---|---|---|
| `alias` | yes | `Melee Creeps` | A name as written by a source |
| `team_id` | yes | `cloud9` | Team it means |
| `valid_from` | no | `2026-11-12` | First day the name was used (empty: since forever) |
| `valid_to` | no | `2026-11-11` | Last day the name was used (empty: still used) |

Example: Melee Creeps became Cloud9 from week 64.

```csv
alias,team_id,valid_from,valid_to
Melee Creeps,cloud9,,2026-11-11
Cloud9,cloud9,2026-11-12,
```

The same name may not point to two teams on the same day, and an alias may not be another
team's `team_id`. If you type a name instead of an id in `series.csv` or `games.csv`, the
check tells you which `team_id` that name means on the event's date.

## `players.csv`

| Column | Required | Example | Meaning |
|---|---|---|---|
| `account_id` | yes | `123456789` | Steam account id, as in the API |
| `handle` | yes | `PlayerName` | Display name we show |

## `patches.csv`

| Column | Required | Example | Meaning |
|---|---|---|---|
| `patch_id` | yes | `2026-12-11-6913` | Id of the patch |
| `label` | yes | `12-11-2026 Update` | Name shown on the site |
| `effective_utc` | yes | `2026-12-11T20:30:00Z` | When it went live, in UTC (not the date the notes were posted) |
| `build_id` | no | `6913` | Game build number from the build history |
| `notes_url` | no | `https://...` | Patch notes |
| `is_gameplay` | yes | `true` | `true` if it changed gameplay, `false` otherwise |

A match belongs to the latest gameplay patch that went live before it started.

## `fetch_state.csv` (robot only)

Written by the weekly `sync` job; don't edit it by hand except to reset a game (below).

| Column | Meaning |
|---|---|
| `game_key` | The game (must exist in `games.csv` and have a `match_id`) |
| `attempts` | Download attempts so far |
| `consecutive_failed_weeks` | Failed attempts since the last success |
| `last_attempt_week` | ISO week of the last attempt, e.g. `2026-W51` (UTC) |
| `next_retry_utc` | Earliest next attempt: Monday 00:00 UTC of the following week |
| `last_error` | Why the last attempt failed |

Each game is tried at most once per ISO week. After four failed weeks in a row the game
becomes `unavailable` and the error is kept. To try again, a maintainer sets the game back
to `pending_api` and clears `consecutive_failed_weeks` and `last_attempt_week` in its row.

## For developers

`dlns.registry.load_registry(path)` reads all files; `validate_registry(registry)` returns
every problem as a typed `Issue` (severity, code, file, line, message) without stopping at
the first. Series results: `dlns.registry.series_result`. Retry rules:
`dlns.registry.fetch_state`.
