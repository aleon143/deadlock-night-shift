# Week 52 — Round 4 review

Reviewed `8d69528..97f97c3` on `research/live-intelligence`, read-only. I modified no files. All paths below are relative to `live-intelligence/`.

**The aggregate scores reproduce. The explanation for the lost week-52 pairing is incorrect, and several correctness problems remain in witness allocation, settlement and live publication.** The real serving bus rejects the new `finished` phase.

## Round-3 findings

| # | Verdict | Evidence |
|---|---|---|
| 1 | **Partly** | All three original compact-line variants now count only the ordinary death. The engine preserves fresh versus inferred capacity during consumption. `take_feed_witness` still bypasses the exclusion, and inferred timestamps remain indistinguishable from observations in stored evidence. See G. |
| 2 | **Partly** | All three original reproductions pass, including the 380/390 deadline and 300/311 collision. Ordinary-first allocation still loses avoidable assignments, and the assumed two-second portrait confirmation lag is not enforced. See B–C. |
| 3 | **Partly** | Both original unread-portrait intervals produce zero false kills. Replacing those unread frames with a short HUD disappearance still produces the false kill at 37. See D. |
| 4 | **Resolved** | The 29/31-line stream and 31-only stream produce the same count. The engine excludes early lines from both confirmed and pending eligibility. |
| 5 | **Partly** | Both original result reproductions now settle before `match_end` at 301 or 303. An earlier final clock can still leave an eligible death outside the result totals. See E. |
| 6 | **Partly** | The 300→299 EOF case now settles on an unclocked tick. The no-feed 36→35 confirmation also defers correctly. A subsequent reversal can still expose a future kill in published state, and a clock-reset match transition can carry a future-dated outgoing event. See H. |
| 7 | **Partly** | The evaluation EOF tick has one kill in state and features, while the preceding tick retains zero. The in-memory store rebuild preserves an ended recording. Real bus publication fails, and completion markers survive situations where the recording continues. See A and F. |
| 8 | **Partly** | Complete-reader tests reject both whole-mask 15 × 11 rectangles. The 45/50/65 px partial occlusions still classify as kills. The narrower measurement claim is supported. |
| 9 | **Resolved** | The original invalid slots, unhashable account IDs, boolean times and fractional times are rejected. All 548 archived payloads pass the new domain check. A separate malformed-payload handling problem remains in J. |
| 10 | **Resolved** | The corrected 1276 explanation agrees with API slot 3, hero 77, and crops 8004/8009. The revised five-case grouping and finals dates address the original finding. The newly introduced 961 explanation is independently wrong. See B. |
| 11 | **Partly** | The regressions now exercise `run_engine`, `Pipeline.run` and actual deferral. The publishing test substitutes a permissive bus, concealing a production failure. See A. |

## Earlier outstanding findings

| Round | Finding | Verdict | Evidence |
|---|---|---|---|
| 1 | #2 — Revive witness priority | **Partly** | Original 300/302 case passes. Delayed confirmation still defeats the reservation. |
| 1 | #7 — Misread hold | **Partly** | Initial alive state and countdown detection work. Short HUD loss still joins separate alive runs. |
| 1 | #9 — Occluded objectives | **Partly** | Empty wide and entirely solid panels are rejected. Partially obscured FRIENDLY still supplies affirmative kill evidence. |
| 1 | #10 — Missing roster data | **Resolved** | Empty, short, duplicated and invalid-slot roster regressions pass. |
| 1 | #11 — Classifier and residual documentation | **Partly** | The engine classifier percentages reproduce. The new explanation for the 961 residual does not. |
| 1 | #12 — Isolated regression coverage | **Resolved** | The full-length low-confidence ID test and complete synthetic compact-reader tests now exercise the intended rules. |
| 2 | A — Revive takes ordinary witness | **Partly** | The 309 and 311 examples pass. A 314 onset confirmed at 317 still loses its eligible line. |
| 2 | D — Stray alive reading | **Partly** | Isolated and unread-portrait cases pass. HUD disappearance remains a release path. |
| 2 | E — EOF and future settlement | **Partly** | Both original EOF deaths are recovered. Result, publication and continuation defects remain. |
| 2 | F — Solid overlay | **Partly** | Whole-mask rectangles are rejected, with partial occlusion explicitly documented and reproducible. |
| 2 | G — Duplicate roster rows | **Resolved** | Duplicate slots and accounts and invalid slot domains are rejected. |
| 2 | H — Classifier and residual documentation | **Partly** | The 17.0% and 24.7% engine tallies and corrected 1276 explanation hold. The 961 attribution needs correction. |

## P1 — Incorrect results or broken operation

### A. The actual serving bus rejects every finished recording

`src/dlns_live/serve/bus.py:23,53–55`  
`src/dlns_live/pipeline.py:445–466`  
`tests/test_week52_r3.py:276–292`

`finished` was added to the contract and overlay but omitted from `StateBus.PHASES`.

I replaced the regression's fake bus with `StateBus()` and ran `pipeline_with(eof_stream())`.

```text
SchemaError: unknown phase 'finished'
bus.latest().phase           = in_game
bus.latest() sapphire kills  = 0
stored deaths                = 1
store.finished("src")        = True
```

A normal recording end with serving enabled raises an exception. The subscribers retain the previous snapshot, despite settlement already having been stored.

**Smallest fix:** Add `finished` to the service validator. Exercise `Pipeline.run` against the real bus and assert the final phase, settled totals, recent kill and absent probability.

### B. The two-stage assignment loses supported deaths, and the 961 explanation is wrong

`src/dlns_live/engine/engine.py:916–934,961–973`  
`src/dlns_live/vision/killfeed.py:623–649`  
`docs/reports/week52-misses-by-eye.md:141–149`  
`docs/backlog.md:25–27`  
`docs/review-log.md:303`

Two separate problems affect the interpretation of this change.

**Avoidable starvation.** I reproduced a revive at 300, ordinary death at 303, and distinct three-frame lines beginning at 302 and 304.

```python
s = two_lines(
    revive_stream([(2, 300)], ordinary=[(4, 303)]),
    302, 304,
)
```

Both lines are confirmed when the ordinary death commits at 305.

| Assignment | Ordinary | Revive | Count |
|---|---:|---:|---:|
| Current | 302 | None | 1 |
| Equally close ordinary assignment | 304 | 302 | 2 |

The ordinary death is one second from either line. The revive can use only 302. The first solver has no information about that constraint, so its tie-breaking discards a valid independent witness.

**The real week-52 regression.** I inspected the saved crops, API records, cached observations and tracker state for 100521177.

| API time | API slot | Broadcast victim | Observed feed evidence |
|---|---:|---|---|
| 947 | 5 | FEAKY MLC GOOBER | Video 7575, kill line beginning at game 948 |
| 958 | 6 | DMB | Video 7682–7689, amber-victim kill readings |
| 961 | 3 | BRAEDEN | Video 7686–7689, distinct amber-victim kill line beginning at 963 |

The crop at **7687** clearly shows LEFAA killing DMB and LEAGUE killing BRAEDEN on separate lines. The cached reader identifies both as kills.

The tracker appends the DMB reading at game time 958 to the existing event that began at 948. Its previous kill reading was at 955. The three-second tracker TTL, similar first-panel widths and the intervening paused clock permit this merge.

The actual engine assignments are:

| Portrait | `8d69528` witness | `97f97c3` witness |
|---|---:|---:|
| Left 2 at 948, revive candidate | 948 | None |
| Left 4 at 958 | 958, inferred | 948 |
| Left 3 at 962 | 963 | 963 |

The identity-free scorer pairs the current 948 event with API 947, then pairs 962 with API 958, leaving 961 unmatched. The API 961 victim's line **was read and used**.

I also ran an in-memory diagnostic replay separating just the incorrectly merged 948/958 event. That restored **73/74** for this game, with the extra count remaining zero, while preserving D40c's prohibition on sharing a line between a revive and an ordinary death.

**Smallest fix:** Preserve ordinary coverage first, then maximize independent revive assignments before breaking timing ties. Separately, distinguish replacement compact lines across a disappearance or pause using the available panel geometry and observation history. Add a regression from this sequence and correct the report, backlog and review log.

The decision to prohibit a shared revive witness is sound. Losing this pairing is avoidable. The diagnostic replay establishes the cause in this game only.

### C. Pending portraits still lose witnesses before they can confirm

`src/dlns_live/engine/engine.py:100–106,728–733,1000–1035`

Two reproductions with a previously witnessed death establishing feed reliability:

| Stream | Observed result |
|---|---|
| Ordinary deaths 300 and 301, distinct lines 288 and 300 | First death consumes 300 at 301. Second death is rejected at 312. |
| Revive 300, line 302, ordinary onset 314, portrait unread at 315–316 | Revive consumes 302 at 316. Ordinary death confirms at 317 and is rejected at 325. |

In the first case, the second portrait has already supplied its first dead reading. Waiting one frame would allow 288 and 300 to witness both ordinary deaths.

In the second, `PORTRAIT_CONFIRM_LAG_S = 2` is an assumption the debounce implementation does not enforce. Missing readings can extend confirmation beyond two seconds without breaking the pending dead run.

**Smallest fix:** Include eligible provisional portrait runs in reservation decisions. Align their expiration with an explicit debounce bound. Apply this to ordinary commitments as well as revive commitments.

### D. Short HUD loss still releases the misread hold

`src/dlns_live/engine/engine.py:728–745,1195–1205`

I repeated the round-3 hold reproduction with alive readings at 31, 32 and 36. Instead of setting the portrait probability to `None` at 33–35, I supplied observations with `in_game=False`.

The engine produced a **confirmed false kill at 37**, decided at 38.

The no-HUD branch returns before the new unread-portrait reset. The gap is shorter than the full coverage-break threshold.

**Smallest fix:** Reset the consecutive-alive counters on missing HUD observations and other interruptions of eligible portrait readings. Preserve the underlying hold and countdown detection.

### E. Result settlement can omit a death already dated before the final clock

`src/dlns_live/engine/engine.py:1045–1059,1143–1167,1199–1203`

I added a confirmed amber-victim line at 295 to the round-3 deferred reproduction, then supplied two agreeing postgame readings with final clock 299.

```text
Deferred portrait onset          300
Selected witness                 295
Confirmed match_end              299
match_end engine sapphire kills    0
Death emitted by finish()        295
Final engine sapphire kills        1
```

Settlement compares `first_t` with the final clock. `_emit_death` subsequently uses the earlier witness date. Consequently, the engine withholds a death that its own dating rule places before the result.

Without an earlier witness, I also reproduced a confirmed result at 299 followed by a counted death at 300. A later HUD-loss settlement can release it against the previous live clock.

**Smallest fix:** Compute the effective death date once and use it consistently for settlement and emission. Resolve conflicts beyond a confirmed result explicitly as uncertain evidence, preserving the result's finalized totals.

### F. Recording completion survives continuation and `--fresh`

`src/dlns_live/db/store.py:171–183`  
`src/dlns_live/pipeline.py:145–148,425–454`  
`src/dlns_live/run.py:206–212,249–272`

`finished()` checks only marker existence. The stored completion timestamp is ignored. `--fresh` deletes observations and derived rows but leaves the marker.

I split a recording containing a revive at 300, line at 302 and ordinary death at 311 immediately after 309.

| Processing | Counted subjects |
|---|---|
| End first segment, resume, process remaining frames | Left 2 and left 4 |
| Rebuild those same stored observations | Left 4 only |

With an established reliable feed, the count remained the same but the counted player changed from left 2 to left 4.

I also reproduced the CLI's fresh cleanup in memory, interrupted the replacement run at 310 frames, and called `resume()`. The old completion marker caused a previously pending death to be settled and the interrupted run to report `finished`.

This matters for `--duration`, which ends the ffmpeg iterator normally even when more of the file is available.

**Smallest fix:** Distinguish genuine recording completion from a bounded segment or cancellation. Remove completion metadata on fresh replacement. When continuing a completed source, reconstruct the unfinalized engine before accepting further observations. Test segmented versus uninterrupted replay for identical event evidence.

## P2 — Evidence and lifecycle consistency

### G. The witness helper bypasses unit exclusion, and inferred units lose their provenance

`src/dlns_live/engine/extras.py:250–274,300–311,328–338`  
`src/dlns_live/engine/engine.py:878–891,976–980`

The primary assignment path handles fresh-unit consumption correctly in the original reproductions. The older helper maintains separate eligibility logic.

With a compact line from 302 through 309 already consumed by a revive:

```text
feed_units("amber", 311, -12, 10)         []
take_feed_witness("amber", 311, -12, 10)  311
```

Conversely, `take_feed_witness(..., fresh_only=True)` consumes a fresh unit without marking `revive_used`, leaving inferred ordinary capacity available. I found no current engine caller of this helper, limiting its immediate reach.

There is a separate active evidence problem. Inferred units return the portrait time, which is stored as `feed_witness_game_time_s`. The new regression explicitly expects a witness at 300 for a line first observed at 305.

I measured 15 inferred-unit uses in the ten replays, including the week-52 extra at 880 from a line beginning at 876.

**Smallest fix:** Remove the unused helper or route it through the same eligibility and consumption implementation. Preserve observed line start, unit kind and effective death date separately in evidence.

### H. Future deaths remain visible in snapshots and clock-reset transitions

`src/dlns_live/engine/engine.py:319–328,1171–1181,1237,1515,1525–1559`

With no feed, I supplied two accepted dead readings at 36 followed by an accepted clock of 35.

| Published field at 35 | Value |
|---|---:|
| Sapphire kills | 1 |
| Sapphire kills in features | 0 |
| Recent kill date | 36 |

The feature calculation excludes future deaths, but `_state` publishes cumulative totals and recent events without the equivalent guard.

Separately, the deferred reproduction followed by an unidentified backward clock track lasting 150 seconds produced a new-match tick at 150 containing the outgoing death dated 300. The event retained its correct outgoing match key and did not increment the incoming match's kills.

**Smallest fix:** Apply the same clock cutoff to published kill totals and recent events. Deliver outgoing settlement separately from an incoming match's clocked tick.

### I. Advancing clocks do not guarantee bounded resolution

`src/dlns_live/engine/engine.py:1265–1267,1289–1316`

A watched-feed death at 300 confirmed at 301. I then supplied observations through 419 with readable, advancing clocks and unavailable bar factions.

At 419:

```text
clock.status           live
clock.game_time_s      419
awaiting witnesses       1
```

The engine updates `_last_live` but skips `_update_deaths` and therefore skips `_resolve_witnesses`. The nominal 11/13-second bounds never run. A persistent missing clock with the HUD present also leaves the queue pending.

On a short side-evidence failure at EOF, I additionally reproduced a final live tick with `features=None` followed by a finished tick reporting numeric kills, despite no recovery of side evidence.

**Smallest fix:** Separate expiration of already-attributed pending candidates from admission of new side-dependent observations. Settle on prolonged loss of usable evidence and preserve feature-availability guards at EOF.

### J. Malformed payloads can still interrupt D38 checking or leave stale results

`src/dlns_live/eval/no_early_death.py:35–39,86–103`

The new slot and account checks work. However, a loader returning `None` or `[]` still raises `AttributeError` before reaching the validation error handler.

I also checked a valid held payload followed by `{}` for the same match. The second invocation reported `unusable`, while the stored evaluation retained:

```text
scope          src#112691800
metric         violated
value          0.0
```

A consumer reading the evaluation table can still see the old successful verification.

**Smallest fix:** Validate the payload object before `.get`, distinguish unusable decoded archive content from valid rosters, and invalidate or explicitly version earlier results when a recheck cannot verify them.

## P3 — Regression coverage

`tests/test_week52_r3.py:243–257,276–308`

The new tests improve integration coverage. The remaining gaps are the permissive bus substitute, allowing `None` for a feature that the healthy EOF fixture actually produces as `1.0`, and testing only a completed replay without subsequent continuation.

Add regressions for the real bus, an interrupted replacement source, extending a bounded recording, and the result-clock conflict in E. Assert the precise expected feature value for the healthy EOF fixture.

## Measurement verification

I independently replayed all ten cached games. Every score object matched `data/eval/k11_r3.jsonl`.

| Broadcast | Matched | Extra | Missed | Net kill error |
|---|---:|---:|---:|---:|
| Finals | 218/219 | 0 | 1 | 1 |
| Week 40 | 169/172 | 0 | 3 | 3 |
| Week 52 | 175/178 | 1 | 3 | 2 |

The week-52 residual API times are 867, 961 and 1276. The extra is at 880.

I also independently rescored all six compact-feed games from their saved crops. Each score object matched the corresponding `feedscore2` file.

| Check | Reproduced result |
|---|---:|
| Opposing panels examined | 4,424 |
| Accepted opposing panels | 4,170 |
| Accepted blank panels | 1,752 |
| Accepted panels containing a solid 15 × 11 region | 7 |
| Whole-mask solid panels rejected | 0 |
| Maximum measured fill | 0.77083 |
| Week-52 next-highest engine classifier tally | 370/2,178 = 16.99% |
| Highest other-game classifier tally | 415/1,679 = 24.72% |
| Archived payloads passing roster validation | 548 |
| Earliest API death | 36 s |
| Matches with a death by 60 s | 17 |

The solid-panel measurements support the narrow whole-mask rule. Partial occlusion remains a documented limitation. These fitted measurements establish neither generalization nor live throughput.

**Tests:** 292 focused tests passed. Four temporary-directory-dependent tests were excluded to maintain read-only operation. I reproduced the evaluation EOF path with an in-memory observation source and exercised pipeline settlement with an in-memory SQLite store. `git diff --check` reports five trailing-whitespace locations in the newly committed round-3 review document.

D40c's aggregate measurements are supported. The real service failure, attribution regression, premature decisions and inconsistent settlement prevent approval.

do not sign off