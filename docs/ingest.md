# Ingest operations

The ingest job turns registry games with a `match_id` into archived, validated matches. It
implements plan §10: it fetches match metadata from deadlock-api, keeps every payload in a
raw archive, checks each match, and writes the games' new statuses back to the registry.

Code: `src/dlns/api/client.py` (HTTP), `src/dlns/ingest/` (archive, enrichment, sync, CLI).

## Modes

```sh
uv run python -m dlns.ingest sync              # every pending game whose retry is due
uv run python -m dlns.ingest sync --new-only   # only games never attempted
uv run python -m dlns.ingest reset GAME_KEY... # give unavailable games a fresh start
```

| Trigger (plan §10) | Command |
|---|---|
| Merge to `main` that changes `data/nightshift/` | `sync --new-only` |
| Weekly schedule (Thu 06:00 UTC) or manual dispatch | `sync` |
| PR CI, code-only merges | none: `build` runs offline |

Common options: `--registry DIR` (before the subcommand, default `data/nightshift`).
`sync` also takes `--archive DIR` (default `data/archive`), `--json PATH` (write the run
summary as JSON) and `--step-summary PATH` (append the Markdown summary, e.g.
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

A served match must be a **12-player Normal private lobby**:

| Check | Field | Required value | Evidence |
|---|---|---|---|
| Private lobby | `match_info.match_mode` | `2` (`PrivateLobby`) | All three fixture matches; data lake enum `match_mode` |
| Normal game | `match_info.game_mode` | `1` (`Normal`) | All three fixture matches; data lake enum `game_mode` |
| Full lobby | `len(match_info.players)` | `12` | Plan §9 |
| Right match | `match_info.match_id` | the game's `match_id` | |

A failing game becomes `rejected`, and its `note` gets `rejected: <reason>` (appended after an
existing note), for example `rejected: not a 12-player Normal private lobby: match mode is
Unranked (1)`. A passing game becomes `eligible` if the registry names both teams, otherwise
`eligible_no_sides`.

A body that is not JSON (an error page served with status 200) is not archived and counts as a
failed attempt. A JSON payload that does not fit the models (schema drift) also counts as a
failed attempt, with the validation error. The bytes stay archived, so once the models are fixed the
next due run enriches the game without calling the API.

### Side check

For a game with both teams, the job pools the accounts each team fielded in its last three
earlier archived games (by match start time) and compares them with the new match's rosters.
If a team's known players sit on the opposite side to the one the registry gives it, and
neither team's players support the registry's sides, the game appears under **Side flags** in
the summary. The registry is not changed: check the VOD and swap `amber_team` and
`sapphire_team` by hand if the flag is right. Games without earlier appearances give no
evidence and are never flagged.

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
| Match checks failed | `rejected` | streak cleared | review the reason in `note` |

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

A sync job in CI runs `pull`, then `python -m dlns.ingest sync ...`, then `push`, and opens a
pull request with the changed registry CSVs. GitHub allows up to 1000 assets per release; at
about 470 matches today that leaves room, and a second tag can take over later.

## Running the historical backfill

1. Merge the real registry so the known games are `pending_api` in `data/nightshift/`.
2. `tools/archive_release.sh pull` (no-op the first time).
3. `uv run python -m dlns.ingest sync`: about 470 requests at
   5 per second, under two minutes.
4. `tools/archive_release.sh push`, then commit `games.csv` and `fetch_state.csv` in a pull
   request. Two ids are known to be missing from the API (51316473 and 85629356); they stay
   `pending_api` and follow the weekly retry rules.
