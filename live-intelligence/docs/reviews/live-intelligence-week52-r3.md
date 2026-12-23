# Week 52 — Round 3 review

Reviewed `4fcb6f9..8d69528` read-only. No files were modified.

**The reported aggregate scores reproduce. Event-level correctness problems remain, including inconsistent kill counts from the same witness evidence, incomplete settlement at match end, and false kills after a misread hold.**

All paths below are relative to `live-intelligence/`.

## Round-2 findings

| Finding | Verdict | Evidence |
|---|---|---|
| A — Revive takes an ordinary death's witness | **Partly** | The original 300/309 regression passes. A death beginning at 311 still loses its line to the revive at 300. Duration-derived capacity also undermines the reservation. See 1–2. |
| B — Joint allocation of two ordinary deaths | **Resolved** | The original 300/301 deaths receive witnesses 288 and 301. `_assign` shares the same capacity columns across eligible deaths and maximizes assignments in this case. A separate decision-timing problem remains in 2. |
| C — Deaths dated at or before 30 seconds | **Resolved** | All three regressions pass. Onset rejection is independent of completeness, first sight uses the initial reading, and an early witness cannot replace the portrait date. Early lines still provide affirmative evidence. See 4. |
| D — One stray alive reading releases the hold | **Partly** | The isolated reading regression passes. Three readings separated by a coverage lapse still release the hold, producing a confirmed false kill. See 3. |
| E — EOF and future-dated settlement | **Partly** | `finish()` recovers both original EOF deaths and is idempotent. Deferred deaths can remain outstanding at a confirmed result, appear ahead of the final clock, or leave published snapshots stale. See 5–7. |
| F — Occluded objectives become kills | **Partly** | The ambiguous-score change works. Both solid-block reproductions still classify as kills. The measurement dispute supports a narrower claim than the documentation makes. See 8. |
| G — Duplicate roster rows | **Partly** | Exact duplicate slots and account IDs are rejected. Invalid slot types and values still permit a successful check, and unhashable values escape the error handler. See 9. |
| H — Classifier and residual documentation | **Partly** | The 17.0% and 24.7% figures and residual times reproduce. The explanation assigning the 1276 miss to the long-name player is contradicted by the footage and API. See 10. |

## Outstanding round-1 findings

| # | Verdict | Evidence |
|---|---|---|
| 2 | **Partly** | Ordinary-first allocation fixes the original collision. The deadline and capacity cases in 1–2 remain. |
| 3 | **Resolved** | Neither the original gap streams nor the round-2 boundary streams produce a death dated at or before 30. |
| 7 | **Partly** | The initial false dead state is cleared, and countdown detection remains available. The hold can still be released across missing observations. |
| 9 | **Partly** | Empty wide panels and ambiguous scores are rejected. Occluded objective-sized panels can still supply a kill witness. |
| 10 | **Partly** | Empty, short and exactly duplicated rosters fail validation. Invalid slot values remain accepted. |
| 11 | **Partly** | The engine tally and residual counts are corrected. The residual cause is still misattributed. |
| 12 | **Partly** | `tests/test_id_misreads.py:60–64` isolates the confidence check. The compact-reader tests still stop at `is_kill_panel`, and round 2 added no complete-reader occlusion regression. |

## P1 — Incorrect kills and event timing

### 1. Assignment discards the identity of the capacity unit it selected

`src/dlns_live/engine/engine.py:895–906,919–922,954–956,970–972`  
`src/dlns_live/engine/extras.py:290–304`

The assignment distinguishes the first unit of a feed event from subsequent duration-derived units. It then discards `k` and returns only the event and its offset. `use_line()` consumes whichever unit happens to be next.

I reproduced this with one compact line visible from 302 through 308, a revive at 300 and an ordinary death at 307.

```python
s = revive_stream(
    [(2, 300)],
    ordinary=[(4, 307)],
    lines=[(302, 7)],
    compact_lines=True,
)
```

| Input | Ordinary witness | Revive witness | Kills |
|---|---:|---:|---:|
| Every frame | 302 | None | 1 |
| Same stream with frame 310 omitted | 307 | 302 | 2 |
| Recording ends at 308, followed by `finish()` | 307 | 302 | 2 |

With every frame, the ordinary death consumes the fresh unit at 310. Without that frame, both decisions happen at 311, and iteration order gives the revive the fresh unit first.

No additional kill line was observed. The engine also records 307 as a feed witness even though the event started at 302.

**Smallest fix:** Preserve unit identity through allocation and consumption. Make fresh-line reservation explicit, and prevent an inferred duplicate unit from enabling a revive override that would otherwise lose its sole independent witness. Add the three variants above as regressions.

### 2. Decisions can become irreversible before competing evidence is available

`src/dlns_live/engine/engine.py:939–959`

The assignment is optimal for the currently confirmed evidence. `_resolve_witnesses` immediately commits some assignments even when a competing line is already visible and awaiting confirmation.

I reproduced three cases.

**Ordinary death takes a revive's line.** A revive at 300, ordinary death at 305, and distinct lines starting at 302 and 306 produce:

| Clock | Decision |
|---|---|
| 306 | Ordinary death takes 302. The line at 306 has its first reading. |
| 307 | The line at 306 confirms, but the ordinary death is already committed. |
| 311 | Revive resolves without a witness. |

The second line remains unused. Moving the ordinary death one second later gives two correctly witnessed deaths.

**Ordinary death loses its last eligible line.** With a trusted feed, ordinary deaths at 380 and 390 and distinct lines beginning at 390 and 391, the engine rejects the first death at 391 and gives 390 to the second. At 392, the second line confirms. Waiting one frame would permit both assignments.

**The revive deadline still precedes some eligible ordinary deaths.** With a trusted feed, a revive at 300, a line at 302 and an ordinary death beginning at 311, the revive consumes the line at 311. The ordinary death confirms at 312 and is rejected at 322. The line is within its valid −12-second window.

**Smallest fix:** Account for pending portrait runs and visible, unconfirmed competing lines before finalizing contested assignments. Bound the extra wait explicitly. A revive's deadline must cover the ordinary-death eligibility window of its proposed witness, including confirmation latency.

### 3. Misread-hold release crosses a coverage break

`src/dlns_live/engine/engine.py:654–660,707–733`

`_hold_alive_run` survives both missing portrait readings and coverage resets.

I used a portrait continuously rated dead from game time 5, with no genuine countdown.

- Alive readings at 31 and 32.
- Unread from 33 through 45.
- One alive reading at 46.
- Rated dead again from 47.

The engine emits a **confirmed kill at 47**. A shorter unread interval from 33 through 35 produces a confirmed kill at 37.

The three readings are not a sustained run. The first two precede evidence loss.

**Smallest fix:** Clear `_hold_alive_run` on an unread portrait, a portrait debounce break, and a full coverage break. Keep the hold itself until three consecutive eligible alive readings occur.

### 4. A line that D38 rules out can still confirm a kill

`src/dlns_live/engine/engine.py:843–852,891–906`  
`src/dlns_live/engine/extras.py:283–295`

The change prevents an early witness from changing a death's timestamp. It still allows that witness to establish the death.

I reproduced this with two ordinary portrait transitions at 31 and 35 and distinct amber-victim lines at 29 and 31.

| Available lines | Counted deaths |
|---|---|
| 31 only | 31 |
| 29 and 31 | 31, 35 |

The second death is confirmed at 38, dated 35, with `feed_witness_game_time_s=29`.

Under the unconditional D38 rule, the line at 29 cannot establish a real kill. It changes the count despite being impossible evidence under the engine's own assumption.

**Smallest fix:** Exclude lines starting at or before `NO_DEATH_BEFORE_S` from kill-witness eligibility, including reliability history. Retain their raw observations for investigation.

### 5. Deferred deaths are skipped at a confirmed match result

`src/dlns_live/engine/engine.py:962–982,1043–1056,1090–1097`

I reproduced the actual round-2 clock reversal by making the two confirming frames both read 300, then introducing a coverage break followed by an accepted clock of 299.

The engine correctly puts the confirmed death into `_deferred`.

Two subsequent agreeing postgame observations with final game time 301 then produce:

- A confirmed `match_end`.
- `engine_kills` of zero in its evidence.
- No published death.
- One death still in `_deferred`.

Calling `finish()` subsequently emits the confirmed kill at 300.

The postgame condition checks only `_awaiting_witness`. Furthermore, `_postgame()` captures the kill totals before pending settlement, so ordinary pending deaths can also leave incorrect result evidence.

**Smallest fix:** Settle both queues before recording a confirmed result's engine totals. Use the accepted final game time where available. Add result tests for a deferred-only queue and for ordinary pending deaths.

## P2 — Settlement, evidence and validation

### 6. EOF can publish an event after the final clock

`src/dlns_live/engine/engine.py:978–988`  
`src/dlns_live/eval/cv_eval.py:50–53`

Using the same two readings at 300 followed by a coverage break and the accepted clock of 299, I ended the recording immediately.

`cv_eval.run_engine` returned a final tick with:

```text
clock.game_time_s = 299
new_events         = [confirmed death at 300]
```

`finish()` invokes unrestricted settlement, which drains `_deferred` regardless of the last accepted clock.

There is also a direct path outside the waiting queue at `engine.py:791–794`. Without a watched feed, two dead readings at accepted times 36 and 35 immediately publish a death dated 36 on the tick at 35.

**Smallest fix:** Apply the publication-time guard to all death paths. Keep final settlement separate from a clocked tick when its evidence cannot be published at that tick's time.

### 7. EOF settlement leaves evaluation and live snapshots inconsistent

`src/dlns_live/eval/cv_eval.py:50–53`  
`src/dlns_live/pipeline.py:240–258,421–441`

Using the round-2 EOF regression with a revive at 300, a confirmed line at 301 and recording through 309, I exercised both integrations.

| Output after EOF | Sapphire kills |
|---|---:|
| `engine.match.kills` | 1 |
| Stored death events | 1 |
| Final evaluation tick state | 0 |
| Final evaluation tick features | 0 |
| `Pipeline.last_snapshot` | 0 |

The final pipeline snapshot also contains no recent kill. `Pipeline.finish()` writes event rows but never refreshes the state delivered to consumers.

Additionally, `Pipeline.resume()` clears derived rows and replays observations without preserving the fact that a completed recording was finalized. In the in-memory reproduction, the stored death count returned to zero after `resume()` until another finalization.

**Smallest fix:** Represent final settlement consistently in the engine, evaluation output, stored state and published state. Preserve completion status during rebuilds while keeping interrupted recordings resumable. Do not retroactively inject information into earlier prediction snapshots.

### 8. The occlusion dispute is only partly supported

`src/dlns_live/vision/killfeed_compact.py:40–45,104–120,128–137,233–234`

I reran the complete compact reader with synthetic lines using the actual arrow and FRIENDLY templates.

| Opposing panel | Classification |
|---|---|
| 170 px, FRIENDLY visible | `other` |
| 170 px, empty | `other` |
| 137 px, first 40 px of FRIENDLY covered | `other` |
| 137 px, first 45 px covered | `kill`, 0.85 |
| 170 px, first 50 px covered | `kill`, 0.85 |
| 170 px, only a 15 × 11 white rectangle | `kill`, 0.85 |
| 137 px, empty | `kill`, 0.85 |

I also instrumented the reader while rescoring all six games from the saved crops.

| Measurement | Result |
|---|---:|
| Accepted opposing panel observations | 4,179 |
| Accepted short panels classified `blank` | 1,752 |
| Short panels classified `ambiguous` | 0 |
| Accepted panels containing a solid 15 × 11 region | 7 |
| Accepted panels whose entire nonempty mask was one filled rectangle | 0 |

The evidence supports retaining a distinction between short names and ambiguous text. It also supports caution about rejecting every solid subregion.

It does **not** establish that an entirely rectangular mask cannot be distinguished from the observed names. The documented assertion that no mask feature separates them is too broad.

**Smallest fix:** Reject at least the whole-mask solid-rectangle case. Keep partially occluded objective-sized panels uncertain when positive name evidence is absent. Add complete-reader regressions, retain the six-game comparison, and narrow the measurement claim to the features actually tested.

### 9. Distinct roster values are still insufficient validation

`src/dlns_live/eval/no_early_death.py:29–50,77–91`

Across the 548 archived payloads, every roster has exactly the integer slots **1 through 12**.

Using the test payload with a death at 18, I replaced player 0 with a copy of same-side player 2 and changed its slot value.

| Replacement slot | `check_store` result |
|---|---|
| `"2"` alongside integer `2` | `held`, no API death |
| `-5` | `held`, no API death |
| `[]` | Uncaught `TypeError` |

A malformed account ID can trigger the same unhashable-value problem. The death-time conversion also accepts booleans and silently truncates fractional values.

**Smallest fix:** Validate the roster against the actual integer slot domain and validate account ID types before constructing sets. Reject malformed death times without coercing them into another value. Update the synthetic roster fixture to reflect the archived slot convention.

### 10. The remaining 1276 miss is attributed to the wrong player

`docs/reports/week52-misses-by-eye.md:15,109–114`  
`docs/backlog.md:21–25`

The residual times are correct. The long-name explanation is wrong.

For match **100521177**:

| API death | Player slot | Hero ID |
|---|---:|---:|
| 947 | 5 | 10 |
| 1276 | 3 | 77 |
| 1681 | 5 | 10 |
| 2278 | 7 | 72 |

The saved crop at video time 7575 clearly shows the long-name victim at the 947 death. At 8000 and 8004, the victim panel associated with the 1276 death is obscured by a chat bubble. At 8009, the name **BRAEDEN** is visible.

The cached reader produces one amber kill reading at game time 1281, insufficient to establish a confirmed witness. The engine records the left-slot-3 portrait at 1277 as unwitnessed.

This also calls into question the original grouping of all five misses under one long player name. The documentation should distinguish observed occlusion from a width-classification failure.

The finals example at report line 114 also describes a simple swap of 1744 and 1754. The round-2 evidence gives the new dates as 1753 and 1744.

**Smallest fix:** Correct the residual explanation, revisit the five-case grouping against the saved frames, and report the actual before-and-after dates. Preserve the reproduced aggregate measurements.

## P3 — Regression coverage

### 11. The EOF tests do not exercise the integrations they claim to cover

`tests/test_week52_r2.py:96–115`

The first test calls `engine.finish()` directly and checks `hasattr(cv_eval, "run_engine")`. Removing the actual EOF call from `run_engine` would leave it passing.

The second test advances the clock from 300 to 301 before requesting 299. That reversal exceeds the clock tracker's 1.6-second tolerance, so it does not exercise the deferred path in the original reproduction.

**Smallest fix:** Exercise `cv_eval.run_engine` with synthetic observations and `Pipeline.run` with an in-memory store. Make both confirming clock readings 300, assert that the break actually creates a deferred death, and cover clock recovery, EOF, postgame and match transition independently.

## Assignment and lifecycle checks

I found no separate defect in object-identity comparison itself. The same `FeedEvent` instance and unit ordinal share a matrix column across deaths. The problem occurs when consuming that assignment.

- **Costs:** The 1000/100 unmatched penalties dominated timing differences in the observed workloads. I found no cost-priority inversion in the ten replays.
- **Determinism:** The identity lookup does not sort by memory address. I found no evidence of nondeterminism on identical input. The frame-sensitivity in finding 1 is reproducible.
- **Waiting:** With advancing trusted clocks, ordinary and revive candidates reach their decision conditions. A paused clock can retain them until settlement. The deferred-only postgame case remains open.
- **Match changes:** The outgoing match is settled before tracker reset. My deferred-death reproduction retained the outgoing match key, appeared once, and did not increment the incoming match's kills. A second `finish()` produced no duplicate.
- **Late joins:** A game first tracked after the floor retains incomplete kill coverage. The unconditional early-onset rejection did not restore completeness improperly.

### Measured assignment overhead

I instrumented `_assign` during the ten cached replays.

| Waiting candidates | Calls |
|---|---:|
| 0 | 17,472 |
| 1 | 1,031 |
| 2 | 91 |
| 3 | 112 |

The first call took approximately 452 ms, including the deferred SciPy import. All subsequent calls combined took approximately 31 ms in this run.

I found no evidence of a recurring assignment-cost problem at these observed queue sizes. An empty-queue return before the import would avoid paying that startup cost on an empty frame. These measurements do not establish worst-case latency or live throughput.

## Measurement verification

I independently replayed all ten cached games and rescored the six compact-feed games from their saved crops.

| Broadcast | Matched | Extra | Missed | Net kill error |
|---|---:|---:|---:|---:|
| Finals | 218/219 | 0 | 1 | 1 |
| Week 40 | 169/172 | 0 | 3 | 3 |
| Week 52 | 176/178 | 1 | 2 | 1 |

The six compact-feed kill score objects matched the saved `feedscore2` results.

| Check | Reproduced result |
|---|---|
| Week-52 next-highest classifier tally | 370/2,178 = 16.99% |
| Highest other-game classifier tally | 415/1,679 = 24.72% |
| Archived matches | 548 |
| Earliest API death | 36 s |
| Matches with a death by 60 s | 17 |
| Scanned games relying on D38 | 4, all held |
| Week-52 residual API misses | 867 and 1276 |
| Week-52 extra | 880 |

**Tests:** 226 focused tests passed. Three temporary-directory-dependent tests were excluded to preserve the read-only constraint. `git diff --check` passed.

D40b's aggregate measurements are supported. The remaining correctness issues prevent approval, particularly the capacity-unit handling, premature witness decisions and match-end settlement.

do not sign off