# The win model on values read from video

Every model metric in `model-eval.md` feeds the model exact API values. This report feeds it
what the engine read off the broadcast instead, at the same moments, and compares the two
outputs (`label_source = api` for both the comparison values and the outcomes).

Reproduce: `uv run python -m dlns_live.eval.model_on_video data/scans/<scan> --match <id>`.
Model v2 (`v2+12c9a09e-3e89792b`), Apple Vision scans at 1 frame per second, engine as of
2026-12-19 with the soul offset (D25). Games 112691800 and 112714806 are the development
recording; 109111762 and 109130915 the held-out one.

| Match | Snapshots with a video prediction | Tier used on video | Median abs. difference in p | Largest | Log loss, API inputs | Log loss, video inputs |
|---|---|---|---|---|---|---|
| 112691800 | 7 of 7 | tier 2: 7 | 0.014 | 0.057 | 0.248 | 0.257 |
| 112714806 | 7 of 7 | tier 1: 7 | 0.023 | 0.035 | 0.478 | 0.497 |
| 109111762 | 7 of 7 | tier 2: 7 | 0.005 | 0.055 | 0.300 | 0.295 |
| 109130915 | 7 of 7 | tier 1: 7 | 0.020 | 0.073 | 0.233 | 0.255 |

- Across 28 snapshots (3 to 25 minutes) the probability from video differs from the one from
  API values by a median of 0.5 to 2.3 percentage points per match, never more than 7.3.
- Two matches ran at tier 1 only (souls and clock) because their kill counts were not
  complete: game 112714806 was scanned from clock 1:31, and in 109130915 a side flip early on
  reset the count. The API side used tier 3 throughout.
- Log loss on 7 snapshots per match is shown for completeness; four matches cannot measure
  accuracy. Video inputs were slightly worse on three matches and slightly better on one.
- Soul offset (D25): the shown team total is rounded down to whole thousands, so the engine
  gives the model the shown value plus 500. Against the API at the snapshots (49 team
  readings with all six player boxes read), median absolute error 602 for the shown value,
  227 with the offset; the sum of player boxes did worse (418, and above the API on average).
  It changed the probabilities by well under a point, because the model is driven mostly by
  the difference between the teams.

Not covered: snapshots after 25 minutes (none in these games had video at those times
inside the scans), tier 3 on video (no Mid Boss reading), live capture.
