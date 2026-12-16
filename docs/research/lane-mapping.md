# Lane mapping: objective lanes, player `assigned_lane`, and observed lanes

Researched 2026-12-15 (phase 1, API & domain agent). **[V]** = verified against data.
Live calls: `GET /v1/assets/map`, `GET /v1/matches/152343093/metadata`, and one bulk
`GET /v1/matches/metadata?match_ids=38787362,152343093,152324662&match_mode=private_lobby&include_objectives=true&include_player_info=true`.
These are the three fixture matches in `tests/fixtures/matches/`.

## Verdict

| Raw numbering | Mapping | Status |
|---|---|---|
| Objective lane (`Tier1Lane{n}` …) | 1 = left, 3 = center, 4 = right | **Verified** [V] (hand labels, map geometry) |
| Player `assigned_lane` (1/4/6) | **None exists** | Not a played-lane indicator in Night Shift lobbies [V] |
| Observed lane from `match_paths` | left/center/right by world `x`, 60–300 s | **Verified** on 36 player-matches [V] |

`assigned_lane` is therefore never translated (`lane_of_assigned_lane` always raises). Lane
stats should use the **observed** lane (`dlns.domain.lane_geometry.observed_lane`). This differs
from plan §9, which expected to freeze a 1/4/6 mapping. See "Consequence for the plan" below.

## Coordinates

- The `/v1/assets/map` response gives objective positions only as minimap fractions
  (`left_relative`, `top_relative`). Its 51 `neutral_camps` carry both world `position` and
  minimap fractions. All 51 fit
  `left_relative = 0.5 + x / 21504` and `top_relative = 0.5 − y / 21504` exactly, with a maximum
  error of 1e-16. 21504 = 2 × `radius` 10752. So `+x` points right on the minimap and `+y`
  points up.
- `team0_core` has `top_relative` 0.92, so Team0 (amber) is at the bottom. This matches the
  broadcast convention.
- Tier 1 guardian world `x` values (Team0, Team1): lane 1 (−9268, −8116), lane 3 (−1075,
  −1075), lane 4 (5965, 7053). Lane 1 is on the left, 3 in the center, 4 on the right. This
  agrees with the hand labels of Shift #06 map 2.
- Lane bands are split halfway between each lane's mean guardian `x`: left below −4883.5,
  right above 2717, center in between.
- `match_paths` decoding: `world = min + q / resolution × (max − min)`, per player and axis.
  This was checked against `death_details.death_pos`, which is independent world data: every
  early death lies within 400 units of the trail within ±2 s (`tests/api/test_paths.py`).

## Method

For each player, the trail was decoded for game time 60–300 s, after the walk out and before
rotations. Each sample was classified by `x` band, and the majority lane with its share was
recorded. Cross-check: for each destroyed Tier 1 guardian, I listed the enemies within 3000
units at the destruction second. For early falls these were mostly players observed in that
lane (for example, 152324662 `team1_tier1_1` at 442 s: slot 3, observed left). Falls after
about 10 minutes also include rotating players, so this check is only supporting evidence.

## Evidence

Observed lane per slot (share of samples in that lane ≥ 0.83 for every player; 33 of 36 ≥ 0.9):

| Match | Team0 slots 1–6 | Team1 slots 7–12 |
|---|---|---|
| 152324662 | R R L C C L | C L R C L R |
| 38787362 | L R C C R L | R C L R L C |
| 152343093 | L C C R L R | L C R C L R |

Each team has exactly two players per lane in every match (2/2/2).

Observed lane per `assigned_lane` value:

| Match | `assigned_lane` 1 | 4 | 6 |
|---|---|---|---|
| 152324662 | L C R C | R R R L | L C C L |
| 38787362 | L R L R | C L C L | R C C R |
| 152343093 | R R L L | L C R C | L C C R |

Each value covers all three lanes, even within one team in one match. For example,
152324662 Team0 `assigned_lane` 1 = slots 4 (center) and 6 (left). No relabelling of 1/4/6
can reproduce the observed pairs. The likely explanation, which is unverified: the game
assigns lanes at lobby start, and tournament players lane where their team decided.
`tests/domain/test_lane_geometry.py::test_assigned_lane_does_not_predict_observed_lane`
encodes this evidence.

## Objective id table (from bulk names) [V]

The per-match numeric objectives were matched to the bulk endpoint's named objectives on
(team, `destroyed_time_s`, `first_damage_time_s`, `player_damage`). Every id resolved
uniquely in at least one of the three matches, and no match contradicted another:

| id | name | kind | lane |
|---|---|---|---|
| 0 | Core | patron | — |
| 1 / 3 / 4 | Tier1Lane1/3/4 | guardian | 1/3/4 |
| 5 / 7 / 8 | Tier2Lane1/3/4 | walker | 1/3/4 |
| 9 | Titan | patron_phase | — |
| 10 / 11 | TitanShieldGenerator1/2 | shrine | — |
| 12 / 14 / 15 | BarrackBossLane1/3/4 | base_guardian | 1/3/4 |

Ids 2, 6 and 13 never occur. They are presumably the retired lane 2, and they are kept
unknown, so they raise. `tests/domain/test_objectives_live.py` (marked `network`) re-runs
the cross-check.

## Consequence for the plan

- `player_match.lane` should come from `observed_lane` (it is `NULL` when no lane holds ≥ 60 %
  of the window or paths are missing). The raw `assigned_lane` should be stored for reference
  only.
- Lane soul difference can be enabled on the observed lane once the stats owner accepts this
  method. The 2/2/2 split held on all six team-matches, but plan §9 should be updated by the
  plan owner.
- Limitations: three matches (two Shift #06 APAC, one week 1). Lane swaps after 300 s are not
  captured. The band boundaries assume the current map; a map change needs a new
  `/v1/assets/map` check.
