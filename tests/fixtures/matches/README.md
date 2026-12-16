# Match fixtures

Trimmed copies of real `GET https://api.deadlock-api.com/v1/matches/{match_id}/metadata`
responses (deadlock-api.com, MIT; game data © Valve). No API key was used. Payloads hold
Steam account ids (SteamID3) only, no names.

| File | Match | Context | Raw size | Raw sha256 |
|---|---|---|---|---|
| `152324662.json` | 152324662 | Night Shift #06 APAC, map 1 (2026-12-11) | 1,435,455 B | `a292369f…918b40` |
| `152343093.json` | 152343093 | Night Shift #06 APAC, presumed map 2 (2026-12-11, about 74 min after map 1) | 1,174,898 B | `dac89ce2…882033` |
| `38787362.json` | 38787362 | Night Shift week 1 (2025-08-14) | 773,130 B | `e84bec3d…03e158` |

## How they are made

Never edit these files by hand. Regenerate from a raw payload with:

```sh
uv run python -m dlns.api.trim RAW.json tests/fixtures/matches/<match_id>.json
```

`tests/api/test_trim.py` checks that re-trimming each fixture is a no-op.

## What the trim removes (`src/dlns/api/trim.py`)

- `match_info.damage_matrix` and `match_info.custom_user_stats`.
- Per player: `items`, `pings`, `stats_type_stat`, `accolades`, `power_up_buffs`,
  `hero_xp_rewards`.
- Per stats snapshot: `gold_sources`, `custom_user_stats`.
- Stats snapshots: only those at or before 900 s, plus the final (end-of-match) snapshot.
  The 1200–2400 s samples are dropped.
- `match_paths.paths[]`: `health`, `combat_type` and `move_type` are dropped. `x_pos`/`y_pos`
  are cut to the first 300 samples (about 5 minutes). `x_min`/`x_max`/`y_min`/`y_max` are
  kept as they are, because the quantized positions are relative to the full-trail range.

Everything else is kept unchanged: all match scalars, `objectives`, `mid_boss`,
`match_pauses`, the top-level player totals, and `death_details`. The output is compact JSON
with sorted keys.
