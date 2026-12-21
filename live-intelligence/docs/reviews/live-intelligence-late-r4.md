# Late decisions (D40d-D45) — Round 4 review

**Range reviewed:** `961a31c..ea7693e` on `research/live-intelligence`, limited to `live-intelligence/`. All paths below are relative to that directory.

All six round-3 reproductions now pass. I found one new continuation recovery defect and confirmed it against both revisions. No files were modified.

## Round-3 verdicts

| # | Severity | Verdict | Evidence |
|---|---|---|---|
| 1 | P1 | Resolved | Replayed `eof_stream()` with the scoreboard at 299, voided `match_end` through the store and rebuilt. The death at 300 retains its witness at 301, `after_result=False` and one sapphire kill. No winner, final clock or broadcast outcome remains. |
| 2 | P1 | Resolved | Both original failures preserve the finished marker and one stored death. The iterator-construction failure survives the caller's subsequent commit. Failed publication at the 320-observation boundary leaves exactly 320 observations. The separate commit-failure publication regression is finding 1 below. |
| 3 | P2 | Resolved | A fresh `StateBus` receives exactly one publication after an empty bounded continuation. Its phase is `finished` and sapphire has one kill. |
| 4 | P2 | Resolved | Ran the complete alive reporting path in memory with model v5 and match 109130915 containing only a tick at 9999. Probability cost returns zero seconds and `unscorable=True`. The empirical outcome draw is explicitly unscorable and both random-sign comparisons complete. |
| 5 | P2 | Resolved | Reproduced all 80 jointly eligible scenarios, including 44 within the target. The original counterexample gives 2,568 snapshots, 2.71589 points p90 and 4.27270 maximum. Reversing the sides gives 2.69158 points p90. The report limits its conclusion to the tested grid. |
| 6 | P2 | Resolved | Captured the unrounded bootstrap results with seed 7 and 1,000 resamples. The tier-2 and tier-3 lower Brier endpoints are respectively `0.00000301592` and `0.00001582669`. Both are correctly marked `excludes_zero=true`. |

## Outstanding round-2 verdicts

| # | Severity | Verdict | Evidence |
|---|---|---|---|
| 2 | P1 | Resolved | The voided H-stream scoreboard preserves the confirmed death at 36 and one sapphire kill. The pending witnessed death also survives correction and rebuild. |
| 3 | P1 | Resolved | Reran the generator failure, first-frame failure, iterator-construction failure and periodic-boundary failure. All preserve the settled recording in SQLite. |
| 6 | P2 | Resolved | The synthetic 110-second case returns `exact=0` and `within_1s_share=0.0`. The fight-tail regression stops at second 105 of a 106-second match. Entirely unscorable reporting now completes. |
| 8 | P2 | Resolved | Amber −3 old / +6 recent produces 4.76924 points p90 and 8.52980 maximum across 2,786 eligible snapshots. Match 85656129 at 2700 reproduces `0.45452 → 0.53982`. The recommendation now constrains both differences and identifies the tested placements. |
| 10 | P2 | Resolved | Regenerated the engine populations, fight-depth counts, souls coverage and bootstrap results. The reported measurements reproduce, including both positive Brier intervals. |

## Outstanding round-1 verdicts

| # | Severity | Verdict | Evidence |
|---|---|---|---|
| 8 | P2 | Resolved | The ten-game replay excludes 72 game seconds, or 144 side-seconds. Exact accuracy is 93.25%, rising to 93.68% after the titan cut, with 99.79% within one. Replaying with and without badge holding gives zero in-game badge misses in both cases and 37 → 16 postgame side-seconds, correctly described as `weak` observations. |
| 9 | P2 | Resolved | Reproduced `0.48691 → 0.46027` at second 977 of 100521177. Opposite recent errors give 5.0182 points p90 across 1,786 snapshots. The revised two-sided measurement covers the previously missing joint eligibility case. |

## New findings

### 1. P2 — A failed continuation commit leaves the overlay showing a rolled-back frame

`src/dlns_live/pipeline.py:284-294,475-481,492-495`

The new periodic-commit suppression correctly keeps the first continuation frame transactional. However, `_advance()` publishes that frame before the explicit commit succeeds. If the commit fails, `_restore_finished()` restores SQLite and the engine without republishing the restored snapshot.

**Failing scenario**

1. Finish `revive_stream([(2, 310)], lines=[(311, 6)], n=320)`.
2. Attach a `StateBus` containing the finished snapshot.
3. Call `resume(continuing=True)`.
4. Supply one additional frame and use SQLite's `set_authorizer()` to reject the first `SQLITE_TRANSACTION` operation named `COMMIT`. Allow subsequent operations.
5. Inspect the database, pipeline and bus after the exception.

I ran this against both revisions using the production `process_frame()` path with a synthetic HUD observation.

| State after failure | `961a31c` | `ea7693e` |
|---|---:|---:|
| Finished marker | True | True |
| Stored observations | 320 | 320 |
| Stored deaths | 1 | 1 |
| Pipeline phase | finished | finished |
| Pipeline sapphire kills | 1 | 1 |
| Bus phase | finished | **in_game** |
| Bus health | idle | **live** |
| Bus sapphire kills | 1 | **0** |

At this boundary the base revision attempted its periodic commit before publication. The reviewed revision instead publishes the uncommitted observation, then restores only the internal state on failure. A subscriber can consequently receive a live state that the recording never accepted.

**Smallest fix:** On failure after successful first-frame publication, republish the restored finished snapshot while preserving the original exception. Add a regression that rejects the first continuation commit and asserts agreement between SQLite, `last_snapshot` and `bus.latest()`. Preserve the existing failed-publication rollback regression.

## Numerical verification

Every generated measurement section present in `data/eval/r11/kill_sensitivity.json` matched its regenerated counterpart, including the perturbation tables, mixed-age grid, two-sided grid, souls comparison and outcome metrics.

| Measurement | Reproduced |
|---|---:|
| Model | `v5+14d4c965-bfcb9e40` |
| Dataset | 4,262 snapshots, 548 matches |
| Two-sided scenarios / within target | 80 / 44 |
| Worst eligible tier-2 p90 | 0.91822 points |
| Worst eligible tier-3 p90 | 2.71589 points |
| Tier-3 maximum within target | 4.27270 points |
| Tier-3 eligible replay seconds | 11,116 |
| Tier-3 seconds with kill errors | 2,146 |
| Tier-3 share over one / two points | 2.11% / 0.16% |
| Tier-2 eligible replay seconds | 12,379 |
| Ten-game fight depth exact | 34/42 |
| Week-55 fight depth exact | 3/3 |
| Souls gain coverage | 156/156 team-snapshots |
| Early snapshots with both gains | 30/30 |

The `r11` artifact contains the statistical calculations without engine replay sections. I independently reran those replays and checked the corresponding `r10` measurements.

The revised report distinguishes API comparison labels from video-derived feature inputs. The simulated perturbations are identified as simulations, and the postgame badge statistic uses `label_source=weak`. I found no new API truth entering live feature computation.

## Tests

The requested offline `uv run pytest -q tests -p no:cacheprovider` could not acquire its cache lock under the read-only sandbox. I used the existing virtual environment with bytecode generation and pytest file capture disabled.

- **Focused regression suite:** 81 passed, one filesystem-dependent test deselected.
- **Full offline suite:** 761 passed, 31 failed, 125 errors under filesystem and socket restrictions.

A clean unrestricted full-suite result remains unverified.

**Verdict: do not sign off**