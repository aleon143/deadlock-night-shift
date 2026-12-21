# Late decisions (D40d-D45) — Round 2 review

**Range reviewed:** `8cbb560..2a5e0bf` on `research/live-intelligence`, limited to `live-intelligence/`. All paths below are relative to that directory.

I reproduced the principal accuracy figures, the mixed-map replay regression, the revised kill perturbations and the tier-promotion counts. I found three P1 defects and seven P2 findings. No files were modified.

## Round-1 verdicts

| # | Severity | Verdict | Evidence |
|---|---|---|---|
| 1 | P1 | Resolved | Replayed week 40, video 5500–5640, with and without 24 replay-labelled finals-map frames before 5593. Both runs produced identical geometry evidence and only the sapphire centre walker loss at 1517. A separate continuation defect remains below. |
| 2 | P1 | Partly | The H stream ending at 35 now stores the death at 36 as uncertain, with `after_result=true`, and publishes zero sapphire kills. Verified through an in-memory pipeline store. Voided results and witnessed revives still expose defects in reconciliation. |
| 3 | P1 | Partly | A normally exhausted empty continuation restores the finished marker and one settled death. A continuation that raises before processing its first frame still loses the death. |
| 4 | P2 | Resolved | In `N1SiFHm7XiA`, video 1594 and 1595 now produce 42,300 and 42,500 respectively at game second 578. |
| 5 | P2 | Resolved | All 548 DLNS and 20,003 high-rank first snapshots have gain equal to souls. Match 112691800 now gives 10,500 for both amber inputs at 180 seconds. Replayed coverage is 156/156 team-snapshots, median gain error 222. |
| 6 | P2 | Resolved | The 901 → 900 rollback reproducer now changes the gain from 1,800 to 1,001, using the corrected 51,300 estimate and the 180-second span. |
| 7 | P2 | Resolved | Both the isolated dead reading at 738 and the unbadged frames at 738–739 now leave amber at six alive by 745 and at 759. The episode deadline survives both fluctuations. |
| 8 | P2 | Partly | The replay excludes 144 postgame side-seconds and reproduces zero in-game badge misses before and after D43. The tolerance calculation still consults postgame API labels, and the report overstates what its HUD-only measurement establishes. |
| 9 | P2 | Partly | Reproduced 0.48691 → 0.46027 at second 977 of 100521177 and 5.02 points p90 for opposite recent errors on 1,786 eligible snapshots. The revised cumulative kill-difference target still fails for mixed-age errors. |
| 10 | P2 | Partly | The reported old amber −3 case at 360 seconds in 38783503 is correctly excluded. The new eligibility rule admits impossible old additions at every first snapshot. |
| 11 | P2 | Partly | Through the production gzip/JSON loader, `{}` and invalid JSON now invalidate the earlier result. A corrupt compressed stream still raises `zlib.error` and leaves the earlier result stored. |
| 12 | P2 | Resolved | The saved week-52 shrine classifications sum to 13 false negatives, seven false positives and 14,549 correct. Replaying with and without the minimap produces 37/41 promotions. Week 55 reaches tier 3 on all nine snapshots, with median gap 0.0064. |

## New findings

### 1. P1 — Resuming a recording can invent a patron destruction

`src/dlns_live/vision/minimap.py:371-390`, `src/dlns_live/pipeline.py:135-150,331-337`

A fresh pipeline reconstructs the structure tracker from stored observations but cannot reconstruct the reader’s geometry evidence. The revised `pick()` also uses the previous average before incorporating the current frame. Together these can keep the wrong geometry active long enough to confirm a destruction.

**Reproduction:** Replay `dzTBAt8Ec7c`, video 7022–9187, through the pipeline with the saved minimap crops. Compare an uninterrupted run with a fresh pipeline resuming after 9141.

| Result | Uninterrupted | Resumed |
|---|---|---|
| Amber patron losses | 0 | 1 |
| Additional objective event | None | `amber:patron` at game second 2040, video 9151 |
| `objectives_observed` at the end of the interval | True | False |

Match 85234319’s API records no amber patron destruction. Amber wins. Repeating the shorter interval with the previous update-before-selection rule avoids the false destruction.

**Smallest fix:** Persist enough geometry evidence to restore the reader on continuation, or persist per-frame arc fills and replay the accepted ones during rebuild. Add a split-versus-uninterrupted regression at 9142.

### 2. P1 — A voided scoreboard result still removes confirmed kills

`src/dlns_live/engine/engine.py:1202-1226,1616-1631`

`_uncount_after()` changes the match before `_emit()` establishes whether the operator voided the result.

**Reproduction:** Use `h_stream()[:-1]` from `test_late_r1.py`, retaining the confirmed death at 36, then two scoreboard observations at 35. Rebuild with a `void_event` correction naming the resulting `match_end`.

The rebuilt match has a voided result, no winner and no final game time. Nevertheless, the death becomes uncertain with `after_result=true` and sapphire loses its kill.

**Smallest fix:** Determine whether the result is voided before applying its clock cutoff. A rejected scoreboard must leave the previously confirmed death intact. Test the correction through a rebuild.

### 3. P1 — Failed continuation can discard settled deaths without accepting another observation

`src/dlns_live/pipeline.py:146-165,452-468`

`resume(continuing=True)` commits the rebuilt rows without EOF settlement. The normal empty-iterator path repairs them, but exceptions bypass that path. The first yielded frame also clears the marker before processing succeeds.

**Reproduction:** Start with `pipeline_with(eof_stream())` and finish the recording.

| Operation | Finished marker | Stored deaths |
|---|---|---:|
| Original completed recording | True | 1 |
| After `resume(continuing=True)` | True | 0 |
| Source raises `OSError` before yielding | True | 0 |
| Separate run, first `process_frame()` raises | False | 0 |

The last case leaves an apparently interrupted recording even though no new observation was accepted.

**Smallest fix:** Keep the finalized database state until a new observation is successfully persisted. Make the transition transactional, with rollback or restoration on failure before that point. Cover both exception paths.

### 4. P2 — An excluded kill is republished as a Rejuvenator revive

`src/dlns_live/engine/engine.py:1625-1631,1673-1705`

The amendment clears `counted_as_kill` while retaining the original revive hypothesis. `_state()` interprets that combination as a revive even when the event is explicitly after the result.

**Reproduction:** Run `revive_stream([(2, 300)], lines=[(301, 6)])`, then confirm a scoreboard at 299.

The event at 300 is initially a confirmed sapphire kill. After settlement, its stored evidence correctly records `after_result=true`, but `recent_events` publishes the same event ID as an amber revive at 300.

**Smallest fix:** Exclude `after_result` events from published recent events before deciding whether they represent a kill or revive. Retain the uncertain evidence in storage.

The existing assertion at `tests/test_late_r1.py:29` also accepts the original emission. Assert that the amendment appears specifically on the result tick and verify the replacement row.

### 5. P2 — Corrupt DEFLATE data still bypasses D38 invalidation

`src/dlns_live/eval/no_early_death.py:88-100`, `src/dlns_live/tools/labels.py:21-24`

The new exception list misses `zlib.error`, which gzip can raise independently of `OSError`.

**Reproduction:** Store a successful `held` result, then supply the production loader with a gzip stream constructed in memory from `gzip.compress(b"{}")`, replacing byte 10 with `0x07`.

The recheck raises `zlib.error: invalid block type`. The earlier `evaluation_results` row remains present.

**Smallest fix:** Handle `zlib.error` through the same unusable-result path. Add a corrupt compressed-body fixture alongside the invalid-header and invalid-JSON cases.

### 6. P2 — The API duration bound does not cover every alive comparison

`scripts/alive_accuracy.py:338-351,368-376`

Filtering engine ticks stops the main comparison at the API end. The ±1-second tolerance still queries `t + 1`, and the fight minimum still extends through the entire five-second tail.

**Reproduction:** Use a synthetic 110-second match with one amber death at 100 lasting 10 seconds. At 109 the engine shows six alive and the API shows five.

The script returns `exact=0` but `within_1s_share=1.0`, because the inferred respawn at 110 is accepted as truth.

Three real fight tails also extend to or beyond the API end, in 112714806, 85234319 and 100521177. Separately, a scan containing only ticks at or after the end raises `IndexError` at `secs[0]`.

**Smallest fix:** Bound every API comparison to valid game seconds, including tolerance and fight windows. Return an empty or explicitly unscorable result when no eligible seconds remain.

### 7. P2 — The HUD-only badge statistic is presented as a verified death error

`scripts/badge_misses.py:124-132,171-178,217-229`, `docs/reports/alive-accuracy.md:323-340`, `docs/decisions.md:57`, `docs/contracts.md:93-97`

The script counts any badged portrait the engine considers alive. It does not establish whether that portrait is actually dead.

I reproduced the **37 → 16** side-seconds. The claim that these are dead portraits misread as alive is contradicted by the saved images.

- In 109130915, game seconds 1688–1693 account for six of the remaining 16 side-seconds. At video 5981, both badged sapphire portraits are visibly alive. The separate dead portrait has a visible 52-second countdown.
- In 85214988, video 2991, the two badged amber portraits are visibly alive. The opposing badged portraits are dead.

Additionally, `hud_only` is outside the contract’s enumerated `label_source` values.

**Smallest fix:** Preserve 37 → 16 as a descriptive count of badged portraits read alive. Use `weak` for pipeline-derived observations and report any manually verified error subset separately with `manual` provenance. Correct D45a and the report conclusion.

### 8. P2 — A cumulative kill-difference budget of three does not support the claimed probability limit

`docs/reports/kill-sensitivity.md:191-204`, `scripts/kill_sensitivity.py:73-90,109-125`

The model receives cumulative and recent kill differences independently. The simulations move all errors into one time window, while the recommendation constrains only the cumulative difference.

**Reproduction:** On eligible `dlns_f3` snapshots, remove three old amber kills and add six recent amber kills. The cumulative error is exactly +3 throughout this experiment.

| Tier-3 measurement | Result |
|---|---:|
| Eligible snapshots | 2,786 |
| Median absolute change | 2.62 points |
| 90th percentile | 4.77 points |
| Maximum | 8.53 points |

At 2700 seconds in match 85656129, the inputs move from 44 total / 5 recent to 47 total / 11 recent. The prediction changes from 0.45452 to 0.53982.

**Smallest fix:** Qualify the conclusion by the tested error placement. Establish separate cumulative and recent difference targets using mixed-age perturbations before claiming a 2.5-point p90 limit.

### 9. P2 — Old-kill additions remain impossible at the first snapshot

`scripts/kill_sensitivity.py:93-106`, `docs/reports/kill-sensitivity.md:27-37`

The revised eligibility rule always accepts additions, including an old kill at 180 seconds. An old addition there requires a kill at or before game time zero.

**Reproduction:** All 548 first DLNS snapshots have cumulative kills equal to recent kills on both sides. Every positive old perturbation nevertheless passes `applicable()`.

Excluding those first-snapshot additions changes the results materially.

| One-sided old error | Reported eligible cases | Corrected cases | Reported tier-3 p90 | Corrected p90 |
|---|---:|---:|---:|---:|
| 3 kills | 14,096 | 13,000 | 1.30 points | 1.15 points |
| 8 kills | 12,335 | 11,239 | 3.52 points | 3.07 points |

**Smallest fix:** Exclude positive old additions when the old window contains no playable time. Apply the same eligibility rule to outcome perturbations and regenerate the affected tables.

### 10. P2 — Regenerated reports disagree with the reviewed engine and with each other

`docs/reports/kill-sensitivity.md:6-19,118-129,142-145,164-165`, `docs/reports/week55-clean-test.md:26`, `docs/reports/souls.md:108-119`

The kill report identifies `8cbb560` as its engine, but its reproduction command runs the current engine. First-span gain availability changes the scored population.

| Measurement | Report | Replay at `2a5e0bf` |
|---|---:|---:|
| Tier-3 eligible seconds | 10,529 | 11,116 |
| Tier-3 seconds with kill error | 2,142 | 2,146 |
| Tier-3 share over one point | 2.2% | 2.11% |
| Tier-3 share over two points | 0.17% | 0.16% |
| Tier-2 eligible seconds | 11,352 | 12,379 |
| Ten-game fight depth exact, week-55 comparison | 36/42 | 34/42 |
| Early snapshots with both souls gains, souls limits section | 23/30 | 30/30 |

The worst tier-3 kill error still reproduces at 2.66 points. The revised seed-7 outcome experiment also returns a tier-3 ±1 Brier interval of `[0.00001, 0.00043]`, contradicting “Every interval includes 0.” The eight-old-kill p90 in the comparison prose is 0.033, while the revised script gives 0.0352 before correcting finding 9.

Finally, the statement that every feature value is API-derived is inaccurate for the per-second replay, which explicitly uses engine features. The API supplies the comparison labels.

**Smallest fix:** Regenerate the affected measurements on the final engine, reconcile the cross-report figures and distinguish API labels from video-derived feature inputs. Keep historical measurements separately identified if needed.

## Verification

- **Focused regression tests:** 113 passed, five filesystem-dependent cases deselected.
- **Full suite:** 744 passed, 31 failed, 123 errors. The read-only sandbox prevented a clean full-suite result, including temporary-file and socket-dependent tests.
- **Execution:** The requested offline `uv run pytest -q tests -p no:cacheprovider` could not acquire its cache lock. I used the existing virtual environment with bytecode generation and pytest file capture disabled.
- **Independent replays:** Confirmed 218/219 finals kills, 169/172 week-40 kills, 175/178 week-52 kills and 47/51 week-55 kills. Confirmed the revised 93.25% exact alive accuracy, 93.68% titan-cut accuracy and 99.79% titan-cut within-one accuracy.
- No new direct use of API match truth in live feature computation was found.

**Verdict: do not sign off**