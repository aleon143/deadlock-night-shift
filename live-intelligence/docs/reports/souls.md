# Souls reading: accuracy against the API, and two fixes (2026-12-20)

Question: how accurately does the engine read team souls, and can it read them more accurately?
The model takes most of its signal from souls (`docs/reports/kill-sensitivity.md`: a 1,000-soul
error moves tier 3 by 9.4 points at the 90th percentile, more than eight wrong kills).

Truth is `label_source = api`: each player's `net_worth` in the payload's stats snapshots,
summed per team. Snapshots come every 180 s up to 15 min, then every 300 s. The end-of-game
snapshot is left out, because the HUD is gone or frozen there. That leaves 78 snapshots of
the ten scanned games, 156 team readings. Engine values come from replaying the saved scans.
DLNS match data originates from the dlns-stats community project.

Reproduce: `uv run python scripts/souls_accuracy.py` (deterministic; writes
`data/eval/souls_accuracy.json`, not in Git). End to end:
`uv run python scripts/tier3_on_video.py`.

## How souls are read

- **Team total.** The top bar shows each team's total in whole thousands at every size ("5k",
  "41k"), rounded down. The engine adds 500 to the shown value (D25).
- **Player boxes.** Each box is exact under 1,000, rounded down to 100 up to 10k ("4.8k"),
  and to 1,000 above that ("12k").
- **`*_souls_180s`.** The engine's souls gain, read from its own history of totals.

## Findings

**1. The reading itself is at the limit the rounding allows.** Compared at the snapshot second,
the error has a long tail: up to 4,021 for one team and 4,382 for the difference between
teams. Compared 3 s later, the largest error is 1,026 and the medians do not change:

| Engine before the fixes, 78 snapshots | Team: median / p90 / max | Difference: median / p90 / max |
|---|---|---|
| At the snapshot second (what the model gets live) | 318 / 678 / 4,021 | 351 / 1,036 / 4,382 |
| 3 s later | 280 / 476 / 1,026 | 340 / 754 / 1,177 |

Rounding to whole thousands alone gives a median of about 250 for a team and 290 for the
difference. So the reader is right, and the HUD total runs about 3 s behind the game clock. A
lump of souls from a kill or an objective (+2k to +4k) is in the API at the snapshot second
and on screen 1 to 3 s later. This delay is a property of the broadcast. Reading faster cannot
remove it, and pushing the estimate forward by the recent rate did not help the difference
(tested; not kept).

**2. The player boxes are finer than the total early in the game.** While every player is under
10k (about the first 9 minutes), six boxes in hundreds pin the team's souls to a range of at
most 600, inside the total's 1,000. A "tick-crossing" estimate, which dates each change of the
total and extrapolates at the recent rate, was also tried. It did not help the difference
between teams (median 479 against 351) and was dropped.

**3. The engine's 180 s souls gain was not the quantity the model was trained on.** In training,
`*_souls_180s` is the gain since the previous snapshot, scaled to 180 s (contract section 2).
After 15 min the snapshots are 300 s apart, in every dataset (DLNS and the 20,003 high-rank
matches alike). The engine measured exactly the last 180 s. After 20 min the difference error
had a median of 3,296 and reached 15,111. This was a mismatch between training and live use,
not a reading error.

## Fixes (D44)

- **Souls from the total and the boxes.** The engine takes the middle of the overlap between
  the total's range [shown, shown + 1000) and the six boxes' range [sum, sum of shown +
  step], when the boxes are the finer of the two and both ranges hold
  (`Engine._souls_estimate`). Otherwise it uses shown + 500, as before.
- **Souls gain over the training span.** 180 s up to 15 min, 300 s after, scaled to 180 s
  (`SOULS_RATE_SPANS`).

| Engine at the snapshot second, 78 snapshots | Before | After |
|---|---|---|
| Souls, team: median / p90 / max | 318 / 678 / 4,021 | 250 / 678 / 4,021 |
| Souls, difference, 0-10 min: median / p90 / max | 319 / 879 / 1,151 | 148 / 552 / 1,409 |
| Souls, difference, 10 min on | unchanged | unchanged |
| Souls gain (180 s), difference: median / p90 / max | 748 / 5,084 / 15,111 | 259 / 1,199 / 3,256 |
| Souls gain, difference, 20 min on: median / p90 | 3,296 / 7,073 | 320 / 1,043 |

The early maximum rose from 1,151 to 1,409. That snapshot (100521177 at 9:00) is a lump of
souls not yet on screen: the boxes pin the old value more tightly. It is the 3 s delay, not a
misread.

**What it changes in the win probability.** Model v5 gives the souls gain no weight: its
coefficients are 0 in every time weight of tiers 2 and 3. So the second fix does not move v5.
It does remove a training/live mismatch that any refitted model would inherit. The souls
estimate does move v5, early in the game. Each snapshot was scored twice through one model,
once on everything the engine read and once on the API's values (`model_on_video`, no
minimap, same tier in all 78):

| Absolute gap, video vs API | Before | After |
|---|---|---|
| All snapshots: median / p90 / max | 0.0189 / 0.0654 / 0.2437 | 0.0156 / 0.0619 / 0.2437 |
| 0-10 min: median / p90 / max | 0.0207 / 0.0589 / 0.1129 | 0.0137 / 0.0529 / 0.0819 |
| 10 min on | unchanged | unchanged |
| Snapshots over 5 points | 16 | 15 |

16 snapshots moved closer to the API probability and 14 further. Kill matching on the ten
games is unchanged (218/219, 169/172, 175/178).

## Codex late r1 corrections

Three faults found in review (`docs/reviews/live-intelligence-late-r1.md` #4-#6), fixed with
regression tests in `tests/test_souls_estimate.py`:

- **Boxes from an earlier frame.** The estimate took the boxes accepted at the same game
  second, which can be an earlier frame (12 such refinements in the ten scans). It now uses
  only the boxes accepted on the frame itself.
- **The first span.** The first training snapshot (180 s) measures the gain from 0 souls at
  0:00, so its gain equals its souls; the engine subtracted the earliest value it read, or
  gave nothing. Within the first span the engine now uses the same zero baseline.
- **Clock steps back.** The gain took the latest value read even when it was dated after the
  current clock. It now uses only values at or before it.

Effect (`scripts/souls_accuracy.py`, `data/eval/souls_accuracy_late.json`, label_source api):
the souls gain is now stated at all 156 team-snapshots (143 before), with team error median
266 -> 222. The souls total and difference are unchanged at the reported precision. The
probability gap now covers 78 snapshots instead of 71 (the 180 s ones are no longer short of
a gain); tier 3 median 0.64 -> 0.71 points, 0-10 min 0.85 -> 1.03, maximum unchanged at 8.0,
because the added 180 s snapshots carry the early-game gap. Kills one-to-one are unchanged in
all ten games.

## Limits

- **78 snapshots.** The early-game comparison rests on 30 of them, all 30 with both values
  for the souls gain since the first-span fix (23 before it).
- **Not held out.** The box estimate has no fitted constant: it uses the display's rounding
  rules only. It was still chosen on these ten games.
- **The remaining gap is elsewhere.** Late in the game the souls gap is the rounding limit
  plus the 3 s delay. The largest gaps in probability (100521177, 24 points) come from other
  inputs and from the API's late alive-count fault (`docs/reports/alive-accuracy.md`).
- **The 3 s delay applies to every HUD reading.** Kills and deaths are confirmed a few seconds
  late as well, so the live probability describes the game about 3 s ago. For an overlay this
  is harmless.
