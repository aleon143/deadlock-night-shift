# The win model on values read from video

Every model metric in `model-eval.md` feeds the model exact API values. This report feeds it
what the engine read off the broadcast instead, at the same moments, and compares the
outputs (`label_source = api` for the comparison values and the outcomes).

Reproduce: `uv run python -m dlns_live.eval.model_on_video data/scans/<scan> --match <id>
--model models/v2`. Model v2 (`v2+12c9a09e-3e89792b`; v3 gives identical probabilities without
team context), Apple Vision scans at 1 frame per second. Games 112691800 and 112714806 are
the development recording; 109111762 and 109130915 the held-out one. The video frame used for
a snapshot is the last usable one at or up to 2 s before it; in all 28 cases it was the frame
at the snapshot time itself (offset 0).

Two differences are given per match, median / largest absolute difference in p(amber):

- **end to end**: video features through the tier they allow, against API values through
  tier 3. This is what a viewer would see change.
- **same tier**: the same API values through the tier the video side used. This isolates the
  reading error from the fallback to a lower tier (Codex extras r1 #13).

| Match | Snapshots with a video prediction | Tier used on video | End to end | Same tier | Log loss, API inputs | Log loss, video inputs |
|---|---|---|---|---|---|---|
| 112691800 | 7 of 7 | tier 2: 7 | 0.014 / 0.057 | 0.009 / 0.056 | 0.248 | 0.257 |
| 112714806 | 7 of 7 | tier 1: 7 | 0.023 / 0.035 | 0.017 / 0.039 | 0.478 | 0.497 |
| 109111762 | 7 of 7 | tier 2: 7 | 0.005 / 0.055 | 0.003 / 0.053 | 0.300 | 0.295 |
| 109130915 | 7 of 7 | tier 1: 7 | 0.020 / 0.073 | 0.015 / 0.059 | 0.233 | 0.255 |

- Reading error alone moves the probability by a median of 0.3 to 1.7 points per match, at
  most 5.9; including the tier fallback, 0.5 to 2.3 points, at most 7.3.
- Two matches ran at tier 1 only (souls and clock) because their kill counts were not
  complete from the start: game 112714806 was scanned from clock 1:31, and in 109130915 the
  first trusted clock reading came at 24 s, so deaths before it could have been missed.
- Log loss on 7 snapshots per match is shown for completeness; four matches cannot measure
  accuracy.

## Soul offset (D25)

The team total is drawn in whole thousands, rounded down, at every value seen (also below
10k). The engine gives the model the shown value plus 500. At the API snapshots, over 49 team
readings that had all six player boxes read, median absolute error: shown value 602, with
the offset 227, sum of player boxes 418. Limits of that evidence:

- all 49 readings were at least 10k (seven were exactly 10,000);
- 5 of the 49 API totals lay outside [shown, shown + 1000). The largest difference from the
  shown value was 2,183, which is 1,183 beyond the top of that range; the cause is not known
  (a timing gap between broadcast and API is one candidate, seen once by eye in
  docs/readers/layouts.md);
- so the +500 is an empirical estimate of where the total lies, not a certain midpoint;
- the held-out recording was part of the sample, so the offset is not held out.

It changed the probabilities by well under a point, because the model is driven mostly by
the difference between the teams. Player boxes have their own precision: exact under 1000,
"4.8k" up to 10k, "12k" above; the soul-distribution features use each box's middle.

Not covered: snapshots after 25 minutes, tier 3 on video, live capture.

## Re-run with v4 (2026-12-19, after Codex extras r2)

Same 28 snapshots, engine with the round-2 fixes, `v4+14d4c965-d0ed14f3-bfcb9e40`, features
only (no context, as above). Median |Δp| per match 0.014 / 0.023 / 0.005 / 0.020, largest
0.073; same tier median 0.003 to 0.017, largest 0.059; every frame at offset 0. Results in
`data/eval/mov_v4_<match>.json` (not in Git).

v5 (no context, D32) has the same tier models as v4: re-run on 109130915, every video probability equal to v4's.

## Tier 3 with the minimap (2026-12-20)

The replay above has no minimap, so it can never reach tier 3. `--minimap` reads the saved
minimap crop of each frame (`map/<video time>.jpg`, the crop the live pipeline reads) through
the same `StructureFeed` and guards (D37) the live pipeline uses. Model v5, all seven scanned
games, `uv run python scripts/tier3_on_video.py --out data/eval/tier3_on_video.json`.

| Match | Tier on video, without / with minimap | Median / largest distance to API p, without | with | Log loss API / video without / with |
|---|---|---|---|---|
| 112691800 | 2 / **3** on 7 of 7 | 0.014 / 0.057 | 0.011 / 0.057 | 0.248 / 0.257 / 0.268 |
| 109111762 | 2 / **3** on 7 of 7 | 0.005 / 0.055 | 0.002 / 0.056 | 0.300 / 0.295 / 0.288 |
| 112714806 | 1 / 1 | 0.023 / 0.035 | same | 0.478 / 0.497 / same |
| 109130915 | 1 / 1 | 0.020 / 0.073 | same | 0.233 / 0.255 / same |
| 85214988 | 2 / 2 (guard: map mismatch) | 0.020 / 0.083 | same | 0.474 / 0.463 / same |
| 85225088 | 1 / 1 (guard) | 0.009 / 0.056 | same | 0.431 / 0.418 / same |
| 85234319 | 1 / 1 (guard) | 0.024 / 0.125 | same | 0.354 / 0.403 / same |

Objective counts read off the minimap against the API at the same snapshots (finals games;
one value per side per snapshot, 14 per match):

| Match | Guardians lost | Walkers lost | Base lost | Mid Boss |
|---|---|---|---|---|
| 112691800 | 12 / 14 | 12 / 14 | 14 / 14 | 14 / 14 |
| 112714806 | 13 / 14 | 14 / 14 | 14 / 14 | 14 / 14 |
| 109111762 | 13 / 14 | 14 / 14 | 14 / 14 | 14 / 14 |
| 109130915 | 13 / 14 | 13 / 14 | 14 / 14 | 14 / 14 |

- **Every miss is one structure short, never one too many:** the tracker declares a
  destruction after a sustained absence, so a structure that fell just before a snapshot is
  not counted yet.
- **Tier 3 is reached only where tier 2 is.** Tier 3 needs every lower input, and two finals
  games run at tier 1 because the broadcast joined late, so their kill counts are marked
  incomplete.
- **On the two tier-3 games the probability moves closer to the API's** (median 0.014 ->
  0.011 and 0.005 -> 0.002). Log loss moves one way on each, on 7 snapshots apiece: too few to
  call.
- **Week 40 (before the guard):** the older map put the base icons off their expected spots,
  so `base_lost` read 5 against an API 0. That fed tier 3 on 4 of 8 snapshots of 85214988 and
  moved it further from the API (median 0.020 -> 0.028). With the guard (D37), structure
  state switches off as soon as the impossible early loss shows, and week 40 is unchanged by
  the minimap.
