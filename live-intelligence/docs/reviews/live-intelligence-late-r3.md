# Late decisions (D40d-D45) — Round 3 review

**Range reviewed:** `2a5e0bf..961a31c` on `research/live-intelligence`, limited to `live-intelligence/`. All paths below are relative to that directory.

The original reproductions now pass. Additional cases expose gaps in result reconciliation, continuation recovery and the statistical conclusions. No files were modified.

## Round-2 verdicts

| # | Severity | Verdict | Evidence |
|---|---|---|---|
| 1 | P1 | Resolved | Replayed `dzTBAt8Ec7c` from 7022–9187 with a fresh pipeline resuming at 9142. Both executions produced identical geometry evidence, all 72 event IDs, zero amber patron losses and `objectives_observed=True`. This requires observations containing `minimap_fills`. |
| 2 | P1 | Partly | The H-stream correction now preserves the confirmed death at 36 and one sapphire kill. A witnessed death still awaiting settlement when the voided scoreboard arrives is lost. See finding 1. |
| 3 | P1 | Partly | Both original failures, a generator raising before yielding and a first-frame reader failure, restore the finished marker, one stored death and one engine kill. Iterator construction and the periodic commit boundary remain unsafe. See finding 2. |
| 4 | P2 | Resolved | The witnessed revive at 300, followed by a result at 299, becomes uncertain with `after_result=True` and disappears from `recent_events`. The amendment is emitted on the result tick and replaces the stored row. |
| 5 | P2 | Resolved | Rechecked a stored `held` result through the production loader using corrupt DEFLATE, truncated gzip, invalid JSON and `{}`. Each returned `unusable` and left zero evaluation rows. |
| 6 | P2 | Partly | The synthetic 110-second case now returns `exact=0`, `within_1s_share=0.0`. Fight tails are bounded and the empty comparison returns `unscorable`. The complete reporting path still fails for an entirely unscorable scan. See finding 4. |
| 7 | P2 | Resolved | Reproduced zero in-game misses before and after D43. Across 144 postgame side-seconds, the descriptive count changes from 37 to 16, with `label_source=weak`. The report correctly distinguishes this from verified errors. |
| 8 | P2 | Partly | Reproduced the original amber −3 old / +6 recent case on 2,786 snapshots, with 4.77 points p90 and 8.53 maximum. The complete published grid reproduces, but its proposed bound does not cover all two-sided mixtures. See finding 5. |
| 9 | P2 | Resolved | All 548 first snapshots reject positive old additions. Old ±3 now has 13,000 eligible cases and 1.15 points p90. Old ±8 has 11,239 and 3.07 points. Both outcome and sensitivity calculations use the eligibility rule. |
| 10 | P2 | Partly | The regenerated engine populations, fight depths, souls coverage and tier-3 Brier interval reproduce. The revised claim that only one Brier interval excludes zero misses the unrounded tier-2 result. See finding 6. |

**Compatibility limit for #1.** I repeated the split after removing `minimap_fills` from the stored observations to simulate an existing database. It again produced 73 events, an invented amber patron loss at 2040 and `objectives_observed=False`. The new persistence fix works for newly recorded observations. Older recordings require reprocessing to obtain the guarantee.

## Outstanding round-1 verdicts

| # | Severity | Verdict | Evidence |
|---|---|---|---|
| 2 | P1 | Resolved | The accepted scoreboard at 35 removes the previously counted death at 36 from both published and stored totals. The separate pending-death issue concerns voided results. |
| 3 | P1 | Resolved | A normally exhausted empty continuation preserves all 310 observations, the finished marker and one settled death. The newly introduced publication regression is covered below. |
| 8 | P2 | Partly | The ten-game comparison excludes 72 game seconds, or 144 side-seconds. Exact accuracy is 93.25%, with 93.68% exact and 99.79% within one after the titan cut. The all-unscorable reporting path remains incomplete. |
| 9 | P2 | Partly | Reproduced `0.48691 → 0.46027` at second 977 of 100521177 and 5.02 points p90 on the 1,786 eligible opposite-error snapshots. The revised mixed-age recommendation still overstates its coverage. |
| 10 | P2 | Resolved | Match 38783503 at 360 seconds rejects the old amber −3 perturbation. The first-snapshot addition defect is also fixed. |
| 11 | P2 | Resolved | Malformed wrappers, invalid JSON, corrupt compressed bodies and truncated gzip all invalidate the previous result through `load_match`. |

## New findings

### 1. P1 — A voided result still suppresses a pending witnessed kill

`src/dlns_live/engine/engine.py:923-925,1095-1118,1205-1231`

The revised ordering protects previously emitted kills. It still settles pending deaths against the scoreboard clock before establishing whether the result is voided. It then sets `end_read=True` even for a voided result.

**Reproduction:** Use `eof_stream()` from `tests/test_week52_r3.py`, append two scoreboard observations at 299, finish the recording, add a `void_event` correction for `match_end`, and rebuild.

| State | Ordinary EOF | Voided scoreboard and EOF |
|---|---:|---:|
| Sapphire kills | 1 | 0 |
| Death time | 300 | 300 |
| Witness time | 301 | 301 |
| `after_result` | False | True |

The corrected match has no winner and no final clock. Nevertheless, the witnessed death is excluded because `_emit_death()` interprets `end_read` with a missing final clock as grounds to suppress every later emission.

**Smallest fix:** Establish whether the result is voided before applying its settlement cutoff. Separate scoreboard recognition from acceptance of a result that bounds deaths. Add the pending-witness correction regression alongside the existing H-stream test.

### 2. P1 — Continuation recovery can still commit an unsettled recording on failure

`src/dlns_live/pipeline.py:173-178,281-285,462-487`, `src/dlns_live/run.py:277-280`

Two paths escape the intended transaction.

**Reproduction A:** Resume a finished `eof_stream()` with `continuing=True`, then supply a source whose `__iter__()` immediately raises `OSError`. Iterator construction occurs before the `try` block. The database remains in an open transaction with zero deaths. The caller's subsequent `store.commit()`, as performed by the CLI, makes that state durable.

**Reproduction B:** Use `revive_stream([(2,310)], lines=[(311,6)], n=320)`, finish, resume and make the first continuation frame's `bus.publish()` raise.

| Original observation count | Finished after failure | Stored deaths | Stored observations |
|---:|---|---:|---:|
| 310, equivalent death at 300 | True | 1 | 310 |
| 320, death at 310 | False | 0 | 321 |

The default `commit_every=20` makes `_advance()` commit the transaction before publication at 320 observations. `_restore_finished()` subsequently rolls back a transaction that has already committed.

**Smallest fix:** Construct the iterator inside the recovery block and suppress periodic commits while `_continuing_finished` is true. Clear that flag only after the explicit continuation commit succeeds. Test both paths with the default commit interval.

### 3. P2 — An empty continuation no longer publishes the restored final state

`src/dlns_live/pipeline.py:157-160,173-178,477-481`

The previous empty-continuation path called `finish()` with publication enabled. The replacement calls `_restore_finished()`, which rebuilds through `resume()` and calls `finish(publish=False)`.

**Reproduction:** Complete `eof_stream()`, attach a fresh `StateBus`, call `resume(continuing=True)`, then `run([], ends_recording=False)`.

- `pipeline.last_snapshot["phase"]` is `"finished"`.
- The stored death count is one.
- `bus.latest()` is `None`.

A resumed `--serve` invocation covering an already processed interval consequently has no final state to expose.

**Smallest fix:** After successful restoration of an empty continuation, publish the restored finished snapshot once. Add a regression using a fresh `StateBus`.

### 4. P2 — An entirely unscorable scan still aborts the alive report

`scripts/alive_accuracy.py:640-647,727-737,830-833`

The newly added unscorable-side handling succeeds in `engine_vs_api()`. The downstream probability and outcome calculations still assume eligible observations exist.

**Reproduction:** Supply match 109130915 with only a clocked tick at 9999, beyond its API duration. `engine_vs_api()` returns zero eligible seconds. Calling `per_second_cost()` with model v5 then raises:

```text
KeyError: 'amber_souls'
```

The empty DataFrame has no feature columns. The subsequent outcome calculation would also normalize an all-zero error distribution.

**Smallest fix:** Return an explicit unscorable probability result when no rows survive. Skip the empirical error draw when its distribution has zero observations. Exercise the complete report path with only postgame ticks.

### 5. P2 — The mixed-age grid does not establish the claimed bound for two-sided errors

`scripts/kill_sensitivity.py:138-160`, `docs/reports/kill-sensitivity.md:99-116,229-243`, `docs/decisions.md:58`

The grid perturbs one side at a time. Equivalent differences produce identical predictions on a particular snapshot, but removal eligibility changes which snapshots contribute to the percentile.

**Reproduction:** On `dlns_f3`, require at least three old kills on each side. Apply the following perturbations using `applicable_mixed()` and `perturb_mixed()`.

| Side | Old error | Recent error | Cumulative error |
|---|---:|---:|---:|
| Amber | −3 | +3 | 0 |
| Sapphire | −3 | 0 | −3 |

Both the cumulative and recent kill-difference errors are exactly +3, satisfying D45b's target.

| Tier-3 measurement | Result |
|---|---:|
| Eligible snapshots | 2,568 |
| Median absolute change | 1.635 points |
| 90th percentile | **2.716 points** |
| Maximum | 4.273 points |

Reversing the sides gives 2.692 points p90 on the same number of eligible snapshots.

The published one-side grid itself reproduces exactly. Its central cells establish approximately 2.5 points p90 for those specific populations. They do not establish the stated maximum for any mixture.

**Smallest fix:** Qualify the recommendation by the tested one-sided populations, or add two-sided mixed-age scenarios with joint eligibility and report the resulting percentiles.

### 6. P2 — Rounding hides a second positive Brier interval

`scripts/kill_sensitivity.py:309-314`, `docs/reports/kill-sensitivity.md:195-201`

The revised report says one Brier interval excludes zero. The outcome script rounds bootstrap endpoints to five decimal places before reporting them.

**Reproduction:** Capture the unrounded `paired_bootstrap()` results for seed 7, 1,000 resamples, random ±1, 639 eligible snapshots.

| Tier | Δ Brier | 95% lower | 95% upper |
|---|---:|---:|---:|
| 2 | 0.00012723 | **0.00000302** | 0.00024327 |
| 3 | 0.00024193 | **0.00001583** | 0.00044478 |

Both intervals exclude zero. The tier-2 lower endpoint becomes `0.00000` in the serialized output.

**Smallest fix:** Determine zero inclusion before rounding and retain sufficient precision for near-zero endpoints. Correct the report to identify both intervals. The practical effect remains tiny.

## Verification

The regenerated measurements otherwise agree with the reviewed code.

| Measurement | Reproduced |
|---|---:|
| Tier-3 eligible seconds | 11,116 |
| Tier-3 seconds with kill errors | 2,146 |
| Tier-3 share over one / two points | 2.11% / 0.16% |
| Tier-2 eligible seconds | 12,379 |
| Ten-game fight depth exact | 34/42 |
| Week-55 fight depth exact | 3/3 |
| Souls gain coverage | 156/156 team-snapshots |
| Early snapshots with both souls gains | 30/30 |

The regenerated kill perturbation, mixed-age, outcome, snapshot-replay and per-second-replay results matched their saved `r10` JSON counterparts. The alive per-second probability results also matched.

API comparison labels remain distinct from video-derived inputs in the revised prose. The postgame badge counts correctly use `weak`. I found no new direct use of API match truth in live feature computation.

**Tests:** The requested offline `uv run pytest -q tests -p no:cacheprovider` could not acquire its cache lock under the read-only sandbox. Using the existing virtual environment with bytecode generation and pytest file capture disabled:

- Focused regression suite — **107 passed**, six filesystem-dependent cases deselected.
- Full suite — **754 passed, 31 failed, 125 errors** under filesystem and socket restrictions.
- Archive corruption cases were independently exercised in memory through the production loader.

A clean unrestricted full-suite result remains unverified.

**Verdict: do not sign off**