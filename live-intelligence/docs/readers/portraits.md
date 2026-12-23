# Portrait state: hero, respawn countdown, Rejuvenator

`vision/portrait_state.py` reads the twelve top-bar portraits of one frame (contract §6.3):

```python
read_portrait_state(image, layout, model=None) -> {"left": [PortraitState] * 6, "right": [...]}
PortraitState(hero_id: int | None, hero_conf: float,
              respawn_s: int | None, respawn_conf: float,
              rejuv: bool | None, rejuv_conf: float,
              badge: bool = False)  # a status effect's yellow bar across the portrait
read_rejuv_credits(image, layout) -> {"left": (credits 0-3 | None, conf), "right": (...)}
```

`image` is a BGR frame at the 1920x1080 reference; crops come from
`layout.portrait_box(screen, slot)` (layout `DLNS_2026`). No state is kept between frames.
Weights: `vision/portrait_state_model.npz` (82 KB, numpy only at run time), fitted by
`tools/train_portraits.py`; scored by `tools/eval_portraits.py`.

## Data and splits

| Role | Recording | Match | Scan | Frames (1 fps, trusted clock) |
|---|---|---|---|---|
| development | NA finals `kSoLtekXbKk` | 112691800 | `kSoLtekXbKk` | 1795 |
| development | NA finals | 112714806 | `kSoLtekXbKk_g2` (first airing) | 1559 |
| development | NA finals | 112714806 | `kSoLtekXbKk_g3` (same match aired again) | 1647 |
| **held out** | EU finals `qp0mpcj7qYs` | 109111762 | `qp0mpcj7qYs` | 1734 |
| **held out** | EU finals | 109130915 | `qp0mpcj7qYs` | 1633 |

Frames are the ones the engine assigns to the match with a trusted clock
(`tools.labels.match_frames`); HUD slots are mapped to API players by `slot_map`. Crops are
cut from the cached top-bar strips (JPEG q92). Dev validation is **by match**: fit on
112691800 and score 112714806, and the reverse. The shipped model is fitted on all three
dev scans. The EU recording was used only for scoring (see "Held-out runs" below).

## 1. Hero identity

**Method.** Each 80x86 portrait is masked to the disc plus the area above it (heads and hats
rise above the disc); the fill bar beside the disc and the game world outside it are masked
out. Features (552): gradient-orientation histograms of the contrast-normalised grey portrait
at 48x48 (8 px cells, 9 bins), the a/b colour channels at 8x8, a 10x10 grey thumbnail. A
multinomial logistic regression (scikit-learn, `alpha` = 20) gives P(hero). Dead portraits are
greyed and darkened with the countdown on top: they are in the training data, and 30% of the
live training portraits are also added as a grey, darkened copy; every training portrait is
also added shifted by up to 2 px.

A hero is reported (`hero_id` not None) only if its probability is >= 0.7 **and** the
portrait lies within 1.2 (RMS over the standardised features) of that hero's training
centroid. The distance gate exists because a hero absent from training is otherwise taken,
confidently, for the known hero it resembles: in the dev split 112691800 -> 112714806, hero
81 (unknown there) was reported as hero 27 on 78% of its frames with the probability gate
alone. The gate was chosen on the two dev splits (unknown heroes reported on 1.2% / 0.1% of
their frames, known heroes reported on 63% / 86%).

**Labels.** API `hero_id` of the player in each HUD slot, every frame, alive or dead
(`label_source = api`).

**Coverage.** 18 heroes are learnable from the development games:
1, 10, 13, 14, 15, 17, 18, 19, 27, 50, 52, 65, 67, 77, 79, 80, 81, 84. The league (dashboard
database, 548 matches) has used 44 heroes; these 18 account for 3370 of 6576 picks (51%).
Every other hero can only be reported as None. Of the 24 held-out player-games, 19 are
heroes known to the model; 5 are not (35, 63, 64 in 109111762; 8, 63 in 109130915).

**Results** (per portrait per frame; "argmax" counts the best known hero whether reported or
not; "reported" uses both gates).

| Split | Known-hero crops | Argmax acc. (alive / dead) | Reported | Precision when reported | Reported on dead | Unknown-hero crops reported as a hero |
|---|---|---|---|---|---|---|
| dev 112691800 -> 112714806 (6 of 12 heroes known) | 9882 | 0.951 (0.955 / 0.893) | 0.630 | 1.000 | 0.605 | 0.012 of 9882 |
| dev 112714806 -> 112691800 (6 of 12 known) | 10770 | 0.982 (0.986 / 0.893) | 0.854 | 0.9998 | 0.518 | 0.002 of 10770 |
| **held out 109111762** (9 of 12 known) | 15606 | 0.902 (0.910 / 0.820) | 0.797 | **1.000** | 0.597 | 0.0008 of 5202 |
| **held out 109130915** (10 of 12 known) | 16330 | 0.866 (0.868 / 0.849) | 0.751 | **0.9999** | 0.600 | 0.054 of 3266 |

Per HUD slot over a game (the hero reported most often, kept if it was reported on at least
half of the slot's frames; an engine-side rule, computed here only to show what the frames
support):

| Split | Known slots right | Known slots wrong | Known slots left unknown | Unknown slots given a hero |
|---|---|---|---|---|
| dev 112691800 -> 112714806 | 4 / 6 | 0 | 2 (67 at 13%, 84 at 0%) | 0 / 6 |
| dev 112714806 -> 112691800 | 6 / 6 | 0 | 0 | 0 / 6 |
| **held out 109111762** | 8 / 9 | 0 | 1 (65 at 39%) | 0 / 3 |
| **held out 109130915** | 9 / 10 | 0 | 1 (14 at 39%) | 0 / 2 |

**Failure modes.** Unknown heroes: hero 63 in 109130915 was reported as hero 50 on 10% of
its frames (the source of the 5.4%); the per-slot vote rejects it. Dead portraits are
reported only ~60% of the time. Strong overlays (the cyan glow described below, the red
CRITICAL tint, camera flashes) lower confidence and give None. A cosmetic skin that changes
the portrait would look like an unknown hero. The asset portraits in `data/assets/heroes`
are framed and drawn differently from the HUD portraits (checked by eye on 12 heroes), so
they were not used to add heroes.

## 2. Respawn countdown

**Method.** The countdown is red (HSV hue <= 10 or >= 170, S >= 110, V >= 120) with a dark
outline, 20-23 px tall, tops at rows 44-47 of the crop, centred on the disc. Red connected
components with that size and place are kept (1-3, centred); a component 23-44 px wide is
cut at its thinnest middle column (two digits blurred together). Each component is scaled
to 22 px high on a 20x24 canvas, reduced to 10x12, and classified by a logistic regression
into 10 digits or "not a digit". A number is returned only if every component is a digit
with probability >= 0.8. The project's glyph reader (`vision/glyph.py`) was not reused: it
finds flat plates behind HUD text, and the countdown sits on the portrait art.

**Labels.** Seconds left at the frame's game clock from `death_details`:
`game_time_s + death_duration_s - t` (`api`). HUD and API disagree by about a second, so for
training each dead portrait carries the candidates {r-1, r, r+1} with the right digit count
and four refits let the classifier pick the candidate the image shows (chosen on the final
fit: r-1 250 times, r 2958, r+1 1166). "Not a digit" examples are red shapes on portraits
the API calls alive, 3 s or more from any death. Scoring is against the API value directly.

**Results** (dead portraits with >= 2 s left per the API; error = read - API).

| Split | Dead portraits | Read (coverage) | Exact | Within 1 s | Live portraits with a number |
|---|---|---|---|---|---|
| dev 112691800 -> 112714806 | 1590 | 1447 (0.910) | 0.726 | 0.998 | 7 of 17840 |
| dev 112714806 -> 112691800 | 1261 | 1237 (0.981) | 0.554 | 0.967 | 10 of 19972 |
| **held out 109111762** | 1793 | 1689 (0.942) | **0.624** | **0.966** | 19 of 18591 |
| **held out 109130915** | 1595 | 1546 (0.969) | **0.698** | **0.975** | 14 of 17637 |

What the errors are, checked by eye:

- **Off by one** is mostly timing, not reading: on dev 112691800 the reader is +1 against
  the API on 423 of 1237 reads; the HUD and API clocks are about a second apart. Exact match
  is bounded by this, so "within 1 s" is the useful number.
- **End-of-game deaths**: every error of 3 s or more on dev and held-out is a death in the
  last 35 s of a game (dev 1683-1691 s of 1704; held-out 1736-1744 s of 1758 and 1655-1671 s
  of 1686), where the HUD shows 4-20 s less than the API's `death_duration_s`. 24 tiles
  with a disagreement looked at by eye (23 of these end-of-game cases, one 2-s
  disagreement mid-game): the reader matched the number on screen in all 24.
- **Numbers on "live" portraits** (held-out, all 33 looked at by eye): 27 are real 3-2-1
  countdowns on greyed portraits that the API does not list, at the moments a side's
  Rejuvenator credits drop by one (Rejuvenator revives); 2 are a real countdown at game end
  (89, 88) missing from the API; **6 are reader errors** (a red headpiece read as 8 twice, a
  red hat band read as 4 four times).
- **Not read** (3-9%): digits behind effects, a digit that touches the outline of another
  shape, or the classifier below 0.8.

## 3. Rejuvenator

**What it looks like on these recordings.** Inspected around every API `mid_boss` entry
(4 kills in development, 4 held out). The Rejuvenator does **not** tint the portraits. The
side that claims crystals gets one yellow winged icon per credit, one to three, in a
triangle just under its team souls box (frame box left (848, 144, 934, 190), right
(986, 144, 1072, 190)). An icon disappears when its credit is spent: the spend coincides with
a 3-2-1 countdown on one of that side's portraits (a revive). In all 8 kills the icons
appeared on the side the API names in `team_claimed`.

The cyan glow seen around some portraits (and the teal souls box under them) is **not** the
Rejuvenator: in 112691800 a cyan-pixel measure around the disc finds it on right slot 2
from 584 s and right slot 0 from 607 s, before the first Mid Boss kill (974 s); by eye it is
on right slot 0 at 960 s, and around the kill it is on the side that did not claim. What
it means was not established.

**Duration, measured on footage** (first and last frame with icons, 1 fps; no primary source
was available, and the 3-minute figure in `docs/research/recommendations.md` is from a wiki):

| Match | Kill (API) | Icons from | Icons until | Span | Ended by |
|---|---|---|---|---|---|
| 112691800 | 1454 | 1461 | 1639 | 178 s | expiry (3 credits shown to the end) |
| 112714806 | 1072 | 1078 | 1257 | 179 s | expiry (1 credit spent at ~1182) |
| 109111762 | 1334 | 1341 | 1519 | 178 s | expiry |
| 109130915 | 1099 | 1106 | 1285 | 179 s | expiry |
| 112691800 | 974 | 984 | 1012 | 28 s | all credits spent |
| 109111762 | 871 | 880 | 1014 | 134 s | all credits spent (2 claimed) |
| 112714806 / 109130915 | 1559 / 1560 | 1566 / 1567 | game end | - | game end |

Credits last about 180 s from the claim (4 kills where at least one credit expired) and
appear 6-10 s after the API kill time.

**Method.** In each icon box: yellow pixels (H 18-38, S >= 110, V >= 140), connected
components with icon size (10-28 x 10-23 px, 60-240 px area, fill 0.22-0.75) centred within
6 px of a known icon position are counted (max 3). With no icon and more than 250 stray
yellow pixels the box is unreadable (None). `rejuv` is True on the six portraits of a side
with at least one credit; `rejuv_conf` is the icons' share of the box's yellow pixels (or
`1 - stray/500` when no icon). No fitted weights.

**Labels and results.** Two references, scored separately (review extras-r2 #15):
`manual` = icon presence read by eye on montages of the icon box every 3 s around each kill
(the 8 windows are in `MANUAL_REJUV`; only the claimant's box was looked at, so only it is
scored; frames between the last tile with icons and the first without are not scored). This
is the only measurement of the icons. `proxy` (`label_source = weak`) = claimant side
positive from kill + 10 s to kill + 175 s, a side with no claim in the last 200 s negative.
It is inferred from the API's claim times and is **not** credit state: the API does not say
whether credits remain, and spent credits end the icons early. An unreadable box (None) is an
abstention: left out of precision and recall, reported as coverage (scored / labelled);
(pos, neg) below count scored frames.

| Split | Manual P / R (pos, neg) | Manual coverage | Proxy (`weak`) P / R (pos, neg) | Proxy coverage | Unreadable box-frames |
|---|---|---|---|---|---|
| dev 112714806 | 1.000 / 0.993 (285, 32) | 0.964 | 0.993 / 0.993 (272, 2755) | 0.985 | 47 |
| dev 112691800 | 1.000 / 0.975 (197, 195) | 0.985 | 0.979 / 0.576 (323, 3158) | 0.989 | 38 |
| **held out 109111762** | **1.000 / 0.976** (297, 90) | 0.970 | 0.972 / 0.879 (321, 3030) | 0.986 | 49 |
| **held out 109130915** | **1.000 / 0.986** (286, 32) | 0.967 | 0.996 / 0.996 (274, 2910) | 0.988 | 38 |

Re-run 2026-12-19 (scans `kSoLtekXbKk`, `kSoLtekXbKk_g2`, `qp0mpcj7qYs`). The earlier table
counted an unreadable box as "no icons", so unreadable frames were misses; with abstention
the manual recalls rose from 0.965 / 0.953 / 0.945 / 0.950 (dev 112691800, dev 112714806,
held out 109111762, 109130915; the old 112714806 row on this page, 288 / 30 positives and
negatives, came from a scan that was not identified and did not reproduce) to the values
above, at the coverage shown. Dev 112691800 proxy recall is 0.576 because amber spent both
credits of the first claim within 30 s; that is the proxy being wrong, which the manual
labels show. Misses: frames where a flash or a white scene washes out the icons, and the
first frame of a claim. False positives: a yellow scene behind the box producing one
icon-shaped blob, with low confidence (fixture `rejuv_left_yellow_*`).

## Latency

`read_portrait_state` on full 1920x1080 frames (12 portraits + 2 icon boxes), M1 Pro,
300 frames per game, measured while other jobs loaded the machine (1-minute load average
90 on 10 cores):

| Frames | Wall median | Wall p95 | CPU median | CPU p95 |
|---|---|---|---|---|
| dev 112691800, OpenCV default threads | 6.7 ms | 93 ms | 4.1 ms | 6.1 ms |
| dev 112691800, `cv2.setNumThreads(1)` | 3.0 ms | 35 ms | 3.0 ms | 3.9 ms |
| held out 109111762 (default threads) | 5.1 ms | 85 ms | - | - |
| held out 109130915 (default threads) | 5.7 ms | 81 ms | - | - |

The work is under the 10 ms target (CPU median 3-4 ms); the wall-time tail here is the
machine's load, not the reader. Hero features for the 12 crops are computed in one batch
(area resizes as matrix products; the values equal `cv2.resize(INTER_AREA)`, tested).

## Held-out runs

The EU recording was scored three times with three successive models, all fitted on
development data only; no threshold or feature was changed because of a held-out number:

1. first model;
2. after replacing per-crop resizes by batched matrix products for speed (features equal up
   to rounding, model refitted; held-out hero numbers moved by at most 0.0002);
3. after splitting touching digits, a miss found on the dev fixture `top_g2_5327.jpg`
   ("23" was one component). Respawn coverage rose (0.914 -> 0.942, 0.927 -> 0.969); exact and
   within-1 s stayed within 0.003. The tables above are run 3.

## Reproduce

```sh
export DLNS_LIVE_DATA=<lead worktree>/live-intelligence/data
S=$DLNS_LIVE_DATA/scans
uv run python -m dlns_live.tools.train_portraits --game $S/kSoLtekXbKk:112691800 \
    --game $S/kSoLtekXbKk_g2:112714806 --game $S/kSoLtekXbKk_g3:112714806 --report data/portraits/train.json
uv run python -m dlns_live.tools.train_portraits --game $S/kSoLtekXbKk:112691800 \
    --validate $S/kSoLtekXbKk_g3:112714806 --out data/portraits/m_g1.npz      # dev split
uv run python -m dlns_live.tools.eval_portraits --game $S/qp0mpcj7qYs:109111762 \
    --game $S/qp0mpcj7qYs:109130915 --latency 300 --json data/portraits/heldout.json
```

Training takes about 30 s per scan. Tests: `tests/portraits/` (hero crops from match
112714806, which is in the training data, so they are regression tests, not accuracy
evidence; icon boxes and the project's three top-bar strips with values read by eye).

## Limits

- One broadcast layout (DLNS 2026, 1080p); positions are constants for it. Another layout
  needs `extra["rejuv_left"/"rejuv_right"]` boxes and re-measured digit geometry.
- 18 of the league's 44 heroes; each learned from one or two games (one match per hero for
  most), so a skin or patch change to a portrait is not covered.
- The respawn truth itself is off by a second and wrong at game end; exact-match numbers are
  bounded by the labels.
- Rejuvenator manual labels are one reader's judgement from 3-s tiles (8 windows, 2 sides
  only where a claim happened; the other side's box was checked only through the detector).
- Per-frame only: the engine should vote heroes over a game, smooth countdowns (they fall by
  one per second) and treat a 3-s countdown together with a credit drop as a revive.
