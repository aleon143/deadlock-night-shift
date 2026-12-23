# Extras review — round 2

Reviewed `74cc9c7~1..381de54` under `live-intelligence/`, including the round-one report and review log. No files were modified.

## Round-one verdicts

Paths below are relative to `src/dlns_live/` unless otherwise indicated.

| # | Verdict | Evidence |
|---|---|---|
| 1 | **Not fixed** | `pipeline.py:280–289` correctly withholds ratings for unidentified recordings. Live capture still substitutes first-prediction wall time, and `pipeline.py:122–148` rebuilds without preserving that cutoff. |
| 2 | **Not fixed** | `engine/extras.py:93–111,135–147` correctly separates kills from claims. The real 112691800 steal now goes to Amber. Conflicting simultaneous claimant evidence can still produce a confirmed event. |
| 3 | **Not fixed** | `engine/engine.py:215–223,722–729` consumes a draft once and enforces its age. `engine/extras.py:281–291` validates picks. An off-game replay can still supply the next game's draft. |
| 4 | **Not fixed** | `engine/extras.py:83–88` fixes banner-only coverage. Lines 155–186 and 227–245 introduce another route to unsupported zero counts through one-sided credit coverage. |
| 5 | **Verified** | `engine/engine.py:431–438`, `engine/extras.py:49–71`. Screen resets preserve match-wide claims and coverage history. |
| 6 | **Not fixed** | `engine/engine.py:1005–1017` filters future events, and `engine/extras.py:220–225` rejects negative ages. Pending glow votes can still cross a backward clock step and confirm a claim in the past. |
| 7 | **Verified** | `engine/engine.py:919–946` checks six fresh box values against a fresh team total. The repeated `009` regression is covered by `tests/test_extras.py:260–265`. |
| 8 | **Not fixed** | `engine/extras.py:167–180` resets expired confirmed state, but an unconfirmed run has no timestamp and can survive arbitrarily long gaps. |
| 9 | **Verified** | `engine/engine.py:1005–1017` counts non-voided events. The correction regression at `tests/test_extras.py:242–250` passes. |
| 10 | **Verified** | `engine/engine.py:906–917` withholds disputed and duplicate team IDs. The conflict regression passes. |
| 11 | **Not fixed** | `engine/engine.py:572–587,891–904` requires three readings, but they need not agree. The retained pre-gap state can still determine alive and dead-time features. |
| 12 | **Verified** | `eval/model_on_video.py:58–75,97–100` searches usable frames at or before the snapshot and exports alignment. All 28 cached comparisons reproduced at offset zero. |
| 13 | **Verified** | `eval/model_on_video.py:93–103,112–130` adds the same-tier baseline. All four reported median differences reproduced. |
| 14 | **Not fixed** | `engine/engine.py:78–80,938–946` fixes raw player precision. `docs/reports/model-on-video.md:43–45` and `docs/decisions.md:32` still overstate parts of the measured evidence. |
| 15 | **Not fixed** | `tests/test_extras.py:324–353` tests a fixed timestamp by replacing `_archived_start` itself. It never exercises archive parsing, late identification or reconstruction. |

**6 verified, 9 not fixed.**

## Findings

### 1. P0 — Live capture and reconstruction can leak later results into Elo

`pipeline.py:97,122–148,280–289` · `run.py:230` · `ml/context.py:67–83`

The fallback cutoff is the wall time of the first prediction, keyed by Python object identity. A delayed broadcast, a capture device playing a recording, or reconstruction with a newer result history can therefore use results unavailable at kickoff.

I tested the actual v3 bundle with match 112691800, equal 3,500-soul totals and game clock 6 seconds.

| Rating cutoff | P(Amber) |
|---|---:|
| Archived start, 1791422303 | 0.5421 |
| Start plus six seconds | 0.4650 |
| Later wall clock, 1797702208 | 0.3451 |

The six-second difference alone admits the match's own result. Object IDs can also be recycled across matches.

**Smallest fix:** Withhold ratings until a trustworthy kickoff cutoff exists. Persist that cutoff under stable match/source identity and reuse it during reconstruction. Add a delayed-capture and rebuild regression.

### 2. P0 — Concurrent games leak unfinished results into the draft prior

`ml/context.py:39–46,67–83,148–175` · `ml/dataset.py:99–113` · `ml/ablation.py:96–99`

History is ordered by match start. A result becomes available immediately after kickoff, even if the match will continue for another half hour.

The actual dataset contains this pair.

| Match | Start epoch | Duration |
|---|---:|---:|
| 85617616 | 1780086615 | 1,978 s |
| 85617626 | 1780086619 | 1,450 s |

The second match's league draft score with the selected shrinkage of 5 is `0.030844`. Excluding the unfinished first match gives `0.014750`.

I found 153 overlapping ordered pairs in the dataset. The overlapping games lack registry teams, so this establishes leakage in the draft experiment. I found no equivalent overlapping named-team pair in the current Elo dataset.

**Smallest fix:** Carry result-availability timestamps through the context dataset and bundle. Replay only results available strictly before the prediction match starts. Regenerate the affected ablation.

### 3. P0 — Context-head cross-validation leaks held-fold labels into fitting

`ml/context_fit.py:89–97,105–134` · `ml/train.py:190–201`

Context features are computed once from the full history. The cross-validation loop then fits each head on every other fold, including later games whose ratings incorporate outcomes from the held fold.

I flipped only the outcome of match 38783503 in fold 0. The fit-side Elo feature for match 45038801 in fold 1 changed from `0.292145` to `0.281406`.

This contaminates the regularization selection for the shipped head. It does not establish that the outer test split was used directly for fitting.

**Smallest fix:** Use forward-chaining series folds, with context histories constructed from the eligible past for each fold. Test that changing a held outcome cannot change that fold's fitting inputs.

### 4. P0 — Replay-banner frames can replace the live match

`engine/engine.py:309–354,356–388,722–747` · `tests/test_extras.py:397–404`

The replay check happens after identity voting and match creation. It is also bypassed whenever `new_match` is true.

I supplied 40 live frames of 112691800, followed by 25 replay-labelled frames of 112714806 and then the original live game. The eighth highlight frame started 112714806, added 112691800 to `finished_ids`, and the returning live game was held as a replay.

An off-game replay with a valid draft also populated the next live game's context.

**Smallest fix:** Reject explicitly replay-labelled observations before draft acceptance, postgame processing, identity voting and match creation. Cover a different-ID highlight and an off-game draft replay.

### 5. P0 — The last Rejuvenator credit can become a confirmed kill

`engine/engine.py:596–623,824–838` · `engine/extras.py:247–258`

The revive decision checks whether the credit is active when death confirmation finishes. Spending the final credit can clear that flag first.

I reproduced this on the actual 112691800 scan.

| Game time | Amber slot 0 countdown | Credit reading | Engine result |
|---|---:|---|---|
| 1012 | — | Present | 19 Sapphire kills |
| 1013 | 3 | Absent | Death pending |
| 1014 | 2 | Absent | Death pending |
| 1015 | 1 | Absent | 20 Sapphire kills |
| 1016 | — | Absent | Feed shows `revived` |

The API has 19 Sapphire kills through 1015. The engine emits a confirmed kill with confidence `0.912`. Correcting that kill changes the actual v3 tier-2 prediction at 1015 from `0.2510` to `0.2532`.

**Smallest fix:** Retain credit evidence from the onset of the countdown, including a contemporaneous credit disappearance. Keep ambiguous deaths pending or uncertain until resolved. Add this footage-derived regression.

### 6. P0 — Recognized revives are still displayed as kills

`engine/engine.py:617–623,1049–1063` · `overlay/overlay.js:295–306,322,333–339`

The new revive rule excludes recognized revives from kill features. The snapshot serializer still turns every non-voided death into a `kill` event. The overlay displays the event without checking its uncertain status.

In 112691800, the recognized revives at 988 and 1000 appear as Sapphire kills with confidence `0.995` and `0.999`.

**Smallest fix:** Exclude recognized revives from the published kill list, or expose an explicit revive event that the overlay renders appropriately. Assert the outgoing snapshot in the revive regression.

### 7. P0 — Credit coverage can assert zero claims despite missing observations

`engine/extras.py:155–186,227–245`

Credit coverage advances whenever either screen contributes a vote. It also tolerates gaps longer than the glow-state reset threshold.

I reproduced two failures without a kill feed.

- Reading only the left credit box continuously produced `0.0` for both factions at game time 630.
- Reading both boxes as off through 599, withholding them through 615, then reading Amber as on produced `amber_rejuv_active=1.0` and `amber_mid_boss=0.0` at 619.

The second case resets the glow debouncer after 12 seconds but preserves count completeness for 30 seconds. The resumed positive becomes an initial observation without recording a claim.

**Smallest fix:** Track coverage per side. Invalidate count completeness when an unread interval prevents determining whether a new claim occurred. Reconcile resumed positive credits against existing claims.

### 8. P0 — Pending glow votes survive clock regressions and long gaps

`engine/extras.py:167–180,189–192` · `engine/filters.py:74–88`

`rejuv_seen_t` tracks confirmed supporting observations. It does not track the timestamps of unfinished debounce runs.

Two synthetic reproductions passed through the actual engine.

- Positive observations at game times `600, 601, 600` confirmed an Amber claim at 600 using the observation at 601.
- Initial positive observations at `600, 601, 630`, with no intervening glow readings, confirmed `rejuv_active=1.0` at 630.

**Smallest fix:** Track the last qualifying vote separately from confirmed-state freshness. Break pending runs on excessive gaps and backward game-time movement.

### 9. P0 — Kill-feed hero evaluation uses the label being scored to select the match

`tools/eval_killfeed.py:219–245,311–355` · `docs/killfeed.md:94–106`

The matching cost rewards agreement between predicted and API victim hero IDs. The evaluator then reports hero accuracy on those selected pairs.

I replayed the cached held-out feed crops and removed only the hero-agreement cost in memory.

| Match | Matched kills | Published pairing, correct victims | Without hero-assisted pairing |
|---|---:|---:|---:|
| 109111762 | 64 | 32 | 25 |
| 109130915 | 53 | 40 | 39 |

The matching choice materially affects the reported identity result. The alternative pairing is a sensitivity check, not newly established ground truth.

**Smallest fix:** Establish event correspondence independently of the identity being evaluated. Exclude ambiguous crowded windows or adjudicate them separately. Recalculate the affected metrics.

### 10. P1 — Contradictory claimant evidence still emits an attributed event

`engine/extras.py:113–147` · `engine/engine.py:824–837`

When both credit boxes transition from off to on together, the tracker processes left first, appends its claim, then discovers the contradiction on the right. `unresolved` suppresses subsequent feature counts, but the first claim is still returned and emitted as confirmed.

With both screens switching on at 600, I obtained a confirmed Amber claim at 602 and unknown claim counts.

**Smallest fix:** Resolve the entire candidate set before committing any claim. Simultaneous contradictory evidence must leave ownership unknown. Preserve the distinction between unresolved evidence and confirmed events.

### 11. P1 — Feed decisions can invent an earlier claim timestamp and understate detection latency

`engine/extras.py:120–133,245` · `eval/mid_boss_eval.py:26–49`

The winning faction receives the timestamp of the first vote irrespective of which faction supplied it. The count also remains known while claimant votes accumulate if no kill line was recognized.

One stray Sapphire line at 600 followed by Amber lines at 609–616 produced an Amber claim timestamped 600, emitted at 615.

On the actual feed-only replay of 109130915, the claim timestamp was 1567, but the decision arrived at 1582. The evaluator reports a seven-second delay after the API kill at 1560, although confirmation took 22 seconds.

**Smallest fix:** Track first supporting evidence and confirmation separately. Use confirmation time for live detection latency and withhold counts while credible claim evidence is unresolved.

### 12. P1 — Portrait fallback can give the same hero to both factions

`engine/extras.py:196–203,260–274,281–291`

Draft validation checks uniqueness across all twelve picks. The portrait fallback checks each side independently.

Five or more agreeing frames with heroes `[1,2,3,4,5,6]` on both screens produced both identical lineups in `Engine.context()`.

**Smallest fix:** Validate uniqueness across the combined portrait lineups before emitting context. Withhold conflicting identities until resolved.

### 13. P1 — Objective evaluation double-counts detections and mislabels a Walker

`tools/eval_killfeed.py:117–123,364–379,466–472` · `ml/features.py:79–82` · `docs/killfeed.md:116–119`

The objective evaluator independently searches for a nearby line for every API objective. A detection can therefore satisfy multiple objectives, irrespective of structure type.

In 109111762, ten detected objective lines produced eleven claimed matches. The same Sapphire line at 1439 matched API destructions at 1436 and 1439. A Walker prediction at 1763.5 also matched the core destruction at 1758.

Additionally, `objective_class()` excludes objective ID 8 from Walkers, contrary to the training extractor. The actual 112714806 Walker at 772 receives class `-3`.

**Smallest fix:** Share the objective mapping with the extractor, use one-to-one matching with compatible types, and regenerate the affected classifier labels and report.

### 14. P1 — The published death-error totals are inconsistent with the measurements

`docs/reports/readers-on-footage.md:44–53` · `docs/reports/cv-eval.md:30–39`

The four published before/after rows imply these absolute team-count errors.

| Match | Before | After |
|---|---:|---:|
| 112691800 | 3 | 1 |
| 112714806 | 2 | 1 |
| 109111762 | 6 | 3 |
| 109130915 | 3 | 0 |
| **Total** | **14** | **5** |

The reported count-error reduction is correct. The accompanying statement that nine of **18** extra detections were marked as revives is unsupported. Replaying `cv_eval` gives `3 + 2 + 8 + 3 = 16` extra detections, including nine marked revives.

**Smallest fix:** Correct the denominator to 16 and distinguish extra detections from net team-count error.

### 15. P1 — Inferred credit availability is presented as API ground truth

`ml/features.py:270–275,290–296` · `tools/eval_portraits.py:81–88,137–138,213–225` · `docs/reports/readers-on-footage.md:55–68`

The API supplies claimants and kill times. It does not establish whether credits remain unspent. The evaluation constructs a fixed-duration proxy and reports agreement with it as agreement with API credit state.

The project's own footage analysis at `docs/portraits.md:155–166` shows the first 112691800 credit lasted 28 seconds. At 1050 the fixed-duration feature still says active, although the icons disappeared by 1012.

The reported 56/56 snapshot agreement reproduces against the proxy. It cannot establish 56/56 agreement with actual remaining credits.

**Smallest fix:** Identify the inferred window as a proxy throughout the evaluation and reports. Score actual icon presence separately using manual labels. Preserve unreadable predictions as abstentions with reported coverage.

### 16. P1 — Scene training reports a metric mixing label sources

`tools/eval_scene.py:153–175,187–190` · `docs/contracts.md:93–97`

Training replaces manual in-game labels with engine-derived replay labels and then prints a single `train_accuracy` over the combined rows.

I found 33 such weak replay substitutions in the cached development features. The held-out evaluation separates sources, but this training metric violates the same provenance rule.

**Smallest fix:** Retain provenance per training row and report separate manual and weak training metrics, or omit the combined training accuracy.

### 17. P2 — Post-gap portrait reconfirmation counts disagreeing readings

`engine/engine.py:542–553,572–587,891–904` · `tests/test_extras.py:287–292`

After confirming everyone alive and introducing a 20-second gap, I supplied dead, alive, dead for one slot. The third resumed tick returned `amber_alive=6.0` and `amber_dead_s=0.0`.

Three readings were present, but no new state was confirmed.

**Smallest fix:** Require a newly confirmed debounce state per slot after a coverage break. Keep the prior confirmed state separately if needed for event continuity.

### 18. P2 — Feed cache provenance is checked against the present video, not the cached crops

`tools/enrich.py:34–48` · `tools/eval_killfeed.py:83–108`

The crop index stores the box and frame list without the recording fingerprint. Enrichment compares the scan fingerprint with the video currently at the expected path.

Replacing a VOD with another encode or recording and rescanning it while retaining an older crop directory passes that check. Old crops can then be attached to new observations by timestamp.

**Smallest fix:** Record the source fingerprint when generating the crop index. Require equality between the cache and scan fingerprints before enrichment.

### 19. P2 — Start-time, alignment and precision regression coverage is incomplete

`tests/test_extras.py:231–239,324–353` · `docs/review-log.md:142–144`

The review log claims regression tests for all fifteen earlier findings.

- The cutoff tests replace the function responsible for resolving archived starts.
- The clock-regression test jumps from 399 to 299 and permits missing features, so it does not exercise accepted one-second jitter.
- There are no direct `model_on_video` regressions for future-only frames, unusable exact frames or same-tier prediction.
- There is no direct raw-player midpoint regression.

**Smallest fix:** Mock `load_match()` with a real-shaped payload, exercise identity acquisition and reconstruction, and add focused regressions for the missing cases.

### 20. P2 — D25 still misstates the sample boundary and discrepancy

`docs/reports/model-on-video.md:38–46` · `docs/decisions.md:32` · `engine/engine.py:45–48`

I reproduced the 49-reading median errors of 602, 227 and 418, and the five exceptions. Seven readings were exactly 10,000 souls, so the sample was at least 10k. The largest discrepancy from the shown value was 2,183, which is 1,183 beyond the interval's upper boundary.

The engine comment also still describes the rounding interval as certain despite those exceptions.

**Smallest fix:** Correct the sample boundary, distinguish discrepancy from interval exceedance, and describe the offset as an empirical estimate.

## Verification performed

- All **64 engine and extras tests** passed.
- A broader targeted run produced **103 passes and 17 setup errors** because the read-only sandbox provides no writable temporary directory.
- Replayed all five cached scans, reproducing the eight distinct Mid Boss claims, including the steal and the repeated airing.
- Reproduced all 28 model-on-video comparisons, the four same-tier baselines and the reported snapshot feature agreement against the implemented API-derived references.
- Independently replayed both held-out kill-feed crop sets and checked the actual v3 bundle and context datasets.
- Working tree remained clean.

**Verdict — Do not sign off.**