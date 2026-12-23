# Agent report: portrait state (contract §6.3)

Branch `research/li-portraits`. Details, tables and method in [portraits.md](../readers/portraits.md).

## Built

- `src/dlns_live/vision/portrait_state.py`: `read_portrait_state(image, layout, model=None)
  -> {"left"|"right": [PortraitState] * 6}`, `PortraitState(hero_id, hero_conf, respawn_s,
  respawn_conf, rejuv, rejuv_conf)` (frozen dataclass), plus `read_rejuv_credits(image,
  layout) -> {screen: (credits 0-3 | None, conf)}` and `PortraitModel`.
- `src/dlns_live/vision/portrait_state_model.npz` (82 KB): hero and digit weights.
- `src/dlns_live/tools/train_portraits.py`, `src/dlns_live/tools/eval_portraits.py`.
- `tests/portraits/` (20 tests, 10 crops of 1.4-4 KB) and `docs/readers/portraits.md`.

## Results on the held-out EU finals (109111762 / 109130915)

| Reader | Label source | Result |
|---|---|---|
| Hero, per frame | api | reported on 80% / 75% of known-hero portraits, precision 1.000 / 0.9999; unknown heroes reported on 0.08% / 5.4% of their frames |
| Hero, per slot (vote >= 50% of frames) | api | 8/9 and 9/10 known slots right, 0 wrong, 0 of 5 unknown slots given a hero |
| Respawn | api | coverage 0.942 / 0.969; exact 0.624 / 0.698; within 1 s 0.966 / 0.975 |
| Rejuvenator present | manual | P 1.000 / 0.997, R 0.945 / 0.950 (claimant's box, 4 held-out windows) |
| Rejuvenator present | api | P 0.972 / 0.996, R 0.852 / 0.958 (lower bound: spent credits) |

Coverage: 18 of the league's 44 heroes (51% of league picks) are learnable from the two
development games. Latency: CPU median 4.1 ms per frame for all readers on 12 portraits
(3.0 ms with `cv2.setNumThreads(1)`); wall median 5-7 ms, wall p95 80-93 ms measured under a
load average of ~90 from other jobs.

## Findings the lead should know

1. **The Rejuvenator is not a portrait glow on these broadcasts.** It is one yellow winged
   icon per credit under the claiming side's team souls box; icons vanish when a credit is
   spent (a 3-2-1 countdown on a portrait) or about 180 s after the claim (measured on 4
   kills: 178-179 s between first and last frame with icons). The cyan portrait glow is
   something else (seen before any Mid Boss kill, on the non-claiming side). The comment
   in `tests/test_portrait_real.py` ("cyan Rejuvenator glow on left 1 and 2") is therefore
   wrong; the Rejuvenator in that frame (`top_g2_5327.jpg`) is the single icon under amber.
2. **API respawn truth is wrong at game end**: deaths in the last 35 s show 4-20 s less on
   the HUD than `death_duration_s` (24 tiles checked by eye, reader correct in all).
3. **The API omits Rejuvenator revives**: 27 of the 33 numbers read on "alive" portraits in
   the held-out games are real 3-s countdowns at the moment a credit disappears.

## Changes wanted outside my files

- `vision/layout.py`: add to `DLNS_2026.extra` the icon boxes
  `"rejuv_left": (848, 144, 934, 190)`, `"rejuv_right": (986, 144, 1072, 190)`
  (`portrait_state.REJUV_BOXES` is used as a fallback for the layout named `dlns_2026`).
- `vision/hud.py`: `HudObservation.portraits = read_portrait_state(image, layout)` when
  `in_game` (load the model once: `PortraitModel.load_default()` and pass it).
- Engine: vote heroes per slot over a game (rule in portraits.md), smooth countdowns,
  derive `<side>_rejuv_active` from credits > 0 and `<side>_dead_s` from `respawn_s`; treat
  a 3-s countdown with a credit drop as a revive, not a death.
- `tests/test_portrait_real.py`: fix the Rejuvenator comment (finding 1).

## Not done

- Heroes outside the 18 seen in development (needs footage of them).
- What the cyan portrait glow means.
- The other side's icon box in each claim window was not labelled by eye (only the
  claimant's), so the manual metric covers the claimant's box only; the API metric covers
  both sides.
- No held-out latency measurement on an idle machine.
