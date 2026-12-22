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
| `source_notes.csv` (optional) | Match where an outside source disagrees with us | People |
| `drafts.csv` (optional) | Hero bans and picks of a game, from SLMN.GG | `tools/fetch_drafts.py` only, reviewed in the PR |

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
   An `unknown` format is inferred from the eligible games (owner decision, 2026-12-17): a
   team with 2 wins in at most 3 games played a `bo3`, a single game is a `bo1`, and the
   result's reason says "format … inferred from the games". Anything else stays unresolved.

**Regions of weeks 60–68 (owner decision, 2026-12-18).** dlns-stats' `matches.json` ends at
week 59, so these weeks came from its week pages, which show no region, stage or format.
Their regions were filled in by hand:

- Weeks 60 and 61 (9 series): region, stage and format from dlns-stats' `brackets.json`
  (pinned commit), matched by match id. The source states them.
- The other 33 series: the region is **inferred** from the teams. Each team's labelled
  series are all in one region (EU: Leviathan, Buff Enjoyers, Kastalia, Abrahams; NA: Cloud9,
  Pulsar Esports, New Legacy, Vanguard, Requiem), and no team has a labelled series in both.
  Teams with no labelled series take the region of their opponents: Lost Whisper (EU), and
  Team Serious, Yfp, Aimerz+ and Ntmr (NA), each of which played only teams of that region.
  DeadlockTV's team pages also list Yfp and Aimerz+ as North American. These series keep
  stage `other` and format `unknown`.

Night Shift Open 1 mixed EU and NA teams: the event lists `EU;NA` and its series have no
region. Discovery fills blanks only, so a later run keeps these values. If dlns-stats later states a
different region, discovery reports it as a conflict to review.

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
| `source` | yes | `manual` | `manual` (organizers, VODs, SLMN.GG), `dlns_repo` or `dlns_week_pages` (dlns-stats imports) |
| `source_ref` | for games without series | `matches.json#/series/1/weeks/0/games/0` | Where exactly the game was found: a feed path, a URL, a VOD and time |
| `vod` | no | `https://youtu.be/...` | Link to this game in the broadcast |
| `reported_winner` | no | `sapphire` | Winning side as the source reports it (`amber` or `sapphire`). The API result is used for stats; a mismatch is flagged for review |
| `note` | for `rejected` | `not a 12-player lobby` | Free text for reviewers. The robot appends what it did: `rejected: ...`, `sides inferred from rosters: 9 vs 1 known players`, `sides swapped from source: 11 vs 0 known players`. Write `sides confirmed` here once you have checked a game's sides yourself; the robot then leaves them alone |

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

Example: Melee Creeps became Cloud9 from week 64, which began on 2026-11-11.

```csv
alias,team_id,valid_from,valid_to
Melee Creeps,cloud9,,2026-11-10
Cloud9,cloud9,2026-11-11,
```

A name that is the same as the `team_id` apart from upper/lower case (`Cloud9` for
`cloud9`) always means that team, whatever its dates say.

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

## `source_notes.csv` (optional)

Where an outside source shows a match differently from this registry and the registry stands
(owner decision 2026-12-18, `docs/research/cross-check-full.md`). The match page shows the
note under its header and the coverage page lists every note. A registry without the file has
no notes.

| Column | Required | Example | Meaning |
|---|---|---|---|
| `match_id` | yes | `40948993` | The match; must be the `match_id` of a game in `games.csv` |
| `source` | yes | `dlns-stats` | The outside source (only `dlns-stats` so far) |
| `note` | yes | `dlns-stats shows these sides reversed; …` | What the source shows and why ours stands |

One row per match and source. Wording used so far: "dlns-stats shows these sides reversed;
the six accounts on each side play for the teams shown here." or "dlns-stats names <team>
instead of <team>; the six accounts on that side play for <team> in the surrounding weeks."

## `drafts.csv` (optional)

Bans and picks per game from SLMN.GG, rewritten in full by `python tools/fetch_drafts.py`.
Columns: `match_id,order,side,kind,hero_id`. `side` is amber or sapphire, `kind` is ban or
pick, `order` is the draft step (1..N) or blank for every row of a match. Rows are sorted by
`match_id`, `order`, `side`, `kind`, `hero_id`. Per match: 1-3 bans per side (equal), six
picks per side, each hero once. The build also requires the picks to equal each side's heroes
in the match data.

## How games get here: discovery

Most rows are proposed by the import job, `python -m dlns.discover`, and then reviewed by
a person in a pull request. It reads two sources, both from
[dlns-stats](https://dlns-stats.co.uk), a community site that has recorded Night Shift
results since week 1:

| Source (`source` column) | What it reads | What it knows |
|---|---|---|
| `dlns_repo` | `data/matches.json` and `data/brackets.json` of [Jonesyboy07/dlns-stats-site](https://github.com/Jonesyboy07/dlns-stats-site) at one fixed commit | Match ids, teams, sides, region, stage, best-of, forfeits. Weeks 1 to 59 and Open 1 |
| `dlns_week_pages` | The results table on `https://dlns-stats.co.uk/week/<n>` | Match ids, teams, game numbers, dates. Every week, including the newest |

**Credit and licence.** The tournament metadata (which match belongs to which week, the
teams, sides and stages) is the work of dlns-stats and its volunteers, used under the MIT
licence: Copyright (c) 2025 DLNS Stats. Match statistics themselves come from
deadlock-api.com.

**Good manners towards the site.** Only `/week` pages are requested, at most one per
second, with a User-Agent that names this tool and carries no personal data. The site's
`/db/` API is disallowed by its robots.txt and is never called; the code refuses any other
path.

### What the job does with what it finds

Every game found is compared with the registry:

- **New** games, series, events, teams and aliases are added. New games start as
  `pending_api`; games the source marks with a placeholder id become `forfeit` or
  `unavailable` rows without a `match_id`.
  A placeholder numbered past its series' known format (game 4 of a `bo3`) is held for
  review instead, since it can only be a stray row.
- **Blank cells are filled**: sides, region, a link, a format that was `unknown`. A game
  first seen without a series is attached to its series on the same row (same `game_key`).
  A series that was `in_progress` moves to `completed` once its last game is a week old.
- **Anything that contradicts the registry is a conflict.** It is printed and nothing is
  changed. The registry is the reviewed record; a source never overwrites it.
- A game the registry already has, described the same way, is skipped. Running the job
  twice in a row changes nothing.

What the job never does: change a `game_key`, touch `patches.csv`, `fetch_state.csv` or
`players.csv`, set `awarded_winner`, or guess. In particular:

- **Format** is set only when the source states a best-of (the bracket file does); the
  number of games listed is not evidence. Otherwise it stays `unknown`.
- **Sides** come only from the repository feed. The week pages print "A vs B", usually
  amber first, but that order is wrong for some games, so games known only from a week
  page have teams on the series and blank `amber_team` / `sapphire_team`. Discovery leaves
  them blank; `dlns ingest reenrich` fills them afterwards from the rosters of each team's
  earlier games, and swaps feed sides that are clear-cut reversed. Each such row says so in
  `note`. The rule and its thresholds are in [ingest.md](ingest.md#side-rules); a row whose
  `note` contains `sides confirmed` is never changed.
- **Stage and region** are blank on week pages. The series gets stage `other` and no
  region until a person or the feed fills them in.
- **Dates.** A new event takes its first and last day from the week page. The feed has no
  dates, so an event that only the feed knows (Open 1) needs its row in `events.csv`
  written by hand first; until then its games are held back and listed.

New series ids are built as `<event>-<region>-<stage>` (`ns-week-01-na-finals`), with the
two team ids added when the event has several series of that region and stage, or when
region and stage are unknown (`ns-week-66-yfp-cloud9`).

### Reading the summary

```text
Discovery summary
  new: 0 events, 0 series, 0 games, 0 teams, 0 aliases
  filled or updated cells: 0
  conflicts (not applied): 1
  ...
Conflicts (registry kept; edit the CSV if the source is right):
  games ns-week-40-na-finals-g1: match_id is 'none (forfeit)', source says '85256685'  [https://dlns-stats.co.uk/week/40]
```

For each section:

- **New teams**: check each against `teams.csv`. A rename or an abbreviation looks like a
  new team to the job. If it is an existing team, delete the new team row and point its
  alias row at the existing `team_id` (with dates if the name changed), and replace the id
  in the new series and game rows.
- **Conflicts**: decide which side is right. If the registry is, do nothing; the line will
  appear again on later runs that read the same source page. If the source is, edit the
  row by hand in the same pull request. Never change a `game_key`.
- **Held back**: the job could not place the game; the line says what is missing (usually
  an event row without a date, or a team name whose alias dates do not cover the event).
- **Placeholders ignored**: the source lists "no data" for a game the registry has a match
  for. Nothing to do.
- **Page rows skipped**: rows without team names or game number. Add them by hand if they
  are real tournament games.

The findings of the first full run, including the open conflicts, are in
[research/discovery-review.md](research/discovery-review.md).

### Running it

```sh
python -m dlns.discover              # weekly run: pinned feed + last four weeks and open series
python -m dlns.discover --dry-run    # print the summary, write nothing
python -m dlns.discover --weeks 1-66 # re-read a range of week pages (one request per second)
python -m dlns.discover --sources pages
```

`--feed-dir` and `--pages-dir` read saved copies (`matches.json`, `brackets.json`,
`week<N>.html`) instead of the network. The job refuses to run on a registry that has
errors and refuses to write one that would.

### The pinned commit and how to advance it

The feed is read at the commit in `PINNED_COMMIT` in
[`src/dlns/discover/dlns_repo.py`](../src/dlns/discover/dlns_repo.py), currently
`bf667cf2e7cf6c75684f602ae98a99ccbb04b42d` (2026-12-13). Upstream edits therefore cannot
change the registry unnoticed. To take a newer upstream state:

1. Look at what changed upstream:
   `https://github.com/Jonesyboy07/dlns-stats-site/compare/<old>...<new>` (files
   `data/matches.json`, `data/brackets.json`).
2. Set `PINNED_COMMIT` (and the date next to it, and the line above) to the new commit.
3. Run `python -m dlns.discover` and read the summary.
4. Open one pull request with the new pin and the registry diff together, and paste the
   summary into its description.

## For developers


`dlns.registry.load_registry(path)` reads all files; `validate_registry(registry)` returns
every problem as a typed `Issue` (severity, code, file, line, message) without stopping at
the first. Series results: `dlns.registry.series_result`. Retry rules:
`dlns.registry.fetch_state`.

Discovery lives in `dlns.discover`: each adapter (`dlns_repo`, `dlns_week_pages`) turns its
source into `Candidate` records, and `merge(draft, candidates)` applies them to a
`RegistryDraft` and returns a `MergeReport`. A new source is a new module that produces
candidates; the merge rules stay in one place.
