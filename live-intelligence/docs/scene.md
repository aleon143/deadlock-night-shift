# Scene classifier

`dlns_live.vision.scene.classify_scene(image) -> (label, confidence)`. The labels are
in_game, replay, desk, draft, post_game and other.

## Method

**Features.** The feature vector has 297 values and takes about 4 ms per frame:

- an 8×6 grid of cells, each with mean B, G, R, saturation, grey std and edge mean;
- for each soul bar: HSV and the amber/sapphire flags;
- draft panel presence;
- the banner's dark and white fractions;
- the gold of the crescent moon and of the desk logo;
- global grey mean and std;
- a **banner score** (always the last feature): a template match of the replay banner's
  crescent and text (`scene_banner.npy`, cut from dev frame 2850 s).

**Model.** A standardised multinomial logistic regression with C = 0.1 and balanced class
weights. It is stored as JSON (`scene_model.json`) and run in numpy.

**Decision rule.** When the argmax is in_game or replay, the label is replay iff the banner
score is ≥ 0.6. The confidence is then p_in_game + p_replay. On dev, replay frames scored a
median of 0.998 and live play at most 0.27.

**Training data.** Dev recording kSoLtekXbKk only. Labels are `manual` spans read off
6 contact sheets (about 323 tiles viewed). The rerun of game 2 is marked `skip`.

- Inside in_game spans, the engine's replay seconds become replay. That is the only use of
  `weak` labels in training; each training row keeps its provenance and the fit is reported
  per source, never as one number (review extras-r2 #16).
- Training frames, `manual`: in_game 1754, replay 140, desk 260, draft 858, post_game 138,
  other 371 (3,521); `weak`: replay 33.
- Training accuracy (in-sample, says little about generalisation): `manual` 0.9977, `weak`
  1.0 (33 of 33). The tool used to print one figure over both, 0.9977. Retraining with
  `--scan kSoLtekXbKk --scan kSoLtekXbKk_g2` reproduces the shipped `scene_model.json`
  exactly.

## Held-out results (qp0mpcj7qYs, never fitted on)

The manual labels are 287 point labels, one every 30 s, each checked by eye
(`tests/scene/labels/qp0mpcj7qYs.csv`). The rerun span 8010–9660 is not labelled.

| | v1 (no banner rule, **clean**) | v2 (banner rule, after-the-fact) |
|---|---|---|
| Accuracy | 0.9477 | 0.9477 |
| in_game → replay | 6 | 0 |
| replay → in_game | 0 | 6 |
| other → desk / post_game / in_game | 5 / 3 / 1 | 5 / 3 / 1 |

The banner feature and threshold were chosen on dev only. The v2 eval was run after v1's
held-out errors were known, so it is labelled after-the-fact.

- v2's 6 missed replays (6360–6420 s and 10050–10110 s) have a banner score of about 0.41.
  This is a second banner variant that the dev template does not cover. A second template,
  or a threshold near 0.35 (dev live play max 0.27), would likely catch it. I did not
  change either, because doing so would be tuning on the held-out recording.
- "other" (sponsor and transition cards) is the weakest class.

**Weak check: does the classifier catch replays the clock rules miss?** The engine phase
over the cached scan (`weak`) was compared with the classifier.

- Engine in_game frames that the classifier called replay:
  - v1: 114. Of the 12 I checked by eye, 4 were true highlights with a visible banner
    (2808, 6040, 6352, 6358 s) and 8 were false positives.
  - v2: 13 (2808–2810 and 6030–6050 s). Both runs are highlights with a banner, which the
    engine's clock rules missed.
- Engine replay frames that the classifier called in_game: 931 in v2. These are mostly the
  rerun of game 2, which has a live-looking HUD and no banner. The engine's rerun detection
  must stay.

## Files

- `$DLNS_LIVE_DATA/scene/eval_heldout_v1.json` and `$DLNS_LIVE_DATA/scene/eval_heldout_v2.json`
  hold the held-out results.
- `$DLNS_LIVE_DATA/scene/scene_model_v1.json` is the v1 model.
- To reproduce:
  - `python -m dlns_live.tools.eval_scene extract|train|eval`
