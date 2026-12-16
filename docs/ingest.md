# Ingest operations

The ingest job turns registry games with a `match_id` into archived, validated matches. It
implements plan §10: it fetches match metadata from deadlock-api, keeps every payload in a
raw archive, checks each match, and writes the games' new statuses back to the registry.

Code: `src/dlns/api/client.py` (HTTP), `src/dlns/ingest/` (archive, enrichment, sync, side
rules, re-enrichment, CLI), `src/dlns/domain/match_shape.py` (the lineup check shared with the
build).

## Modes

```sh
uv run python -m dlns.ingest sync              # every pending game whose retry is due
uv run python -m dlns.ingest sync --new-only   # only games never attempted
uv run python -m dlns.ingest reenrich          # offline: revisit archived games, settle sides
uv run python -m dlns.ingest reset GAME_KEY... # give unavailable games a fresh start
```

| Trigger (plan §10) | Command |
|---|---|
| Merge to `main` that changes `data/nightshift/` | `sync --new-only` |
| Weekly schedule (Thu 06:00 UTC) or manual dispatch | `sync` |
| After every `sync`, and after a merge that changes teams or sides of archived games | `reenrich` (no network) |
| PR CI, code-only merges | none: `build` runs offline |

Common options: `--registry DIR` (before the subcommand, default `data/nightshift`).
`sync` and `reenrich` also take `--archive DIR` (default `data/archive`), `--json PATH` (write
the run summary as JSON) and `--step-summary PATH` (append the Markdown summary, e.g.
`--step-summary "$GITHUB_STEP_SUMMARY"`). The Markdown summary is always printed.

Exit code 0 means the run completed, even if some fetches failed: failures are normal and stay
pending. Exit code 2 means nothing was done: the registry has structural errors (they are
listed), or a reset was refused.

## What one run does

1. Loads the registry and refuses to continue if structural validation finds errors. Rows that
   fail to parse are left out of a loaded registry, so rewriting it would drop them.
2. Selects `pending_api` games whose retry is due (`dlns.registry.fetch_state.is_due`). With
   `--new-only`, only games with no fetch state or zero attempts.
3. **Pass one, archive:** for each selected game whose match is not archived, calls
   `GET /v1/matches/{id}/metadata?disable_steam=true` and archives a served payload unchanged.
   An archived match is never fetched again.
4. **Pass two, enrich:** reads each selected game's match from the archive and checks it
   (below). Every outcome goes through `record_attempt`, which updates the fetch state.
5. Writes `games.csv` and `fetch_state.csv` back atomically (temporary file, then rename).
   Nothing is written when no game was due.

A game is attempted at most once per ISO week (UTC), so a second run in the same week makes no
API calls. Each game's outcome is recorded on its own; one bad game never blocks the others.

### HTTP behaviour

- `disable_steam=true` on every request: a match missing from deadlock-api's storage fails fast
  with a 404 instead of using the 2 requests per hour Steam fallback.
- At most 5 requests per second, retries included.
- Timeouts: 10 s to connect, 60 s to read.
- Connection errors, timeouts, 429 and 5xx are retried up to 4 requests per match, waiting
  `Retry-After` seconds when given, otherwise 1, 2, 4 s.
- User-Agent `dlns-ingest/0.1`; no personal data is sent. No API key is needed.

### Server cooldown and deferred games

A `Retry-After` is a cooldown for the whole run, not only for the match that received it: the
client holds back every later request until it has passed, including after a match's final
attempt. Waiting is bounded by `RetryPolicy` in `src/dlns/api/client.py`:

| Limit | Default | Meaning |
|---|---:|---|
| `max_wait_s` | 60 s | Longest single wait (cooldown or backoff) |
| `run_wait_budget_s` | 300 s | Total retry and cooldown waiting per run; rate-limit spacing excluded |

When the next wait would break either limit, the client stops calling the API for the rest of
the run. The games it has not fetched yet, including the one whose retries were cut short, are
**deferred**: no attempt is recorded, so no failed week is counted and they stay due for the
next run. A rate limit says nothing about a match, so it must not push games towards
`unavailable`. Games whose match is already archived need no request and are still enriched.
The summary lists deferred games with the reason, for example `HTTP 429 with Retry-After
3600 s: over the 60 s limit per wait`.

### Enrichment

A served match must be a **Normal private lobby with a 6 vs 6 lineup**:

| Check | Field | Required value | Evidence |
|---|---|---|---|
| Private lobby | `match_info.match_mode` | `2` (`PrivateLobby`) | All three fixture matches; data lake enum `match_mode` |
| Normal game | `match_info.game_mode` | `1` (`Normal`) | All three fixture matches; data lake enum `game_mode` |
| Right match | `match_info.match_id` | the game's `match_id` | |
| Six per side | `players[].team` | six `0` and six `1` | Plan §9 |
| No repeated account | `players[].account_id` | 12 distinct | The fact views count a player once per match |
| No repeated hero | `players[].hero_id` | 12 distinct | A hero row is "the pick" of that hero |

The three lineup checks are `dlns.domain.match_shape.shape_problems`, the same function the
build calls before it writes a match. A match that enrichment accepts can therefore never stop
a build; before this was shared, one malformed match could become `eligible` and block every
later build.

A failing game becomes `rejected`, and its `note` gets `rejected: <reason>` (appended after an
existing note), for example `rejected: not a Normal private lobby: match mode is Unranked (1)`
or `rejected: unusable lineup: duplicate hero id 67; statistics assume each hero appears once
per match`. A passing game becomes `eligible` if the registry names both teams, otherwise
`eligible_no_sides`.

A body that is not JSON (an error page served with status 200) is not archived and counts as a
failed attempt. A JSON payload that does not fit the models (schema drift) also counts as a
failed attempt, with the validation error. The bytes stay archived, so once the models are fixed the
next due run enriches the game without calling the API.

### Side check

For a game with both teams, sync counts the roster votes described under
[Side rules](#side-rules) and lists the game under **Side flags** when more known players sit
on the reverse sides than on the registry's. Sync never changes sides; `reenrich` does.

## Re-enrichment (`reenrich`)

Sync looks at a game once, when its match is first served. `reenrich` revisits every
`eligible` and `eligible_no_sides` game from the archive, without calling the API, and brings
the row up to date:

| Finding | Change to the row | Summary column |
|---|---|---|
| The registry now names both sides (discovery filled them) | status `eligible` | Promoted |
| Blank sides of a series game, and the roster majority decides | sides filled, status `eligible`, note `sides inferred from rosters: 9 vs 1 known players` | Sides inferred |
| Stated sides that are clear-cut reversed | sides exchanged, note `sides swapped from source: 11 vs 0 known players` | Sides swapped |
| Stated sides with weaker evidence against them | none | Side flags |
| A named team with earlier games fields none of its known players | none (blank sides stay blank) | Side flags, or Undecided |
| Blank sides, and the votes do not decide | none | Undecided |
| The match fails the enrichment checks | status `rejected`, note `rejected: <reason>` | Rejected |
| The match is not archived or cannot be read | none | Skipped |

Games are read in the order their matches started, so each decision rests only on earlier
games, including those settled a moment before in the same run. The result does not depend on
the row order of `games.csv`, and a second run changes nothing. `games.csv` is rewritten
atomically and only if a game changed; `fetch_state.csv` and `game_key` are never touched.
Pending games are left to sync, and rejected ones to a person (below). Ungrouped games have no
teams to place and stay `eligible_no_sides`.

A sync job runs `sync`, then `reenrich`: sync accepts the new matches, `reenrich` gives them
sides and corrects clear-cut swaps.

### Side rules

The sources name a game's two teams more reliably than its sides: week pages give no usable
side, and the feed has games with amber and sapphire exchanged (six in weeks 1 to 59). The
payload says which six accounts played each side, so players seen before show which team is
where. One rule (`src/dlns/ingest/sides.py`) serves the sync flag, the inference and the swap.

1. **Known players.** A team's known players are the accounts it fielded in its last
   **3 `eligible` games that started earlier**. Three is one evening's best of three; rosters
   change weekly, so older lineups mostly add players who have left. (On the December 2026
   archive a lookback of 6, or of all earlier games, gives the same sides for every game.)
   Later games never count.
2. **One vote per player.** Each of the 12 players votes for the team, of the game's two, they
   appeared for most recently; a player seen for neither does not vote. A vote supports the
   orientation that puts the player's team on the side the player is on.
3. **Blank sides are filled** when the winning orientation has **at least 3** votes and **at
   least twice** the other's: 3 vs 1, 4 vs 2 and 9 vs 1 decide; 2 vs 0 and 3 vs 2 do not. Three
   is half a side, enough that stand-ins cannot decide; the ratio keeps an evenly split roster
   (a merger, a mix-up) undecided.
4. **Stated sides are swapped** only when the reverse orientation has **at least 6** votes and
   the stated one **at most 1** (6 vs 0, 11 vs 1). Contradicting a source needs a full side's
   worth of players. Any smaller lead of the reverse sides (4 vs 1, 5 vs 3) is a **weak flag**:
   listed, not changed.
5. **Wrong team named.** Votes compare only the game's two teams, so six strangers look like a
   new roster even when the source named the wrong team. If a named team has earlier games and
   none of its known players is in the lobby, the game is flagged and blank sides are not
   filled. (The feed did this three times: see `docs/research/discovery-review.md`.)

Every inferred or swapped side is recorded in the row's `note` with its vote, so a reviewer
can find them (`grep "sides inferred\|sides swapped" data/nightshift/games.csv`) and revert
one by editing the row. To make a hand-checked row stick, put **`sides confirmed`** in its
`note` (for example `sides confirmed on the VOD, 2026-12-20`): the robot then neither flags
nor swaps that game. Without the mark, the next `reenrich` would swap a clear-cut game again.

Discovery compares the feed with the registry, so a swapped or corrected game appears under
its **Conflicts** on later runs. That is expected: the registry is the reviewed record.

## Failure handling

| What happened | Game status | Fetch state | Next step |
|---|---|---|---|
| API returned 404 (not stored yet) | `pending_api` | failure streak +1, retry next ISO week | automatic |
| Transient error outlasted retries | `pending_api` | failure streak +1 | automatic |
| Other HTTP error (e.g. 400) | `pending_api` | failure streak +1 | check `last_error` |
| Served a body that is not JSON | `pending_api` (nothing archived) | failure streak +1 | automatic |
| Payload does not fit the models | `pending_api` | failure streak +1 | fix the models; no refetch needed |
| Server cooldown longer than the run may wait | `pending_api` | untouched (deferred) | automatic, next run |
| Fourth failed week in a row | `unavailable` | `last_error` kept, no further retries | reset when there is reason to retry |
| Match checks failed (in `sync` or `reenrich`) | `rejected` | streak cleared by `sync`, untouched by `reenrich` | review the reason in `note` |

`last_error` in `fetch_state.csv` always holds the latest error. The run summary lists every
rejected and failed game with its reason; `(now unavailable)` marks games that just gave up.

## Resetting an unavailable game

```sh
uv run python -m dlns.ingest reset ns-week-01-na-finals-g2
```

This sets the game back to `pending_api` and, through `fetch_state.manual_reset`, clears the
failure streak and the last attempt week, keeping `attempts` and `last_error` as history. The
next weekly `sync` retries it (`--new-only` does not, because the game was attempted before).
The command refuses, writing nothing, if a key is unknown or the game is not `unavailable`.
Commit the changed CSVs through a pull request.

A **rejected** game is not reset by this command: correct the registry row (status
`pending_api`, remove the rejection from `note`) in a reviewed pull request. If the archived
payload itself is wrong, delete `data/archive/<match_id>.json.gz` locally **and** its release
asset, otherwise the next sync uses the archived copy again.

## Raw archive

- One file per match, `data/archive/<match_id>.json.gz`, holding the response body exactly as
  served (about 300 KB each). The directory is gitignored.
- Written atomically: compressed to a temporary file in the same directory, then hard-linked
  into place. Linking fails if the file exists, so an archived match is never overwritten.
- The gzip header has no timestamp: the same payload always gives the same file.

### Release-asset sync

The archive lives in the assets of a GitHub Release (tag `match-archive` by default), one asset
per match. `tools/archive_release.sh` syncs it with the local directory using the GitHub CLI:

```sh
tools/archive_release.sh pull   # download assets missing locally
tools/archive_release.sh push   # upload local files the release lacks; creates the release
```

Neither direction replaces an existing file or asset. Settings: `ARCHIVE_DIR` (default
`data/archive`), `ARCHIVE_TAG` (default `match-archive`) and, outside a clone, `GH_REPO`.
In GitHub Actions set `GH_TOKEN`; `push` needs `contents: write`.

A sync job in CI runs `pull`, then `python -m dlns.ingest sync ...` and
`python -m dlns.ingest reenrich ...`, then `push`, and opens a pull request with the changed
registry CSVs. GitHub allows up to 1000 assets per release; at
about 470 matches today that leaves room, and a second tag can take over later.

## Running the historical backfill

1. Merge the real registry so the known games are `pending_api` in `data/nightshift/`.
2. `tools/archive_release.sh pull` (no-op the first time).
3. `uv run python -m dlns.ingest sync`: about 470 requests at
   5 per second, under two minutes.
4. `uv run python -m dlns.ingest reenrich`: fills the sides the sources leave blank (weeks 60
   on, Open 1 series) and swaps clear-cut reversed sides; read its summary.
5. `tools/archive_release.sh push`, then commit `games.csv` and `fetch_state.csv` in a pull
   request. Two ids are known to be missing from the API (51316473 and 85629356); they stay
   `pending_api` and follow the weekly retry rules.
