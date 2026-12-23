# Broadcast layouts

`vision/layout.py` holds the `LAYOUTS` registry; `PROFILES` is an alias for it.
`detect_layout(image)` returns `(name, score)`, or `(None, best)` when no layout fits.

| Name | Used in | Differences from dlns_2026 |
|---|---|---|
| `dlns_2026` | weeks 40–59 (Feb–Dec 2026) | reference; values unchanged |
| `dlns_2026_01` | week 20 (3AxyKVDgErI, Jan 2026) | older top bar; player boxes at different x and y; sapphire hue 108–125 |
| `dlns_2025_08` | week 01 (O6CLG-6Vufw, Aug 2025) | same top bar as 2026_01; different player x and y; amber needs v ≥ 120 |

Week 40 (dzTBAt8Ec7c, May 2026) already uses the dlns_2026 HUD.

The older soul totals are translucent, so hud's faction rule (v ≥ 140) misses amber. For
that reason `LayoutProfile.faction_hsv` and `layout.bar_faction(image, layout)` were added.

## Detection

A layout qualifies only when both soul bars show their faction under the layout's own rule.
Its score is the share of the 12 player soul boxes that show the expected side colour, and it
needs at least 0.5.

Results, one frame every 20 s over the whole VOD:

- Week 01: 141 of 295 frames read dlns_2025_08 and 154 read None (non-game). No frame was
  given another layout.
- Week 20: 154 of 264 frames read dlns_2026_01 and 110 read None. No frame was given another
  layout.
- Single frames: week 40 and a dev highlight read dlns_2026; desk, draft and scoreboard
  frames read None.

## Validation against the API (label_source `api`, `eval/cv_eval.py`)

The scans used `--reader vision` with `layout.bar_faction` patched in. They were
interrupted early because the machine was heavily loaded.

| Game | Frames live | Clock accept | Team souls, floor-k exact |
|---|---|---|---|
| week 01 g1 38787362 (from 700 s) | 403 | 0.9926 | 2/4 (amber 2/2, sapphire 0/2) |
| week 20 g1 50428333 (from 860 s) | 333 | 0.9823 | 1/2 (amber 1/1, sapphire 0/1) |

- **Sapphire misses (1–1.4k low).** I checked one by eye (week 01, clock 3:02). The broadcast
  HUD itself shows 11k there, while the API gives 12,389 at 3:00. The HUD changes to 12k at
  3:05. So the miss is HUD/API timing, not OCR.
- **OCR misreads.** The soul text reads "I1k"/"Ilk", which parses as 11k. The match ID in
  week 01 read 18717362 instead of 38787362.
- **Slot mapping.** cv_eval could not map the HUD player slots to players in week 20 (death
  evaluation skipped). In week 01 it mapped them.
