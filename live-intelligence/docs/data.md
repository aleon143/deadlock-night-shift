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
players are Eternus. In the 20,003 downloaded matches, 7,201 (36 %) have twelve players with
an Eternus display rank; in 12,599 the lowest-ranked player is Ascendant (tier 10), in 94
Phantom (tier 9), in 2 Oracle (tier 8), and in 107 at least one rank is unknown. The dataset
therefore keeps `min_player_badge` per match (the lowest of the twelve display ranks, null
when any is unknown), and the evaluation report compares models trained on the lobby-average
set with models trained on the strict "all twelve Eternus" subset, on the same test sets.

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
  429/503 (seconds or HTTP-date, and remembered client-wide so it also delays the next call
  after retries are exhausted); other 429/5xx/transport errors retried with exponential backoff and jitter (up to 8
  retries, capped at 300 s); pauses until the window resets when the `ratelimit-remaining`
  header drops below 25 % of `ratelimit-limit`; generic User-Agent
  (`dlns-live-research/0.1 ...`) with no personal details; no API key.
- `highrank.HighRankDownloader`: walks backwards one UTC day at a time from a fixed end day,
  50 matches per request, paging by `min_match_id`. Every raw page is cached on disk
  (`pages/<day>/`), so an interrupted day resumes without repeating requests. A finished day
  is validated, deduplicated by `match_id`, written atomically as `days/<day>.ndjson.gz`
  (deterministic bytes) and recorded with its sha256 in `state.json` (persistent request
  state). Re-running skips finished days and keeps the original end day.
- **Stored fields are an allowlist** (`project_match`), applied before both disk writes (page
  cache and day files): match id, start time, winner, duration, outcome, modes, average
  badge, `not_scored`; per player only slot, team, abandon time, display rank, stats
  `(time_stamp_s, net_worth)` and deaths `(game_time_s, death_duration_s)`; objectives
  `(team, team_objective, destroyed_time_s)`; mid boss `(team_killed, team_claimed,
  destroyed_time_s)`. **No `account_id`, name, country or any other player identity is
  stored.** The corpus downloaded before this rule existed was rewritten in place with
  `highrank scrub` on 2026-12-19 (624 MB -> 21 MB; a search of every stored file for
  `account_id|personaname|countrycode|realname` finds nothing) and its hashes regenerated.
- The page cache is keyed by cursor **and page size**; a full page whose ids cannot advance
  the cursor is an error, not a silent end of day.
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
`label_source = "api"` (contract §5),
`match_id`, `start_time`, `duration_s`, `average_badge`, `min_player_badge`, `abandons`,
`source`, `group` (series id for DLNS, match id for ranked) and two patch columns.

**Patch tracking.** Payloads carry no game version. `start_time` is mapped to the registry's
`patches.csv` (read-only): `patch_id` is the latest entry in effect, `gameplay_patch_id` the
latest with `is_gameplay = true`. Matches before the first registry entry get `pre-registry`.

**DLNS selection.** Registry games with status `eligible` or `eligible_no_sides` that have an
archive payload. `eligible_no_sides` games are usable because the model is side-based (amber /
sapphire come from the payload's team numbers), not team-based. Forfeits, pending and
unavailable games are skipped and counted in the manifest.

**Unknown is not zero.** A payload without `death_details` (any player), `objectives` or
`mid_boss` raises `PayloadError` and yields no rows; an explicit empty list is an observation.
All 548 DLNS archive payloads carry the three collections.

**Mid-boss timing.** The API stamps a mid-boss entry with the kill time, but the claiming
side is only observable 4-10 s later. `<side>_mid_boss` credits a claim once
`destroyed_time_s + 10 <= t`.

## 4b. Second iteration (2026-12-19): §6 columns, context table, ranked hero aggregates

Built with `--suffix _f3`, so the v2 datasets stay untouched:

```sh
uv run python -m dlns_live.ml.dataset dlns --suffix _f3          # dlns_f3 + dlns_context_f3
uv run python -m dlns_live.ml.dataset highrank --stratum eternus --suffix _f3
uv run python -m dlns_live.acquire.herostats download            # 3 requests
```

- `dlns_f3` / `highrank_eternus_f3`: the v2 columns, value for value (checked with
  `DataFrame.equals` on the shared columns, 4,262 and 154,621 rows), plus the eight §6.2
  columns `<side>_souls_top_share`, `<side>_souls_spread`, `<side>_dead_s`,
  `<side>_rejuv_active` (definitions in `features.extra_state_at`). No new payload field is
  needed: per-player `net_worth` snapshots, `death_details` and `mid_boss` were already stored.
- **Rejuvenator duration.** 180 s, from deadlock.wiki/Rejuvenator (read 2026-12-19): the
  Rejuvenation Credit buff "lasts 3 minutes or until all credits are consumed"; the page's
  update history lists no change to that duration. This is a community wiki, not Valve patch
  notes, and the payload has no buff event (checked: no item or power-up entry appears for
  the claiming team after a mid-boss kill), so the duration could not be verified from data.
  Early expiry when all credits are used is not observable and is ignored. The window starts
  at kill + 10 s (claim delay above); the real claim is 6.5-10 s after the kill.
- `dlns_context_f3`: one row per DLNS match: `amber_team` / `sapphire_team` from `games.csv`
  (None for the 48 `eligible_no_sides` games), heroes from the payload player list, bans from
  `drafts.csv`. The `drafts.csv` picks agree with the payload heroes on all 908 sides that
  have both; 454 of 548 matches have bans.
- `api_herostats/eternus_weekly.json`: `/v1/analytics/hero-stats` bucketed by start week,
  ranked, normal mode, lobby average badge 110-116, since 2025-07-01, for all games, games of
  at most 30 minutes and games of at least 40 minutes. Only `hero_id`, `bucket`, `wins`,
  `matches` are stored (aggregates; no player data). **Coverage: the endpoint has Eternus data
  only from late August 2026** (monthly totals: Aug 9 matches, Sep 2,429, Oct 11,326, Nov
  3,543, Dec 3,759 at fetch time), so no DLNS training game and no validation game has a
  ranked draft prior computed from weeks before it. The prior exists in code
  (`context.RankedHeroPrior`) but could not be validated.
- The Eternus bulk corpus does not store `hero_id` (it is not in the allowlist), so per-hero
  win-rate slopes by game time were taken from the aggregate endpoint above instead.

## 5. Counts

All numbers from the manifests written by the commands above on 2026-12-19.

**High rank, stratum `eternus`** (`api_highrank/eternus/manifest.json`, content sha256
`8b84c262...7a68cae0` after the scrub; `3b38974c...641e3de` was the unscrubbed corpus):

- 20,003 eligible matches, UTC days 2026-09-21 to 2026-12-18 (89 days; the walk stopped at
  the 20,000-match cap, not at the 120-day limit). 1 payload rejected (`no_winner`), 0
  duplicates. 21 MB gzipped on disk after projection to the allowlist.
- 448 requests in 31 minutes, 0 retries, 8 empty-day 404s. ClickHouse read: 18.6 GB
  compressed, i.e. about 50,000 budget units at 2.7 units/MB, against 65,000 units/h per IP.
  That is inside the limit but not far inside it for the hourly window: a longer download
  should raise `--min-interval` (the client also pauses by itself below 25 % remaining).
- Lobby `average_badge`: 111: 5,839; 112: 4,976; 113: 4,454; 114: 3,554; 115: 1,164; 116: 16.
- By month: Sep 1,496; Oct 11,326; Nov 3,543; Dec 3,638. No Eternus lobbies exist on
  2026-11-06 to 11-09 and 11-12 (ranked season reset on 2026-11-05).
- By gameplay patch: 2026-09-16: 1,213; 09-29: 4,811; 10-16: 1,509; 10-20: 4,713; 10-30:
  2,577; 11-04: 916; 11-26: 191; 11-27: 289; 11-29: 68; 11-30: 3,716.
- 154,621 snapshot rows. Amber won 51.2 % of matches. 482 matches (2.4 %) have a leaver and
  are dropped at training time, leaving 19,521.

**DLNS** (`datasets/dlns.manifest.json`): 548 matches in 292 series (500 `eligible`, 48
`eligible_no_sides`), 2025-08-13 to 2026-12-11, 26 gameplay patches, 4,262 snapshot rows;
skipped: 1 forfeit, 2 pending, 4 unavailable. Amber won 52.2 %.

## 6. Known limits

- Snapshots exist only every 3 minutes (5 after minute 15). Souls between snapshots cannot be
  defined without using a later sample, so no extra rows are interpolated.
- `net_worth` is what the API calls souls. Whether the broadcast's team total shows exactly
  the same quantity was not checked here (it needs footage aligned to a payload).
- The registry's `patches.csv` is the only patch source; a patch missing there is invisible.
