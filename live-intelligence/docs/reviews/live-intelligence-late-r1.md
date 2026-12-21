# Late decisions (D40d-D45) — Round 1 review

**Range reviewed:** `47eba21..8cbb560` on `research/live-intelligence`, limited to `live-intelligence/`.

I reproduced the principal souls accuracy figures, the Mid Boss claim distribution, the week-55 kill matching result, and the week-55 tier-3 probability comparison. I found no new direct use of API match truth in live feature computation.

## Findings

1. **P1 — Replay frames can permanently corrupt live structure counts (D45).**

   `src/dlns_live/vision/minimap.py:363-385`, `src/dlns_live/pipeline.py:177-181`, `src/dlns_live/eval/cv_eval.py:44-48`.

   Both paths update sticky geometry evidence before the engine rejects replay frames. `StructureFeed` subsequently rejects those frames, but the geometry choice has already changed.

   **Reproduction:** Replay the saved week-40 scan from video 5500–5640, inserting 24 replay-labelled finals-map fixture frames before video 5593. The unmodified sequence declares one walker loss. The injected sequence declares both patrons, six base guardians and three shrines lost around game seconds 1486–1488. The API records none of those losses then. The tracker cannot retract them.

   **Fix:** Update geometry evidence only on accepted live frames in both paths. Add this mixed-geometry replay regression.

2. **P1 — A previously counted death beyond the final clock survives in the result (D40d).**

   `src/dlns_live/engine/engine.py:919-921,1198-1215,1599-1620`.

   The new `after_result` guard handles deaths emitted after settlement. It misses deaths already emitted before a clock correction.

   **Reproduction:** Extend `test_week52_r4.py`’s H stream with two agreeing postgame observations at 35 seconds. The confirmed death at 36 is correctly hidden on the 35-second live tick. The resulting `match_end.evidence["engine_kills"]["sapphire"]` is nevertheless 1, and the postgame state shows it again.

   **Fix:** Reconcile already-counted deaths against the accepted final clock before recording totals. Keep their evidence uncertain and exclude them consistently from subsequent state.

3. **P1 — A no-op continuation removes a finished recording’s settled deaths (D40d).**

   `src/dlns_live/run.py:250-259,274-276`, `src/dlns_live/pipeline.py:142-153,449-451`.

   File resume unconditionally clears the finished marker and rebuilds without EOF settlement before checking whether any frames follow.

   **Reproduction:** Run `pipeline_with(eof_stream())` to completion, then call `resume(continuing=True)` and `run(iter([]), ends_recording=False)`. The finished marker changes from true to false and the stored death count from 1 to 0. A repeated bounded CLI invocation whose requested interval is already covered takes this path.

   **Fix:** Preserve the previous finalized state until continuation actually supplies a frame, or restore settlement when an attempted continuation supplies none.

4. **P2 — The souls estimator accepts boxes from an earlier frame of the same game second (D44).**

   `src/dlns_live/engine/engine.py:1391-1395,1423-1429`.

   `b.time == t` establishes game-second equality, which does not establish frame identity.

   **Reproduction:** In `N1SiFHm7XiA`, video 1594 and 1595 both read game second 578. Sapphire’s fourth box changes from 5800 to missing. The second estimate remains 42,300 using the earlier box, instead of falling back to 42,500. I found 12 such refinements across the ten scans.

   **Fix:** Pass the six current-frame filter acceptance results into `_souls_estimate`. Require all six to have succeeded.

5. **P2 — Souls gain still differs from training at the first snapshot (D44).**

   `src/dlns_live/engine/engine.py:1516-1524`, `src/dlns_live/ml/features.py:234-242`, `docs/reports/souls.md:77-79`.

   Training uses a zero baseline at 180 seconds. Serving subtracts the earliest observed starting wealth, or returns `None`.

   **Reproduction:** All 548 DLNS and 20,003 high-rank first snapshots have `souls_180s == souls`. At 180 seconds in match 112691800, the engine gives amber 10,500 souls and 7,137.93 gain. The API gives 10,537 for both. Seven of the ten games lack a complete gain pair at that snapshot.

   **Fix:** Implement the training baseline for the first snapshot and test against `state_at`. Recalculate tier availability as well, since missing gain can force fallback even when its coefficient is zero.

6. **P2 — Clock rollback lets future souls enter the gain feature (D44).**

   `src/dlns_live/engine/engine.py:1516-1524`, `docs/contracts.md:20-22`.

   `now_t = max(hist)` can select a later game second than the current tick, including the wrong side of the 900-second span boundary.

   **Reproduction:** Feed steady 50k totals through 900, then 53k at 901 and 51k at a corrected 900. The corrected tick publishes 51,300 souls but retains the 1,800 gain calculated from 901 using the 300-second span.

   **Fix:** Select the latest accepted history entry at or before `t` and restrict baseline selection to earlier entries.

7. **P2 — The badge hold can exceed its 30-second limit indefinitely (D43).**

   `src/dlns_live/engine/engine.py:847-861`, `tests/test_status_badge.py:45-61`.

   A single dead classification or missing badge resets `_badge_since` while the debounced portrait remains dead.

   **Reproduction:** Use `badge_stream(705, 760)` with one additional dead-classifier reading at 738 and no countdown. Amber still shows five alive at 759, 49 seconds after the hold began. Two unbadged frames at 738–739 produce the same failure.

   **Fix:** Keep the original hold deadline for the death episode across unconfirmed fluctuations. Reset it on a confirmed transition or a genuinely new death.

8. **P2 — All five reported badge-miss runs occur after the API match ended (D42/D43).**

   `scripts/badge_misses.py:102-133`, `scripts/alive_accuracy.py:287-325`, `docs/reports/alive-accuracy.md:292-313,325-333`, `docs/decisions.md:54`.

   The scoring scripts continue deriving API alive labels beyond `duration_s`.

   | Match | API duration | Reported badge-miss seconds |
   |---|---:|---:|
   | 109111762 | 1758 | 1762–1765 |
   | 112714806 | 1703 | 1709–1712 |
   | 85214988 | 2046 | 2048–2053 |
   | 85225088 | 2181 | 2184–2187 |
   | 85234319 | 2109 | 2115–2116 |

   All 20 headline improvement seconds fall outside the API timeline. Restricting the accuracy replay to `t < duration_s` removes 144 of 35,980 side-seconds across the ten games.

   **Fix:** Bound API comparisons by match duration. Report postgame HUD observations separately with appropriate provenance and regenerate the before/after tables.

9. **P2 — The kill-sensitivity conclusion overstates the measured bound (D40d).**

   `scripts/kill_sensitivity.py:245-282`, `docs/reports/kill-sensitivity.md:155-165`, `docs/decisions.md:51`.

   The reported 0.7-point maximum reproduces on the 53 sampled snapshots. It does not bound live errors between snapshots.

   **Reproduction:** At game second 977 of 100521177, video 7700, tier 3 gives 0.48691. Replacing only the four kill inputs with their API values gives 0.46027, a **2.66-point** difference. Separately, the claimed three-kill-per-side target permits opposite errors. Applying recent `amber +3, sapphire −3` where sapphire has three recent kills gives a 5.02-point p90 across 1,786 eligible snapshots.

   **Fix:** Qualify the snapshot maximum, measure per-second effects, and distinguish a one-sided error budget from a per-side budget.

10. **P2 — Simulated old kill errors create impossible feature combinations (D40d).**

    `scripts/kill_sensitivity.py:84-100,217-222`, `docs/reports/kill-sensitivity.md:19-24`.

    Removing an old kill can leave the cumulative count below the recent count. On `dlns_f3`, amber −3 with old placement produces this contradiction in 966 of 4,262 rows. Match 38783503 at 360 seconds has four total and four recent amber kills. The perturbation produces one total and four recent.

    **Fix:** Restrict old-kill removals to available old kills and recent removals to available recent kills. Report eligible sample sizes and regenerate the sensitivity and outcome tables.

11. **P2 — An unreadable archive wrapper bypasses D38 result invalidation (D40d).**

    `src/dlns_live/eval/no_early_death.py:87-100`, `src/dlns_live/tools/labels.py:21-24`.

    The production loader extracts `["match_info"]` before the new malformed-payload handling runs.

    **Reproduction:** Store a successful `held` evaluation, then recheck with an archive whose decoded JSON is `{}`. The loader raises `KeyError`, the evaluation aborts, and the earlier API result remains stored. Invalid JSON similarly fails before `check()`.

    **Fix:** Handle malformed archive decoding and wrapper validation through the same unusable-result path, with regression tests exercising the production loader.

12. **P2 — Round-map accuracy claims exceed the saved evidence (D45).**

    `docs/minimap.md:225-242`, `docs/decisions.md:56`.

    The report says week-52 shrines never read wrongly. The three saved `data/eval/minimap_round/*.json` week-52 results contain 13 false-negative and seven false-positive shrine frame classifications. The assertion that every tier-2 snapshot reaches tier 3 also conflicts with 100521177, where two of eight remain tier 2.

    **Fix:** Distinguish frame classification errors from confirmed destruction events and state the actual tier promotion counts. The week-55 result itself reproduces, including all nine tier-3 snapshots and the 0.64-point median gap.

## Verification

The focused read-only test run passed **158 tests**. The full suite recorded 729 passes, 31 failures and 119 errors under filesystem and socket restrictions, so I could not establish a clean full-suite result. I used the existing virtual environment because `uv` could not create its cache lock. No files were modified.

**Verdict: do not sign off**.