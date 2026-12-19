# Training data

Two sources, never mixed silently:

| Dataset | What | Source | Split unit |
|---|---|---|---|
| `dlns` | Professional Night Shift games (private lobbies) | The repository's read-only match archive (`data/archive/*.json.gz`) and registry (`data/nightshift/*.csv`). **This match data originates from the dlns-stats community project** and was fetched from the Deadlock API. | series |
| `highrank_eternus` | Ranked games at the highest rank | Community Deadlock API (`https://api.deadlock-api.com`), bulk endpoint, no API key | match |

Both end up as parquet files of snapshot rows under `$DLNS_LIVE_DATA/datasets/` with a
`*.manifest.json` beside each (counts, sha256, patch counts). Nothing here is committed to Git.

## 1. Eligibility of high-rank games (precise criterion)

Verified on 2026-12-19 against the live OpenAPI spec (`/openapi.json`) and live calls.

**Rank identifiers.** `/v1/assets/ranks` lists 12 tiers, 0 = Obscurus to **11 = Eternus**, the
highest. A badge is `tier * 10 + subrank`; the filter maximum in the spec is 116 (Eternus 6).

**What `average_badge` is.** The match-level field `average_badge` is the lobby's average
badge. The spec describes the filter `min_average_badge` as "the average badge level of *both*
teams involved". The per-team fields `average_badge_team0/1` are deprecated: Valve stopped
sending them on 2026-07-30, and they are `0` in every payload downloaded here, so a per-team
criterion cannot be evaluated. Per-player ranks do exist in the bulk rows
(`players[].player_rank_initial_display_rank`).

**A game is eligible when all of the following hold** (checked server-side by the query and
again client-side on every payload by `dlns_live.acquire.highrank.validate_match`):

1. `match_mode == "Ranked"` (unranked, private lobbies, bots and other modes are excluded);
2. `game_mode == "Normal"`;
3. `average_badge` is an integer and `110 <= average_badge <= 116` (lobby average Eternus);
4. the match was decided: `winning_team` is `Team0` or `Team1`, `match_outcome == "TeamWin"`,
   `not_scored == false`, `duration_s > 0`;
5. the payload is complete: 12 players, 6 per team, every player has stats snapshots with
   identical timestamps and integer net worth, a `death_details` list, and the match has
   `objectives` and `mid_boss`;
6. `start_time` lies in the requested UTC day.

A payload that fails any check is **rejected and counted** in the manifest (`rejected`), never
kept. A game whose badge is missing is rejected (`badge_unknown`): eligibility that cannot be
established means exclusion. Nothing below Eternus is included; no fallback widens the range.

**What the criterion does and does not guarantee.** "Lobby average Eternus" is the API's
definition and the only one that can be filtered server-side. It does not mean that all twelve
players are Eternus: in a 30-day probe of 4,815 such matches, 290 (6 %) had twelve Eternus
players, most of the rest had a minimum player rank of Ascendant (tier 10), and 19 contained a
Phantom (tier 9) player; 60 % of all player slots were Eternus, 40 % Ascendant. The dataset
therefore keeps `min_player_badge` per match (the lowest of the twelve display ranks, null
when any is unknown) and the evaluation report gives results on the strict "all twelve
Eternus" subset separately. That strict subset is too small to train on alone.

**Secondary stratum.** The downloader can fetch `--stratum ascendant` (average badge 100-106)
into its own directory `api_highrank/ascendant/` with its own manifest, and
`scripts/ml_report.py --secondary ascendant` reports models with and without it. It was **not
downloaded**: the Eternus stratum alone reached the 20,000-match cap, so there was no reason
to go lower. The shipped model contains Eternus games only.

**Training-time filter.** Matches where any player has `abandon_match_time_s > 0` are kept in
the download but dropped from training and evaluation (`prepare_highrank`): a 5v6 game is not
the professional setting. The count is in the evaluation report.

## 2. Endpoint choice

| Option | Verdict |
|---|---|
| `GET /v1/matches/metadata` (bulk) with `include_*` flags | **Used.** One request returns up to 10,000 matches with per-player stats snapshots, death details, objectives, mid boss, winner, duration, start time, mode and `average_badge`, and it can filter by rank, mode and time server-side. Measured cost: about 0.64 MB of compressed ClickHouse read per match (3 matches = 1.9 MB), charged at 2.7 units/MB against 26,000 units/min and 65,000 units/h per IP. |
| `GET /v1/matches/{id}/metadata` (per match) | Not used for ranked games: it needs a list of ids first, returns 1-1.4 MB per match (paths, damage matrix), and cannot filter by rank. It is the shape of the DLNS archive. |
| Parquet data lake (`data.deadlock-api.com`) | Not used: `match_player` is about 1 TB partitioned by match id; selecting a few thousand Eternus matches would mean reading far more than the bulk endpoint does. |

The two shapes differ (bulk: `"Team0"`/`"Team1"`, named objectives such as `Tier1Lane3`, UTC
string `start_time`; per-match: `0`/`1`, numeric `team_objective_id`, epoch). The objective
id-to-name mapping and the time zone were verified by fetching match 156967141 from both
endpoints; `dlns_live.ml.features.normalize_match` accepts both and the tests assert identical
features. The bulk rows have no `match_pauses`, `match_paths` or `damage_matrix`; none is
needed by the contract features.

## 3. The client (`dlns_live.acquire`)

- `client.PoliteClient`: sequential requests, at least 3 s apart; `Retry-After` honoured on
  429/503; other 429/5xx/transport errors retried with exponential backoff and jitter (up to 8
  retries, capped at 300 s); pauses until the window resets when the `ratelimit-remaining`
  header drops below 25 % of `ratelimit-limit`; generic User-Agent
  (`dlns-live-research/0.1 ...`) with no personal details; no API key.
- `highrank.HighRankDownloader`: walks backwards one UTC day at a time from a fixed end day,
  50 matches per request, paging by `min_match_id`. Every raw page is cached on disk
  (`pages/<day>/`), so an interrupted day resumes without repeating requests. A finished day
  is validated, deduplicated by `match_id`, written atomically as `days/<day>.ndjson.gz`
  (deterministic bytes) and recorded with its sha256 in `state.json` (persistent request
  state). Re-running skips finished days and keeps the original end day.
- `manifest.json`: endpoint, query parameters, end day, per-file match counts, bytes, sha256,
  fetch time, rejection counts and a `content_sha256` over all files.

```sh
export DLNS_LIVE_DATA=...   # optional, default live-intelligence/data
uv run python -m dlns_live.acquire.highrank download --stratum eternus --days 120 --max-matches 20000
uv run python -m dlns_live.acquire.highrank manifest --stratum eternus   # rewrite manifest from disk
```

The same command resumes an interrupted download.

## 4. Snapshot datasets

```sh
uv run python -m dlns_live.ml.dataset dlns
uv run python -m dlns_live.ml.dataset highrank --stratum eternus
```

One row per stats snapshot (3, 6, 9, 12, 15, 20, 25, ... minutes), **never the end-of-match
sample**, with the contract §2 features as of that time, the label (1 = amber = team 0 won),
`match_id`, `start_time`, `duration_s`, `average_badge`, `min_player_badge`, `abandons`,
`source`, `group` (series id for DLNS, match id for ranked) and two patch columns.

**Patch tracking.** Payloads carry no game version. `start_time` is mapped to the registry's
`patches.csv` (read-only): `patch_id` is the latest entry in effect, `gameplay_patch_id` the
latest with `is_gameplay = true`. Matches before the first registry entry get `pre-registry`.

**DLNS selection.** Registry games with status `eligible` or `eligible_no_sides` that have an
archive payload. `eligible_no_sides` games are usable because the model is side-based (amber /
sapphire come from the payload's team numbers), not team-based. Forfeits, pending and
unavailable games are skipped and counted in the manifest.

## 5. Counts

COUNTS_PLACEHOLDER
