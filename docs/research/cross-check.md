# Ten-match statistical cross-check

Run date: 2026-12-16 (database and export built from commit `7d59e17`, 534 archived matches).
Required by plan §11 ("Validation") and §17 ("Statistical cross-check"), and by the phase 2
gate (§19): "ten-match cross-check documented with all differences explained".

**Result.** Every per-player number we show (hero, K/D/A, souls, damage, healing, last hits,
denies, level, win/loss) and every match number (duration, winning side, player count) agrees
exactly with dlns-stats and with the deadlock-api analytics in all ten matches: 2,408 values
compared against the external sources (4,022 including the database-versus-export check), with
0 numeric differences. There are three disagreements, all about **which team played
which side**. Two come from one registry row: week 4 EU finals game 2 (40948993) has its sides
reversed. That row was copied from the dlns-stats feed, and it flips the series winner. The
third is an error on a dlns-stats page (111701120); our data is right there.

**Update (phase 6 rerun).** The registry row of 40948993 has since been corrected from the
rosters, so the roster check now agrees 18/18 and the only differences left are on dlns-stats:
both 40948993 and 111701120 show the sides reversed there. All other numbers below are
unchanged; see [cross-check-full.md](cross-check-full.md).

## Method

`tools/cross_check.py` (read-only, needs the network, run by hand, not in CI):

```sh
uv run python tools/cross_check.py --db <dlns.duckdb> --pages <export>/pages \
    --cache <tmp>/cross-check --out <tmp>/cross-check/report.json
```

For each match the script loads **our** values from the database (`match`, `match_side`,
`player_match`: the columns the facts and pages use). It then compares the following sources
with them, value by value. Players are paired by account id:

| Source | What is compared | Usable? |
|---|---|---|
| **Export**: `pages/match/{id}.json` | every player stat, sides, teams, winner, duration | Yes. It checks that the export carries the database values unchanged |
| **dlns-stats**: `https://dlns-stats.co.uk/matches/{id}` | the server-rendered snapshot (`<article class="prerender">`): one table per team with `Player` (account id in the link), `Hero` (id in the link), `K/D/A`, `Souls`, `Damage`, `Result`. The summary line gives the winning team and the duration as `mm:ss` | Yes, for the 8 matches it lists. **Healing is not in the snapshot.** The React app shows it, but loads it from `/db/`, which robots.txt disallows, so healing is not compared against dlns-stats. No `/db/` URL was requested; the script refuses one. 9 page requests in total, ≥ 1.5 s apart, generic User-Agent |
| **deadlock-api analytics**: `GET /v1/analytics/game-stats` and `/v1/analytics/hero-stats` | match: `total_matches`, `total_players`, `avg_duration_s`, `team0_wins`/`team1_wins`. Per hero: `wins`, `total_kills/deaths/assists/net_worth/player_damage/last_hits/denies`. Per account: `avg_player_healing`, `avg_ending_level` | Yes, all 10 |
| **Rosters**: our own `player_match`, other games within ±14 days | per side: the team its six accounts played for most often in nearby games | Yes. This is the only source independent of the registry's `team_a_side` field |

### The API filter (tight window plus roster)

Every analytics call uses `match_mode=private_lobby`, `game_mode=normal`,
`min_match_id = max_match_id = <match>`, `min/max_unix_timestamp = start ± 1 day`, and
`account_ids`. Three calls per match: `game-stats` and `hero-stats` with the 12 roster accounts,
then `hero-stats` and `game-stats` for each account alone (24 calls). The single-account calls
tie each account to its hero and give per-player healing, which `hero-stats` lacks. A player's
side is the winning side if their hero row has a win. The script also checks the roster call
against the single-account calls (`api_self_check`): no mismatch was found.

With a one-id window the response is exactly one match. `total_matches = 1`,
`total_players = 12` and 12 hero rows came back for all ten matches, so no other private lobby
can leak in. `account_ids` filters **players**, not matches: one id gives `total_players = 1`.
That is why sums per account compare exactly.

Two API facts that `research/deadlock-api.md` does not mention:

- The analytics endpoints default `min_unix_timestamp` to **30 days ago**. Without an explicit
  lower bound, every match before mid-November 2026 silently returns `[]`. The first try
  returned nothing for 38787362, while 152324662 worked. The script always sends both bounds.
- `game-stats` for a whole match returns `avg_player_damage_taken == avg_player_damage`. Over
  all 12 players, the damage dealt to heroes is the damage heroes took. This is not a bug and
  is not compared.

### How independent the sources are

All three external views come from the same Valve match metadata: dlns-stats reads
`/v1/matches/{id}/metadata` from deadlock-api, and the analytics run on deadlock-api's
ClickHouse copy of it. So a match where all sources agree means our **derivation** is right:
top-level values rather than samples, the last stats sample for damage and healing, sentinel
handling, the Team0/Team1 → amber/sapphire mapping, and the export. It does not prove the game
data itself. What we can check is the curated layer (team ↔ side). There, dlns-stats is **not
independent**: our registry copies `team_a_side` from the dlns-stats repo feed (`dlns_repo`
source). The roster check is the independent arbiter.

## The ten matches

| # | Match | Event / game | Status | Duration | Winner (ours) | Why it is in the sample |
|---|---|---|---|---|---|---|
| 1 | 38787362 | Week 1 NA finals g1, Hydra Nation vs PKP | eligible | 1370 s | amber, Hydra Nation | Earliest week, NA; the dlns-stats audit's reference page |
| 2 | 38784717 | Week 1 EU finals g2, Abrahams vs 1win Team | eligible | 1830 s | amber, Abrahams | Earliest week, EU |
| 3 | 40948993 | Week 4 EU finals g2, Abrahams vs Buff Enjoyers | eligible | 1648 s | sapphire, Buff Enjoyers (registry) | Flagged by Codex as reversed sides in the registry. The side-attribution fix is in progress elsewhere |
| 4 | 47920488 | Week 16 EU finals g2, Abrahams vs Leviathan | eligible | 1771 s | amber, Abrahams | Most pauses of a weekly game (12 pause events, 280 s paused) |
| 5 | 70483196 | Week 31 EU finals g2, Abrahams vs Leviathan | eligible | 3056 s | amber, Abrahams | Longest weekly game |
| 6 | 111701120 | Week 59 NA qualifier g2, Requiem vs New Legacy | eligible | 899 s | sapphire, New Legacy | Recent week, NA, shortest `eligible` game |
| 7 | 85620955 | Open 1 qualifier R1 | eligible_no_sides | 663 s | amber | Open 1 game without sides; shortest counted game |
| 8 | 143856448 | Week 66, Yfp vs Cloud9 g2 | eligible_no_sides | 1827 s | sapphire | Most recent week (weeks 60–66 have no registry sides) |
| 9 | 152324662 | Shift #06 APAC finals g1, AUSKR vs Team Focus | eligible | 2591 s | sapphire, Team Focus | APAC; not on dlns-stats, so API only |
| 10 | 152343093 | Shift #06 APAC finals g2, AUSKR vs Team Focus | eligible | 2037 s | sapphire, Team Focus | APAC; not on dlns-stats, so API only |

**Abandons:** none could be included. No player in any of the 534 archived payloads has a
non-zero `abandon_match_time_s`: 0 of 6,408 `player_match` rows have `abandoned_s`, and the API
reports `abandon_rate = 0.0` for all ten matches. The abandon rule (§11) is covered only by
fixture tests.

## Results

Compared = values both sides had; a value a source does not show is not counted.

| Stat | Export (10 matches) | dlns-stats (8) | API analytics (10) | Rosters (8 with sides) |
|---|---|---|---|---|
| Players matched by account id | 120/120 | 96/96 | 120/120 | |
| Hero | 120/120 | 96/96 | 120/120 | |
| Kills, deaths, assists | 360/360 | 288/288 | 360/360 | |
| Souls (`net_worth`) | 120/120 | 96/96 | 120/120 | |
| Damage (`player_damage`, last sample) | 120/120 | 96/96 | 120/120 | |
| Healing (`player_healing`, last sample) | 120/120 | not shown | 120/120 | |
| Last hits, denies, level | 360/360 | not shown | 360/360 | |
| Player side | 120/120 | no sides | 120/120 | |
| Player won / lost | 120/120 | 96/96 | 120/120 | |
| Duration (s) | 10/10 | 8/8 (`mm:ss`, exact to the second) | 10/10 | |
| Winning side | 10/10 | no sides | 10/10 | |
| Players per match | 10/10 | 8/8 | 10/10 | |
| Team on each side | 16/16 | **10/12** | | **14/16** |
| Winning team | 8/8 | **5/6** | | |

Per match, the only differences are in 40948993 (2, rosters) and 111701120 (3, dlns-stats).
The other eight matches have none.

Notes on the definitions this confirms:

- **Damage** = `player_damage` of the last stats sample. It equals the dlns-stats "Damage"
  column and the API's `total_player_damage` in all 216 comparisons. This closes the open [A]
  of plan §11 ("confirm against dlns-stats on 3 matches"): confirmed on 8.
- **Healing** = last-sample `player_healing`. It equals the API's per-account
  `avg_player_healing` in 120/120.
- **Souls** = top-level `net_worth`. It equals dlns-stats "Souls" and the API's
  `total_net_worth`.
- **Duration**: pauses do not create a difference. Match 47920488, with 280 s of pauses, is
  1771 s everywhere (dlns-stats 29:31).
- **Winner**: the per-player Win/Loss on dlns-stats and the API's `team0_wins`/`team1_wins`
  agree with our `winning_side` in every match. That includes the two matches with team
  disagreements, so those disagreements concern only the team names attached to the sides.

## Every difference and its explanation

| Match | Source | Subject | Ours | Theirs | Explanation |
|---|---|---|---|---|---|
| 40948993 | rosters | amber side team | abrahams | buff-enjoyers | **Registry error, reversed sides** (below) |
| 40948993 | rosters | sapphire side team | buff-enjoyers | abrahams | Same |
| 111701120 | dlns-stats | amber side team | Requiem | New Legacy | **dlns-stats page error** (below); our registry is right |
| 111701120 | dlns-stats | sapphire side team | New Legacy | Requiem | Same |
| 111701120 | dlns-stats | winning team | New Legacy | Requiem | Same: both name the sapphire players as the winners, but call them different teams |

### 40948993: the registry has the sides reversed (confirms the Codex finding)

- In all three games of the week 4 EU finals (40943703, 40948993, 40953951), the same six
  accounts (35187362, 81662458, 87241154, 97533101, 298305257, 911856667) are on **amber**.
  The registry (`data/nightshift/games.csv` line 24, row `ns-week-04-eu-finals-g2`) puts
  `abrahams` on amber in game 2 only, and `buff-enjoyers` on amber in games 1 and 3.
- In other games within ±14 days, those amber accounts mostly play for buff-enjoyers, and the
  sapphire accounts for abrahams.
- dlns-stats repeats the registry's reading: its game 2 page lists the amber accounts under
  "Abrahams" and says "Buff Enjoyers won". Both come from the same feed field
  (`matches.json#/series/0/weeks/3/games/0/matches/1`, `team_a_side`), so dlns-stats cannot
  arbitrate here.
- **Impact:** the per-player stats are unaffected, because they are keyed by account. But
  `player_match.team_id`, `match_side`, `v_team_match_facts`, `roster_spell`, standings and
  head-to-head all attach this game to the wrong team. The **series result flips**. As
  registered, Buff Enjoyers win 2–1 (g1 amber win → BE, g2 sapphire win → BE, g3 sapphire win
  → Abrahams). Read from the rosters, Abrahams win 2–1 (g2's sapphire winners are Abrahams).
  Check this against the VOD before changing the row.
- This is a registry data error inherited from the upstream feed. It is not a code bug in
  `src/`. The side-attribution fix is in progress elsewhere; this check found nothing to change
  in the pipeline code.

The other Codex flag, **43837373** (week 8 NA finals g1), is not in the sample. The same roster
check confirms it: both games of that series have the same six accounts on sapphire, and those
accounts mostly play for hydra-nation. So game 1 is reversed and game 2 is right. As
registered the series stands 1–1 and is unresolved; read from the rosters, Hydra Nation win 2–0.

### 111701120: dlns-stats labels the teams the wrong way round on this page

- The dlns-stats page lists accounts 80488228, 107504213, 238401462, 322867138, 445350335 and
  1030320959 under "New Legacy" and says "Requiem won in 14:59".
- dlns-stats' own game 1 page (111682026, fetched for this check) lists the **same six
  accounts under "Requiem"**, and the other six under "New Legacy". Within one series the site
  contradicts itself.
- Our registry (from the feed's `team_a_side`: New Legacy amber in g1, sapphire in g2) agrees
  with the rosters: the g1 amber accounts are the g2 sapphire accounts. The roster check also
  agrees (amber requiem, sapphire new-legacy).
- So New Legacy won game 2. The likely cause is the one `discovery-review.md` found for the
  week 59 EU qualifier: the site's pages follow a side field that is unset for some games, and
  fall back to the "team A first" order. Not our bug; worth reporting to the dlns-stats
  maintainer.

## Pipeline bugs found

**None in `src/`.** Every derivation rule in `docs/build.md` gives the same numbers as both
external sources. The one real error is curated data: the reversed sides of 40948993 (and
43837373 outside the sample), copied from the upstream feed. It sits in
`data/nightshift/games.csv` and belongs to the side-attribution work already in progress.

## Supplementary: roster sweep over all eligible games

This is not part of the ten-match gate, but it is cheap with the same function
(`roster_majority` over `ROSTER_SQL`, ±14 days). Of the 409 `eligible` games, 20 have at least
one side with no majority team, and 16 have a side whose registry team differs from its roster
majority. Five of the 16 are clean swaps (both sides exchanged): 39943414, 40948993, 43837373,
48759374 and 57586402. The other eleven point at a third team: 43176704, 43842378 (only its
amber side, whose accounts mostly appear for cloud9), 46601607, 47054324, 47472140, 57604636,
57615842, 64221871, 90541069, 91699909 and 94031068. Players changing teams, or team identity
problems such as the week 14 Fearless Furies/Leviathan conflict, can cause those. The
heuristic is a lead for the side-attribution work, not a verdict: confirm each case on the VOD.

## Reproducing

- Raw responses are cached under `--cache`: `dlns/<id>.html` and
  `api/<id>/{game,hero}-stats[-<account>].json`, each with the HTTP status on the first line.
  A rerun makes 0 requests. The first run made 268 requests: 8 dlns-stats pages and 260
  analytics calls.
- `tests/cross_check/` tests the parsing and comparison offline. It uses a trimmed dlns-stats
  snapshot (player names replaced), the saved analytics responses for 152324662, and its
  exported page (`tests/fixtures/cross_check/`).
