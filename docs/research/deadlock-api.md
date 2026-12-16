# Deadlock API: endpoint and data-availability matrix (for the DLNS stats dashboard)

Researched 2026-12-15/16 UTC. **[V]** = verified (I called it live). **[D]** = documented only (taken from the OpenAPI spec).
Total live HTTP calls: about 28, plus 3 read-only SQL queries through the Deadlock MCP data-lake tool.

Evidence sources:
- OpenAPI spec (the real URL): **https://api.deadlock-api.com/openapi.json** (OpenAPI 3.1.0, 562 KB) [V]. The Swagger/Scalar UI is at https://api.deadlock-api.com/docs [V].
- Data lake manifest: https://data.deadlock-api.com/v1/manifest.json [V]. Data-dumps page: https://deadlock-api.com/data-dumps [V].
- **https://assets.deadlock-api.com no longer exists.** It returns NXDOMAIN; I checked through Cloudflare DoH [V]. The assets API now lives under **`https://api.deadlock-api.com/v1/assets/*`**. Image files are served from `https://assets-bucket.deadlock-api.com/assets-api-res/...` [V].
- Raw responses (including the 1.4 MB match 152324662 payload) were saved locally during research and are not committed; they can be re-fetched from the endpoints below.

---

## 1. Cross-cutting behaviour

| Topic | Finding | Status |
|---|---|---|
| Auth | **Optional** for every public GET. Two security schemes are defined: header `X-API-KEY` and query `api_key`; patron endpoints also accept `Authorization: Bearer`. A key only gives larger rate-limit buckets and "a larger share of the queue". Only `/v1/patron/*` requires a key (linked to Patreon). Every call I made worked without a key. | [V] no-key; [D] key |
| Rate limits (documented) | Each endpoint lists IP / Key / Global limits in its description. Key values: **match metadata by id**: from cache 100 req/s, from S3 100 req/10s per IP, **from Steam 2 req/h per IP** (20/h with a key, 300/h global). **Salts**: from DB 100 req/s, from Steam 2 req/h. **ClickHouse budget** (shared by all analytics, `/v1/matches/metadata` bulk, match-history, players/hero-stats, mate/enemy stats, GraphQL): IP 26,000 MB/min and 65,000 MB/h; Key 104,000 MB/min and 520,000 MB/h. It is charged by compressed MB read (`X-CH-Read-Compressed-Bytes`). Bulk metadata costs 2.7 units per MB. At most 16 concurrent requests per server, otherwise 429 with `Retry-After: 1`. **Steam profiles**: 60k accounts/min per IP for reads; refresh 3 req/min. **/v1/sql**: 2 req/min and 20 req/h per IP (deprecated). Info/patches/custom match-id: 100 req/s. | [D] |
| Rate-limit headers | IETF-draft style, **not** `x-ratelimit-*`: `ratelimit-limit`, `ratelimit-period`, `ratelimit-remaining`, `ratelimit-reset`. They appear only on ClickHouse-budget endpoints: analytics gave `26000/60`, match-history gave `65000/3600`. `x-ch-read-bytes`, `x-ch-read-compressed-bytes`, `x-ch-elapsed-ms` and `x-ch-read-rows` appear on DB-backed responses. **No rate-limit headers** came back on `/v1/matches/{id}/metadata`, steam, rank or assets. Observation: match-history showed `ratelimit-remaining: 11372` of 65000/h on my first call, so the hourly budget may be shared or partly used already. | [V] |
| Overload | 503 with `Retry-After` when the DB queue is full. 504 on query timeout; the same query then fails fast for a few minutes. | [D] (info.description) |
| Caching | Behind Cloudflare plus Caddy. `/v1/matches/{id}/metadata` and `/raw`: `cache-control: public, max-age=604800` (7 days), weak ETag, `cf-cache-status: HIT` (age 275,563 s, so someone had already fetched this match). Bulk metadata and salts: `max-age=120, swr=120`. Analytics: `max-age=3599, swr=1200`. Match-history and rank: `max-age=300`. Steam profiles: `max-age=3600`. Assets: `max-age=3600, swr=7200, stale-if-error=172800`. A 404 from bulk metadata: `no-store`. Manifest: `max-age=60`. | [V] |
| CORS | `access-control-allow-origin: *` and `access-control-expose-headers: *` on API responses. The asset bucket also sends ACAO `*`. data.deadlock-api.com sends ACAO `*` and exposes Content-Range, ETag and Accept-Ranges, so DuckDB-WASM range reads would work from a browser. | [V] |
| Pagination | No cursors. List endpoints use `limit` (bulk metadata: default 1000, max 10000; scoreboards: default 100, max 10000) plus `start` (scoreboards, builds), or `min_match_id`/`max_match_id` and `min_unix_timestamp`/`max_unix_timestamp` windows with `order_by`/`order_direction`. Bulk metadata also supports `format=ndjson`. Match-history returns the full list (1669 rows for one account). | [D]/[V] |
| Versioning | Path versions `/v1/` and `/v2/`; only `/v2/patches` exists at v2. Spec `info.version` is 0.1.0. Asset endpoints accept `client_version` (game build), and `/v1/assets/client-versions` lists the available builds (latest 6913). Deprecated: `/v1/patches` (use v2) and `/v1/sql` (use the data lake or MCP). The `average_badge_team0/1` fields have been null since 2026-07-30; use `average_badge`. | [V]/[D] |
| License / terms | API code is MIT (https://github.com/deadlock-api/deadlock-api). The spec carries a disclaimer: "not endorsed by Valve … Valve and all associated properties are trademarks…". The spec says nothing explicit about asset (art) licensing. Generated clients: https://github.com/deadlock-api/openapi-clients. | [D] |

---

## 2. Endpoint matrix

### 2a. Match data (top priority)

| Endpoint | Params | Returns / key fields | Private lobby? | Status |
|---|---|---|---|---|
| `GET /v1/matches/{match_id}/metadata` | `is_custom` (bool, undocumented semantics), `disable_steam` (bool: if not in S3, return an error instead of falling back to Steam) | Full parsed `CMsgMatchMetaDataContents` as JSON, plus `hero_build_ids`, `pregame_hero_ids` and `banned_hero_ids` (from demo analysis; empty when there is no demo). Structure in §3. | **Yes, served.** Match 152324662 has `match_mode: 2` (PrivateLobby) and returned 200 with 1.4 MB. Calling it with `is_custom=true` returned a byte-identical response. | [V] |
| `GET /v1/matches/{match_id}/metadata/raw` | same | Raw `.meta` file as `application/octet-stream`. Despite the `.bz2` name, newer files are **zstd** (magic `28 b5 2f fd`, which I saw). Protobuf `CMsgMatchMetaData` / `CMsgMatchMetaDataContents` from SteamDatabase/Protobufs. **232 KB** against 1.4 MB for the JSON. | Yes | [V] |
| `GET /v1/matches/metadata` (bulk) | `match_ids` (comma list, **max 1000**), `account_ids`, `only_filtered_players`, `hero_ids`, time/match_id/duration/badge ranges, `include_info` (default true), `include_more_info`, `include_objectives`, `include_mid_boss`, `include_player_info`, `include_player_kda`, `include_player_items`, `include_player_stats`, `include_player_final_stats` (last sample only, cheap), `include_player_death_details`, `include_player_damage_matrix` (end-of-match totals per stat_type/source/dealer/target plus `slot_hero_ids`), `extra_match_columns`, `extra_player_columns`, `order_by`, `limit`, `format=json\|ndjson` | ClickHouse-flattened match rows: `match_id`, `start_time` (string), `winning_team` ("Team1"), `duration_s`, `match_outcome`, `match_mode` ("PrivateLobby"), `game_mode`, `average_badge`, `not_scored`, `mid_boss[]`, `objectives[]` (with **named** `team_objective`, e.g. "Tier1Lane1"), `players[]` (account_id, hero_id, slot, team, K/D/A, net_worth, last_hits, denies, ability_points, assigned_lane, player_level, abandon_match_time_s, accolades, plus hero_build_id and pregame_hero_id), `banned_hero_ids`. **No `match_paths`.** The damage matrix comes only as totals. | **Yes, but only with `match_mode=private_lobby`.** The default filter is `ranked,unranked`, and without it the response was `404 {"error":"No matches found"}`. With it: 200, 64 KB for one match with info/objectives/mid_boss/player info/KDA. | [V] |
| `GET /v1/matches/{match_id}/salts` | `disable_steam` | `cluster_id`, `metadata_salt`, `replay_salt`, `metadata_url` (Valve replay CDN), `demo_url`. For 152324662: metadata salt present, **`replay_salt: null` / `demo_url: null`**, so no demo is available and demo-derived fields (builds, bans, pregame swaps) are empty. | — | [V] |
| `GET /v1/matches/custom/{party_id}/match-id` | party_id | Match id of a custom lobby (for lobbies created through `POST /v1/matches/custom/create`). Could help if the tournament runs lobbies through the API. | — | [D] |
| `POST /v1/matches/custom/create`, `/{lobby_id}/ready\|unready\|start\|leave` | body | Create and drive a custom lobby through the API's bot. | — | [D] |
| `GET /v1/matches/active`, `/active/raw` | account_id(s) | Currently live matches (top matches the bots watch). | — | [D] |
| `GET /v1/matches/{id}/live/url`, `/v1/matches/live/urls`, `/v1/matches/demo/live/query` (SSE), `POST /v1/matches/demo/query`, `/demo/schema` | — | Live broadcast and demo SQL querying. Needs a demo or broadcast; spectating is rate-limited (6 req/h per IP without a key). | — | [D] |
| `GET /v1/matches/recently-fetched` | — | Recently ingested matches. | — | [D] |

### 2b. Players

| Endpoint | Params | Returns | Status |
|---|---|---|---|
| `GET /v1/players/{account_id}/match-history` | `force_refetch` (1 req/h per IP) | Array of `PlayerMatchHistoryEntry`: match_id, hero_id, hero_level, start_time, game_mode, match_mode, player_team, player_kills/deaths/assists, denies, net_worth, last_hits, match_duration_s, match_result, player_match_outcome, objectives masks, ranked_* fields, abandoned_time_s. Served from ClickHouse; live Steam data only if the account is a friend of an API bot. **It included private-lobby match 152324662** (match_mode 2). One account returned 1669 rows and 1.0 MB. | [V] |
| `GET /v1/players/steam?account_ids=` | up to 1000 ids (SteamID3 or 64), `refresh` | `SteamProfile`: account_id, **personaname**, profileurl, avatar/avatarmedium/avatarfull, realname, countrycode, friends, last_team_avg_badge, matches_played_last_30d, last_updated. All 3 tested accounts had a personaname. | [V] |
| `GET /v1/players/steam-search` | search_query, limit | Find account_id by Steam name. | [D] |
| `GET /v1/players/rank?account_ids=` / `/{id}/rank` | ids | badge (tier*10+subrank), rank, subrank, last_match{…rank progress}. | [V] |
| `GET /v1/players/rank/image`, `/{id}/rank/image` | format=webp | Rank badge image (binary). | [D] |
| `GET /v1/players/hero-stats` | account_ids, hero_ids, match_mode, time and match_id ranges | Per-account, per-hero aggregates (matches, wins, kills, per-min rates, accuracy, damage…). | [D] |
| `GET /v1/players/{id}/mate-stats`, `/{id}/enemy-stats` | match_mode, ranges, `same_party` | Teammate and opponent records. Take match_mode and ranges but **no** account_ids list. | [D] |
| `GET /v1/players/region`, `/{id}/region` | — | Player region. | [D] |

### 2c. Analytics: can we compute stats server-side for our match set?

**No endpoint except bulk metadata accepts a list of `match_ids`.** Every analytics endpoint accepts **`match_mode=private_lobby`** (valid values: unranked, private_lobby, coop_bot, ranked, server_test, tutorial, hero_labs; **default ranked,unranked**), plus `min_match_id`/`max_match_id`, `min_unix_timestamp`/`max_unix_timestamp`, and on most endpoints `account_ids`. **Verified:** `hero-stats?match_mode=private_lobby&min_match_id=152324662&max_match_id=152324662` returned exactly the 12 heroes of this match, each with matches=1 [V]. `scoreboards/players` with the same filters plus `account_ids` and `min_matches=1` returned correct per-player kills [V]. **The default `min_matches=20`** on scoreboards, synergy, counter and item-stats returned `[]` until I overrode it [V].

Caveat: the data lake shows about **887 private-lobby matches on 2026-12-11 alone** [V via MCP SQL]. A match-id or time window therefore also catches unrelated custom games. Combine it with `account_ids` (the roster) to get close, but a roster player's non-tournament scrims would still leak in. Exact stats need a client-side computation over the curated list.

| Endpoint | account_ids? | Notable params / output | Status |
|---|---|---|---|
| `/v1/analytics/hero-stats` | yes (`account_id`, `account_ids`) | bucket (time/badge/net worth), item/ability-order filters. Returns per-hero wins, losses, matches, total_kills/deaths/assists/net_worth/last_hits/denies/player_damage/damage_taken/boss/creep/neutral damage, shots hit/missed, permanent buffs. | [V] |
| `/v1/analytics/hero-counter-stats` | yes | same_lane_filter, enemy networth, min_matches (default 20). | [D] |
| `/v1/analytics/hero-synergy-stats` | yes | same_lane_filter, min_matches (default 20). Returns pairs hero_id1/2, wins, matches_played, kills1/2… | [D] |
| `/v1/analytics/hero-comb-stats` | yes | comb_size, include/exclude (enemy) hero ids. | [D] |
| `/v1/analytics/hero-ban-stats`, `/hero-swap-stats` | **no** | Ban and swap rates. These depend on demo analysis. | [D] |
| `/v1/analytics/item-stats` | yes | hero_id(s), enemy_hero_ids, bought_at windows, item_order, min_matches. | [D] |
| `/v1/analytics/item-permutation-stats`, `/item-flow-stats` | yes | Item combos and purchase flow by phase. | [D] |
| `/v1/analytics/item-wpa-stats` | **no** | Win-probability-added per item. | [D] |
| `/v1/analytics/build-item-stats` | no | Only hero_id and build-update timestamps. | [D] |
| `/v1/analytics/hero-build-stats[/{hero_id}]` | yes | Needs hero_build_id from the demo. | [D] |
| `/v1/analytics/ability-order-stats`, `/ability-order-tree`, `/ability-max-first-stats` | yes | Ability order. | [D] |
| `/v1/analytics/scoreboards/players` | yes (`account_ids` only) | sort_by (matches, wins, winrate, kills, avg_kills_per_match, damage…), hero_id, start/limit, min_matches (default 20). Returns rank, account_id, value, matches. | [V] |
| `/v1/analytics/scoreboards/heroes` | yes | Hero scoreboard by metric. | [D] |
| `/v1/analytics/player-stats/metrics` | yes | Percentile-type metric distributions. | [D] |
| `/v1/analytics/player-performance-curve` | yes | Stats over match time. | [D] |
| `/v1/analytics/kill-death-stats` | yes | Kill and death position rasters (heatmap). | [D] |
| `/v1/analytics/lane-matchup-stats`, `/lane-soul-curve` | yes | "Subject to change". | [D] |
| `/v1/analytics/game-stats`, `/buff-stats` | yes | Match-level aggregates and power-up buffs. | [D] |
| `/v1/analytics/badge-distribution` | no | — | [D] |
| `POST /v1/graphql`, `GET /v1/sql` | n/a | GraphQL (1.5x ClickHouse units). SQL is deprecated: 2/min and 20/h per IP, max 100k rows. Use the data lake instead. | [D] |

### 2d. Static/game data

| Endpoint | Returns | Status |
|---|---|---|
| `/v1/assets/heroes` (`only_active`, `language`, `client_version`) | 44 active heroes (977 KB). Fields: id, name, class_name, hero_type, complexity, `images{}`, colors, starting_stats, scaling_stats, items (signature abilities), tags, player_selectable/disabled/in_development… All 12 match hero ids resolved (Paige, Venator, Holliday, Mirage, Warden, Shiv, Billy, Solomon, Paradox, Calico, Pocket, Lash). Also `/heroes/{id}` and `/heroes/by-name/{name}`. | [V] |
| `/v1/assets/items` | 782 entries, 6.5 MB (437 ability, 250 upgrade, 95 weapon). Fields: id, class_name, name, type, image/image_webp, shop_image(_webp), item_slot_type (weapon/vitality/spirit), item_tier, cost, shopable, is_active_item, heroes, properties, tooltip_sections, upgrades. **All 421 item_ids in the match resolved.** Filtered variants: `/items/{id_or_class_name}`, `/by-type/{type}`, `/by-slot-type/{slot}`, `/by-hero-id/{id}`. | [V] |
| `/v1/assets/ranks`, `/ranks/{tier}`, `/ranks/{tier}/{subrank}/image` | 12 tiers (0 = Obscurus … 11 = Eternus). Fields: name, color, images{large, small, chalk, `large_subrankN` …}. | [V] |
| `/v1/assets/ranked-seasons`, `/accolades`, `/build-tags`, `/generic-data`, `/map` (objective positions, map image), `/misc-entities`, `/npc-units`, `/modifiers`, `/colors`, `/convars`, `/icons`, `/images`, `/sounds`, `/fonts`, `/models` | Lookup tables. `/accolades` decodes `players[].accolades[].accolade_id`. `/map` maps objective ids to positions and holds map bounds for `match_paths`. | [D] |
| `/v1/assets/client-versions` | List of game builds that have asset data (… 6911, 6912, 6913). | [V] |
| `/v1/assets/steam-info` (`/all`) | Current build: client_version 6913, version_datetime 2026-12-11T20:14:24, which is US Pacific time (no zone given), i.e. 2026-12-12 04:14 UTC (correction from phase 2, evidence in `docs/build.md`). `/all` gives the history, which lets you map a match `start_time` to a build. | [V] |
| `/v2/patches` | 30 entries from forum plus Steam news: title, pub_date, link, guid, content (HTML), source. | [V] |
| `/v1/patches/big-days` | Major patch dates. | [D] |
| `/v1/leaderboard/{region}[/{hero_id}]` | Ranked leaderboard. | [D] |
| `/v1/builds`, `/v1/builds/{hero_id}/{build_id}` | In-game hero builds (to resolve `hero_build_ids`). | [D] |
| `/v1/info`, `/v1/info/health` | Table sizes, `fetched_matches_per_day` (541,526). | [V] |

---

## 3. Match 152324662: actual payload [V]

- **Size:** 1,435,455 bytes of JSON (about 299 KB gzipped); 232 KB raw protobuf (zstd). Served from the Cloudflare cache in 87 ms.
- Where the bytes go: `match_paths` 699 KB, `players` 651 KB, `damage_matrix` 354 KB.
- **Top level:** `match_info`, `hero_build_ids` `{}`, `pregame_hero_ids` `{}`, `banned_hero_ids` `[]`. All three are empty because there was no demo (`replay_salt` null).

### match_info fields
`match_id` 152324662; `start_time` 1796985097 (2026-12-11 10:31:37 UTC); `duration_s` 2591; `winning_team` 1; `match_outcome` 0; `game_mode` 1 (normal); **`match_mode` 2 (PrivateLobby)**; `game_mode_version` 2; `objectives_mask_team0/1`; `legacy_objectives_mask` null; `is_high_skill_range_parties`, `low_pri_pool`, `new_player_pool` (all false); `average_badge_team0/1` 0; `rewards_eligible` false; `not_scored` false; `ranked_type` 0; `rank_interval` 0; `bot_difficulty` 0; `corrupted_penalty_seed`; `team_score` []; `match_tracked_stats` []; `teams` [{team, team_tracked_stats: []}]; `street_brawl_rounds` []; `watched_death_replays` []; `extra_messages` []; `custom_user_stats` (id-to-name dictionary for per-player custom stats, e.g. "Enemy Hero Accuracy##Shots", "Bullet Stats##HeroHitRate"); `objectives`; `mid_boss`; `match_pauses`; `damage_matrix`; `match_paths`; `players`.

### players[] (12 players; team 0 is slots 1–6, team 1 is slots 7–12)
`account_id` (SteamID3), `player_slot`, `team`, `hero_id`, `kills`, `deaths`, `assists`, `net_worth`, `last_hits`, `denies`, `ability_points`, `level`, `assigned_lane` (1/4/6), `abandon_match_time_s`, `player_match_outcome`, `death_details[]` {game_time_s, time_to_kill_s, killer_player_slot, death_pos{x,y,z}, killer_pos, death_duration_s}, `items[]` (31 for player 0) {game_time_s, item_id, upgrade_id, **sold_time_s**, flags, imbued_ability_id, upgrade_info}. Items include ability unlocks and upgrades (`upgrade_info >> 16` = 1/3/7/15). Further fields: `stats[]` (snapshots), `stats_type_stat` (unlabelled float array), `accolades[]` {accolade_id, accolade_stat_value, accolade_threshold_achieved}, `power_up_buffs[]` {type, value, is_permanent, pickup_times_s[], pickup_stat_values[]}, `pings[]` {ping_type, ping_data, game_time_s}, `hero_xp_rewards`, `hero_data` {hero_xp 0, hero_equips null}. Null or empty here: `mvp_rank`, `player_rank_data`, `ability_stats`, `book_rewards`, `player_tracked_stats`, `rewards_eligible`.

### Timeline / stats snapshots
`players[].stats[]` holds 11 samples at t = 180, 360, 540, 720, 900, 1200, 1500, 1800, 2100, 2400, 2591 (end). Each sample has: time_stamp_s, net_worth, gold_player, gold_player_orbs, gold_lane_creep(_orbs), gold_neutral_creep(_orbs), gold_boss(_orb), gold_treasure, gold_denied, gold_death_loss, kills, deaths, assists, creep_kills, neutral_kills, possible_creeps, creep_damage, player_damage, neutral_damage, boss_damage, denies, player_healing, self_healing, teammate_healing, player_barriering, teammate_barriering, ability_points, player_damage_taken, max_health, weapon_power, tech_power, shots_hit, shots_missed, hero_bullets_hit(_crit), damage_absorbed, absorption_provided, damage_mitigated, heal_prevented, heal_lost, self_damage, level, bullet_kills, melee_kills, ability_kills, headshot_kills, `gold_sources[]` {source, kills, damage, gold, gold_orbs}, `custom_user_stats[]` {id, value}.

**Data quirk:** the top-level K/D/A differs from the last `stats` sample for several players. For example, player slot 12 has top-level deaths 4, final sample deaths 6, and 4 death_details. Slot 10's kills are 10 versus 11. The top-level values match `death_details` and the bulk/ClickHouse rows. The cause is probably Rejuvenator revives or assist attribution. Pick one source and document it; I would use the top-level values.

### objectives (26 entries)
{team_objective_id (numeric here; bulk gives names like Tier1Lane1, Tier2Lane1, BarrackBossLane1, TitanShieldGenerator1…), team, destroyed_time_s (0 = not destroyed), first_damage_time_s, creep_damage, player_damage, player_spirit_damage, creep_damage_mitigated, player_damage_mitigated, legacy_objective_id}.

### mid_boss
4 kills: [{team_killed 0, team_claimed 0, destroyed_time_s 1115}, {0, 0, 1691}, {1, 1, 2068}, {1, 1, 2436}].

### match_pauses
[{game_time_s 9, pause_duration_s 0, player_slot 2}, {9, **240**, slot 2}, {739, 0, slot 11}, {739, 10, slot 2}]. These give per-player pause and unpause events with durations.

### damage_matrix
`sample_time_s` has 14 samples (180-second steps plus 2591). `source_details` {stat_type[], source_name[]} uses parallel arrays. Stat types: 0 damage, 1 healing, 3/5/7 others, 4 lethal damage, 6 crowd control in ms. `damage_dealers[]` {dealer_player_slot, damage_sources[] {source_details_index, damage_to_players[] {target_player_slot, damage[] (cumulative, right-aligned)}}}. Slot 0 means non-hero units. The spec documents in detail how to avoid double counting (group vs specific source).

### match_paths
{version 1, interval_s 1.0, x_resolution 16383, y_resolution 16383, paths[12] {player_slot, x_min, y_min, x_max, y_max, x_pos[2624], y_pos[], health[], combat_type[], move_type[]}}. About 1 sample per second per player, enough for heatmaps and movement replays.

### Bans/draft, names, versions
- **Bans/draft:** `banned_hero_ids` is empty and `pregame_hero_ids` is empty. These come from demo analysis only, and this match has no demo. There is no pick order in the metadata.
- **Player names: NO.** Only `account_id`. Use `/v1/players/steam` (current Steam personaname). The data lake table `steam_profile_observed_names` stores in-game names seen per match, but it has **0 rows** for this match [V via MCP].
- **Team / lobby names: NO.** There are only team 0/1 numbers. `party` is null in the data lake. Team identities must come from our curated list.
- **Patch / game version: NO.** There is only `game_mode_version` (2). Map `start_time` to a build with `/v1/assets/steam-info/all` or `/v2/patches`. The current build 6913 was published 2026-12-11 20:14 Pacific (2026-12-12 04:14 UTC), about 18 hours **after** this match, so the match ran on an earlier build (6909). Phase 1 read the time as UTC; corrected in phase 2 (`docs/build.md`).

---

## 4. Assets

- Hero images [V] (`/v1/assets/heroes[].images`): `icon_hero_card`, `icon_image_small` (portrait), `minimap_image`, `hero_card_critical`, `hero_card_gloat`, `top_bar_vertical_image`, `background_image`, … each in png and `_webp`. Example: `https://assets-bucket.deadlock-api.com/assets-api-res/images/heroes/inferno_sm.webp`.
- Item icons [V]: `image` / `image_webp` (e.g. `.../images/upgrades/mods_weapon/clip_size.webp`) and `shop_image(_webp)`. Ability icons are on the ability items.
- Rank images [V]: `/v1/assets/ranks[].images` holds `large`, `small`, `chalk` (png/webp) on the bucket, plus generated per-subrank badges at `https://api.deadlock-api.com/v1/assets/ranks/{tier}/{subrank}/image[?format=webp]`.
- Index endpoints [D]: `/v1/assets/images`, `/icons`, `/fonts`, `/sounds`, `/models`.
- Asset bucket response [V]: HEAD on an image returned 200, `image/webp`, ACAO `*`, `cf-cache-status: DYNAMIC`. Hotlinking works, but self-hosting copies is more robust for a static site.
- **License/terms:** the API itself is MIT. The art is extracted from the game files and is Valve's property. The API says only "not endorsed by Valve … Valve and all associated properties are trademarks or registered trademarks of Valve Corporation". I found no explicit asset license or usage grant. Valve's general fan-content stance is the usual basis for non-commercial use, but I did not check its terms in this research. Recommendation: non-commercial use, include the same disclaimer, and credit deadlock-api.com.

---

## 5. Data dumps / data lake [V]

- Manifest at `https://data.deadlock-api.com/v1/manifest.json` (1.6 MB, version 2315, DuckLake catalog, DuckDB v2.0.1, `max-age=60`).
- Tables: `match_player` (incremental, 2542 parquet files, **~987 GB**, start_time from 2024-04-29 to now, partitioned by match_id range; 164 flattened columns covering match and player data, items, stats arrays, death_details, accolades, `party`, `banned_hero_ids`, `hero_build_id`, `pregame_hero_id`, `demo_processed`), `match_salts`, `steam_profiles`, `steam_profile_observed_names`, `leaderboard`, `hero_leaderboard`, `player_cluster_matches`, `server_clusters`. There are also views `match_player_latest` (deduplicated) and `assets.*`, which read the live asset API.
- **No `damage_matrix`, `match_paths` or pauses** in the dump. Those exist only in the per-match metadata JSON or protobuf.
- Duplicates are real: this match has 24 rows (12 players x 2) in `match_player` [V], so use `match_player_latest` or dedupe.
- MCP endpoint: `https://api.deadlock-api.com/v1/mcp`. Limits: 30 queries/min, 300/h, 400/day; results capped at 1,024 rows and 50 KB.
- For about 100 matches, filtering a parquet file by `match_id` with DuckDB works, but per-match REST calls are simpler.

---

## 6. Limitations and risks for the dashboard

1. **Per-match REST calls are the right path.** `GET /v1/matches/{id}/metadata` once per curated id, stored as JSON or raw protobuf: 7-day cacheable, 100 req/10s from S3 per IP. Bulk `/v1/matches/metadata?match_ids=…&match_mode=private_lobby` (max 1000 ids) is a cheaper index without paths.
2. **Forgetting `match_mode=private_lobby`** on bulk and analytics endpoints silently returns 404 or `[]`, because the default is ranked,unranked. Also override `min_matches` (default 20).
3. **No server-side "these match_ids only" analytics.** The closest filter is a match-id or time window plus `account_ids`, which still risks contamination from other private lobbies (about 887 per day). Compute stats client-side from stored metadata.
4. **Steam fallback is very limited.** If a match is not yet in their S3 or cache, fetching it from Steam is limited to 2 req/h per IP (20/h with a key) and needs salts. Private-lobby matches only reach the DB if their bots or ingest see them. Fetch soon after each match and archive the JSON; set `disable_steam=true` to fail fast. Retention of their S3 copies is undocumented.
5. **Demo-derived data is usually missing:** bans, pregame swaps and hero_build_id need a demo or replay salt. This match has `replay_salt: null`. The ban/draft phase is not available from this API for our matches unless a demo is captured.
6. **No names:** neither team names nor player names are in the metadata. Steam personanames are current (not historical), can change, and may be missing for private profiles. `realname` and `countrycode` are personal data; do not display them. The API site links a "Data Privacy" page.
7. **No patch or game version in the match.** Derive it from date versus `steam-info/all` or `/v2/patches`. Asset endpoints can be pinned with `client_version`, but item and hero names and costs can change between patches.
8. **Field quirks:** top-level K/D/A differs from the final `stats` sample. `average_badge_*` is 0 or null for private lobbies (no ranks). `stats_type_stat` is unlabelled. `pings[].game_time_s` holds values like 65530 (pre-game wraparound). Stats snapshots are coarse (3–5 minute steps); `match_paths` gives 1-second positions and health.
9. **Account privacy:** match-history only shows stored data unless the account is a friend of an API bot (or a patron prioritizes it). Our curated match list avoids depending on that.
10. **Deprecations:** `/v1/sql` is being removed and `/v1/patches` is replaced by v2. The `assets.deadlock-api.com` host is gone; old tutorials and clients that use it will break.
