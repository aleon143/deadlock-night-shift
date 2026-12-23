# Extras review — round 3

Reviewed `381de54..254445a` under `live-intelligence/`. No files were modified.

## Round-2 verdicts

Source paths are relative to `src/dlns_live/` unless otherwise indicated.

| # | Verdict | Evidence |
|---|---|---|
| 1 | **Not fixed** | `pipeline.py:282–303`. The persisted cutoff still admits delayed results. Using v4, match 112691800, equal 3,500 souls and a capture delayed by 1,800 seconds, I reproduced P(Amber) **0.4616** before identification and **0.5462** with the archived kickoff. Persisting the estimated cutoff preserves the leak. |
| 2 | **Verified** | `ml/context.py:53–59,86–94,407–444`, `ml/train.py:98–103`. Results enter history strictly after their end. The actual 85617626 draft score reproduced at **0.014750**, excluding unfinished 85617616. |
| 3 | **Not fixed** | `ml/context_fit.py:40–55,73–85,126–129`, `ml/context.py:362–373`. Forward chaining removes direct history contamination, but parameters are tuned on every fold. Flipping only match **85256685** in fold 4 changed the selected half-life from 90 to 180 days and fitting match 66383499's Elo feature from **−0.498849 to −0.613563**. `tests/ml/test_context_leakage.py:172–194` fixes the parameters during its test. |
| 4 | **Verified** | `engine/engine.py:728–744`. The replay guard precedes draft acceptance, postgame processing, identity voting and clock updates. Both the different-ID highlight and replay-draft regressions passed. |
| 5 | **Verified** | `engine/extras.py:200–203,287–302`. Replaying 112691800 recognized all three revives, including the final-credit countdown, and produced **15 / 32** kills. The new lookback has a separate regression below. |
| 6 | **Verified** | `engine/engine.py:1058–1073`, `overlay/overlay.js:69–73,319–325`. Recognized revives serialize as `revive` on the revived side, and uncertain events receive the uncertainty styling. The snapshot regression passed. |
| 7 | **Not fixed** | `engine/extras.py:208–214,264–285`. Both original regressions pass in isolation. Repeating the credit-gap case with continuously observed empty feed frames produced `amber_rejuv_active=1.0` and `amber_mid_boss=0.0` at 619. The feed coverage override defeats the invalidated credit evidence. |
| 8 | **Verified** | `engine/extras.py:189–199`, `engine/filters.py:74–88`. Pending glow runs break across the original `600,601,600` and `600,601,630` sequences. Both regressions passed. |
| 9 | **Verified** | `tools/eval_killfeed.py:311–337,477–501`. Pairing excludes hero identity. Replaying both held-out crop sets reproduced unambiguous known-victim accuracy **17/28 and 23/25**. |
| 10 | **Not fixed** | `engine/extras.py:125–131,151–166`. Simultaneous confirmed transitions are rejected, but staggered confirmation still commits the first side. On real footage of 109111762 at the default 2 fps, both boxes showed credits at video 1893.5. The engine confirmed Sapphire at game time 879, subsequently set `unresolved=True`, and retained that confirmed event. The API names Amber. |
| 11 | **Verified** | `engine/extras.py:135–149,283–285`, `eval/mid_boss_eval.py:28–43,59–65`. The stray-vote regression timestamps Amber at 609. Feed-only replay of 109130915 reproduced **7 seconds** to evidence and **22 seconds** to decision for both claims. |
| 12 | **Verified** | `engine/extras.py:318–324`. Duplicate heroes across two complete portrait lineups suppress both. The regression passed. |
| 13 | **Verified** | `tools/eval_killfeed.py:196–205,376–397,509–525`. Objective 8 maps to Walker. Held-out replay reproduced 8/8 and 8/9 compatible structures paired, with correct owners. The packaged classifier still contains the earlier labels, explicitly disclosed in `docs/killfeed.md:152–162`. |
| 14 | **Not fixed** | `docs/reports/cv-eval.md:52–59`, `docs/reports/readers-on-footage.md:45–67`. The denominator is correctly 16, but the first report still claims nine current revives and net error five. Replaying the four games gives **11 revives and net error three**, agreeing with the later update in the second report. |
| 15 | **Not fixed** | `tools/eval_portraits.py:87–120,230–261` correctly separates weak and manual measurements and preserves abstentions. However, `docs/reports/readers-on-footage.md:88–98` still calls 46 zeros certain API credit states. In 109111762, the API names only Amber for the first claim, while video 1892–1893 visibly shows a Sapphire credit and video 1900 shows a Sapphire revive. The API claimant field cannot establish absence on the other side. |
| 16 | **Verified** | `tools/eval_scene.py:153–189,202–220`. Retraining in memory reproduced separate results of **0.9977 on 3,521 manual frames** and **1.0 on 33 weak frames**. |
| 17 | **Verified** | `engine/engine.py:575–593,898–911`, `engine/filters.py:78–83`. The post-gap dead/alive/dead regression passed. Reconfirmation now requires an agreeing run. |
| 18 | **Verified** | `tools/eval_killfeed.py:90–100,173–186`, `tools/enrich.py:40–68`. All four existing cache fingerprints matched their scans. Default enrichment checks recorded provenance and rejects unfingerprinted indexes. |
| 19 | **Not fixed** | `tests/test_extras.py:325–386,584–604`, `tests/test_model_on_video.py:42–61`. Archive parsing, jitter, alignment, same-tier comparison and precision now have direct coverage. The cutoff tests still use a fabricated match object and manually set `_rebuilding`. They never exercise late identification or `Pipeline.resume()` with the kickoff logic. The identity-transition regression below escapes them. |
| 20 | **Verified** | `docs/decisions.md:32`, `docs/reports/model-on-video.md:39–48`, `engine/engine.py:45–50`. Reproduced all 49 readings, seven exactly 10,000, median absolute errors **602 / 227 / 418**, five exceptions and maximum discrepancy 2,183. |

**13 verified, 7 not fixed.**

## New findings

### 1. P0 — Accepted clock jitter discards credible feed claims and publishes zero

`engine/extras.py:105–108,133–134,268–285`

A backward clock step clears the entire pending claim window. Coverage meanwhile accepts the backward step, allowing a complete count immediately afterward.

I supplied eight consecutive Amber claim observations at game times 600–607, followed by an accepted tick at 606 and empty feed observations.

| Result | `381de54` | HEAD |
|---|---:|---:|
| Eventually recorded Amber claims | 1 | 0 |
| Amber count at 635 | 1.0 | 0.0 |

With otherwise complete synthetic tier-3 features, v4 returned P(Amber) **0.2150** for zero claims and **0.2297** for one claim.

**Suggested fix:** Remove future-dated votes individually on clock regression. Preserve eligible evidence, and withhold counts when discarded evidence makes the decision uncertain. Add this eight-vote regression.

### 2. P0 — One unconfirmed credit reading can suppress a real kill

`engine/extras.py:200–203,292–302`, `engine/engine.py:603–628`

`credit_on_t` is updated before the three-frame debounce confirms that credits exist. A single false positive therefore authorizes revive classification for eight seconds.

I supplied one positive credit frame at 596, otherwise negative readings, and a death starting at 600 with countdown readings `25,3,23,22,21,20`. The isolated `3` represents a countdown misread during a continuing ordinary death.

| Result | `381de54` | HEAD |
|---|---:|---:|
| Sapphire kills | 1 | 0 |
| Published event under the current serializer | kill | revive |
| v4 tier-2 P(Amber) | 0.2224 | 0.2246 |

The engine never confirmed an active credit, and the subsequent long countdown did not correct the classification.

**Suggested fix:** Retain recent *confirmed* credit evidence or corroborated credit spending. Require consistent short-countdown evidence and reconcile a suspected revive when a continuing long countdown contradicts it.

### 3. P0 — Persisted kickoff keys change during identification and survive fresh captures

`pipeline.py:293–303`, `engine/engine.py:245–249,372–377`, `run.py:197–209`

The new persistence mechanism uses the provisional match key until an ID becomes available, then switches to that ID without migrating the original cutoff. A fresh capture under the same source ID also inherits old metadata.

I exercised the real pipeline with an in-memory store, an initially unidentified game, a 70-second interruption, and subsequent identification as an unarchived match. It stored two kickoffs for the same game.

| Metadata key | Kickoff |
|---|---:|
| `kickoff_utc:src:src#u1` | 2000000000 |
| `kickoff_utc:src:999999999` | 2000000070 |

After performing the `--fresh` cleanup and starting another capture at wall time 2000100000, its first unidentified match reused **2000000000**.

This can include later results during identification or omit legitimate earlier results from a new capture.

**Suggested fix:** Bind kickoff metadata to a stable capture-session and match identity, migrate provisional identity atomically, and remove the session's kickoff metadata during explicit fresh resets. Withhold ratings where a trustworthy cutoff cannot be established.

### 4. P1 — The manual portrait evaluator invents a negative label after the final labelled frame

`tools/eval_portraits.py:53–59,69–84`, `docs/portraits.md:191`, `docs/reports/readers-on-footage.md:109`

For match 109130915, the final positive manual tile is at game time 1692, with `after=None`. At 1693, the label function falls through to `return 0`.

I inspected `data/scans/qp0mpcj7qYs/top/005984.00.jpg`. The left credit icon is plainly visible. The reader returns `(1, 1.0)`, while the supposedly manual reference returns zero.

This is the sole false positive in the published manual result, producing precision **0.997**. Excluding the unlabelled frame gives **1.000**.

**Suggested fix:** Return `-1` after the last labelled positive when no negative endpoint exists. Add the 1693 regression and regenerate the affected precision and coverage figures.

### 5. P1 — The new independent side metric counts an unknown killer as correct

`tools/eval_killfeed.py:305–308,470–472,490–492`, `docs/killfeed.md:87–99`

The evaluator treats an absent API killer faction as agreement with any predicted killer faction. The documentation defines the metric as both victim and killer sides correct.

In 109111762, the API death at 1754 has `killer_faction=None` and `killer_hero=None`. Both pairing methods match it to the detection at 1755 predicting a Sapphire killer. `_same_sides()` returns `True`.

The reported **60/64** time-only figure therefore includes an unsupported correct killer attribution. Among pairs with both sides known, it is **59/63**.

**Suggested fix:** Exclude unknown killer labels from the both-sides denominator and report their coverage separately. Victim-only correctness can still be measured.

### 6. P1 — The new decision record cites unsupported v4 validation figures

`docs/decisions.md:35`, `PROGRESS.md:26`, `docs/reports/model-eval-ablation.md:26,31,36,51`

D28 gives an Elo interval of −0.041 to +0.012. None of the regenerated v4 validation intervals matches it.

| Tier | v4 Elo log-loss difference and 95% interval |
|---|---|
| 1 | −0.0150 [−0.0452, +0.0180] |
| 2 | −0.0153 [−0.0454, +0.0173] |
| 3 | −0.0169 [−0.0455, +0.0126] |

The accompanying claim that the remaining state experiments were within ±0.002 also misses the tier-3 combined result of **+0.0026**.

**Suggested fix:** Identify the selected tier and copy its regenerated interval. Qualify the ±0.002 statement to individual features or include the combined experiment's actual result.

### 7. P2 — A side-incompatible pair can enter the unambiguous hero metric

`tools/eval_killfeed.py:320–347,477–501`

`match_kills()` penalizes incompatible sides but still pairs them. `ambiguous_pairs()` rejects candidate degrees greater than one, leaving degree zero classified as unambiguous.

I supplied one Amber-victim detection at 102 and two Sapphire-victim API deaths at 100 and 101. The evaluator returned pair `(0,1)` and an empty ambiguity set. There were zero compatible deaths.

This contradicts the exactly-one-compatible-pair definition in `docs/killfeed.md:101–104`. The current held-out headline figures reproduced, so this is a robustness defect.

**Suggested fix:** Require the selected pair to satisfy `_same_sides()` and both candidate degrees to equal one before admitting it to headline hero accuracy.

### 8. P2 — An interrupted crop regeneration can leave mixed recordings under a valid fingerprint

`tools/eval_killfeed.py:168–186`, `tools/enrich.py:48–68`

`dump()` overwrites timestamp-named PNGs in the existing cache before replacing its index. If regeneration from recording B is interrupted, the directory retains recording A's index or verified sidecar alongside some newly overwritten B crops.

Enrichment of scan A then accepts the recorded fingerprint and attaches those B crops. A failed `cv2.imwrite()` also goes unchecked.

**Suggested fix:** Generate into a separate directory, check each image write, and publish the complete cache and provenance together. Add an interrupted-regeneration regression.

### 9. P2 — The model documentation incorrectly identifies the regenerated report as v3

`docs/model.md:89–98,244`, `docs/reports/model-eval.md:3,89–118`

The model documentation says the report still describes v3 and requires regeneration. The committed report identifies its generating command as `--name v4` and contains the v4 validation and test values. Its section heading still says v3.

A reader following the v3 comparison link therefore gets v4 results.

**Suggested fix:** Update the report heading and model documentation, and link historical v3 figures to their original revision.

## Verification performed

- **135 tests passed.** Eight setup errors required a writable temporary directory and are excluded from the findings.
- Replayed all five cached scans, including the repeated airing.
- Reproduced all 28 v4 video comparisons at zero alignment offset.
- Replayed both held-out kill-feed crop sets and checked objective matching.
- Recomputed manual and weak portrait metrics and retrained the scene classifier in memory.
- Tested the actual v4 bundle, context dataset, delayed identification and reconstruction.
- Re-decoded the conflicting Mid Boss sequence at both 1 fps and 2 fps.
- Compared the feed-jitter and false-revive reproductions against `381de54`.

**Verdict — Do not sign off.**