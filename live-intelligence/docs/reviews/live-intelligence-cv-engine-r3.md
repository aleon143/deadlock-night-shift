**0 P0 · 7 P1 · 12 P2 — 5 VERIFIED FIXED, 14 PARTIALLY FIXED, 0 NOT FIXED.**

| R2 | Severity | Verdict | Evidence |
|---:|:---:|---|---|
| 1 | P0 | PARTIALLY FIXED | `engine/engine.py:274–292,685–705` preserves both original NA matches, but rerun frames still produce predictions. The EU recording creates a third match and four confirmed deaths. |
| 2 | P0 | VERIFIED FIXED | `run.py:37–71,177–193`, `pipeline.py:72–74`. Session, fingerprint and live-reuse reproductions passed. D18 accurately discloses the sampling limitation. |
| 3 | P1 | PARTIALLY FIXED | `engine/engine.py:275–292`. The original uninterrupted highlight is held immediately. A HUD gap clears the hold without current-game evidence. |
| 4 | P1 | PARTIALLY FIXED | `engine/engine.py:284–313,335–339`, `pipeline.py:232–238`. Back-dating is gone. Missing ID readings still permit multiple next-game frames to enter the preceding match. |
| 5 | P1 | VERIFIED FIXED | `engine/engine.py:471–477`. The boundary-correction regression passes with the new ID scheme. Existing ordinal-based corrections have a separate migration problem. |
| 6 | P1 | PARTIALLY FIXED | `engine/engine.py:767–785`, `engine/filters.py:39–55`. Both original reproductions pass. The revised band still accepts materially impossible early-game totals at full confidence. |
| 7 | P1 | PARTIALLY FIXED | `engine/engine.py:357–377,448–453`, `pipeline.py:240–256`. The tested contradictory frame is rejected. Structure updates can restore its features, and initial contradictory names can survive. |
| 8 | P1 | PARTIALLY FIXED | `engine/engine.py:496–535,808–819`. All three long-dropout regressions pass. Initial missing coverage and alive counts across cuts remain incorrect. |
| 9 | P1 | VERIFIED FIXED | `video/source.py:178–197`. Mocked failure before the first frame and after a successful frame both raise `SourceError`. |
| 10 | P1 | PARTIALLY FIXED | `tools/scan.py:77–92`. A decoder exception preserves the old observations. A successful zero-frame decode still publishes an empty replacement. |
| 11 | P2 | PARTIALLY FIXED | `engine/engine.py:389–397,521–529,569–575`. The original gap counts once. An earlier mapping flip still prevents rolling recovery indefinitely. |
| 12 | P2 | VERIFIED FIXED | `engine/engine.py:496–504,533–565`. The delayed-portrait forward-cut regression emits an uncertain death. |
| 13 | P2 | PARTIALLY FIXED | `pipeline.py:102–125,225–226`. Database rollback passes. Retrying the failed rebuild on the same pipeline corrupts the reconstruction. |
| 14 | P2 | PARTIALLY FIXED | `pipeline.py:359–371,413–420`, `video/source.py:199–200`. Cooperative cancellation works. A blocked device read survives the join, and pipeline exceptions can postpone cleanup. |
| 15 | P2 | PARTIALLY FIXED | `video/source.py:100–103,125–153`. Ordinary URLs are redacted. Truncation can expose signed query parameters, and individual diagnostic reads remain unbounded. |
| 16 | P2 | VERIFIED FIXED | `tools/labels.py:116–143`. Two complete common snapshots are required per screen. Incomplete, unseen-slot and tie regressions passed. |
| 17 | P2 | PARTIALLY FIXED | `eval/cv_eval.py:194–210`. Both original reproductions pass. The coverage denominator still includes portraits rejected by the engine. |
| 18 | P2 | PARTIALLY FIXED | `tools/scan.py:61–70,88–92`, `tools/enrich.py:24–42`. Local-file binding and input stamps work. URL inputs and legacy strips bypass recording provenance. |
| 19 | P2 | PARTIALLY FIXED | `tools/scanio.py:24–33`, `tools/enrich.py:24`, `tools/eval_minimap.py:81–89,317–319`, `tools/train_glyph.py:541,585–598`. The original enrichment and temporary-path checks work. Other in-scope command-line writers bypass D21. |

Reviewed fix commit `78ad0c7` and documentation commit `6ede4f3`. Source references below are relative to `live-intelligence/src/dlns_live/`.

**Verification:** 104 selected pytest cases passed, plus 19 pipeline and storage tests executed with in-memory SQLite. I replayed all four cached scan directories, covering the five reported games, and ran additional synthetic and mocked-I/O reproductions. The sandbox prevented `uv` from acquiring its lock, so I used the existing `.venv/bin/python -B` directly. No files were written. I did not access the dashboard registry or API archive outside the isolated project.

## P1 — High

### 1. HUD gaps release rerun quarantine and publish live probabilities

**`engine/engine.py:274–286,675–682,696–699`; `pipeline.py:196–215`**

The break handler clears `_hold` before checking whether the new frame has an ID. A missing ID immediately returns from `_read_identity`, leaving the rerun eligible for normal processing.

**Reproduced on the actual NA recording**, feeding A1, A2 and A3 through one pipeline with the synthetic registry containing the two correct IDs.

| Game 112714806 | Before A3 | After A3 |
|---|---:|---:|
| First video second | 3,880 | 3,880 |
| Last video second | 5,769 | 9,169 |
| Deaths | 54 | 54 |
| Additional live predictions | — | 9 |
| Unobserved seconds | 164 | 3,853 |

The nine predictions occurred at video seconds **8915–8919 and 9166–9169**, with game clocks 295–298 and 586–589. The latter interval also emitted an uncertain clock discontinuity.

`docs/reports/cv-eval.md:75–79` incorrectly describes these as frozen-clock frames at the beginning of the rerun and says no events or state changes occurred. `docs/decisions.md:27` and `docs/review-log.md:47` overstate hold persistence.

**Smallest fix:** Preserve replay quarantine across HUD gaps and absent readings. Reset candidate votes separately. Require positive evidence of a different game or a valid return to the current game before resuming updates. Add the complete cached replay with assertions on predictions, events and match metadata.

### 2. Near-miss IDs still create phantom matches

**`engine/engine.py:284–305,315–346,686–705`**

`_misread_of` runs after `_last_read` has been replaced and the erroneous ID has entered `_id_votes`. Consequently, a near miss can suppress same-game rerun recognition or independently win a vote.

**Reproduced on the held-out EU recording:**

- The rerun repeatedly reads `109130915`.
- At video second 8140 the reader returns `10913095`, one dropped digit.
- At 8144 the clock reset starts an unidentified match.
- That segment subsequently emits four **confirmed** deaths, confirmed at video seconds 9739, 10055, 10057 and 10059.

Separately, replaying the NA scans without a registry, as supported by `eval/cv_eval.py:26–29`, creates match `12714806` at video second 8850. Eight of the last twelve eligible votes have that erroneous value.

A synthetic sequence of ten A readings followed by repeated `12691800` readings also starts a new match.

This contradicts D22 at `docs/decisions.md:29`. Near misses are common in the real scans.

**Smallest fix:** Classify near misses before updating the effective last identity and voting history. Suppress near misses of finished IDs during replay as well. Use recent credible identity evidence for reset recognition. Add both recorded sequences.

### 3. Missing static readings let the next game contaminate the previous one

**`engine/engine.py:279–313`; `pipeline.py:232–238`; `tools/labels.py:48–62`**

The documented one-frame exposure in `docs/review-log.md:48` is not bounded to one frame. The second vote might arrive much later.

**Reproduced** with A at video seconds 0–9, B at 10–21, a continuing clock, matching bar colours, B readable at 10, missing readings at 11–14, then sustained B.

| Result | Observed |
|---|---|
| B frames assigned to A | 10–14 |
| Death recorded under A | Confirmed at game second 10 |
| B frames returned by `match_frames(rows, A)` | 10–14 |

With a break before B at video second 100 and its first five IDs unreadable, seconds 100–104 also enter A.

Unreadable IDs are routine in the supplied footage. The continuing-clock case is especially relevant to edited broadcasts, highlights and partial recordings.

**Smallest fix:** Hold provisional frames from the first credible competing ID until resolved, including intervening missing readings. After a substantial break, defer attribution until identity or credible continuity is established. Apply the same decision to labels.

### 4. Structure detection bypasses the contradictory-side prediction gate

**`pipeline.py:162–163,196–215,240–256`; `engine/engine.py:752–762`**

The engine deliberately returns `features=None` while rejecting a contradictory frame. `_structures()` subsequently recreates the features whenever it receives a destruction.

**Reproduced** with 30 agreeing frames, a reversed-bar frame at 30, and a mocked structure tracker returning `[("amber:walker:0", 30.0)]`.

The resulting snapshot contained:

```json
{
  "health": {"status": "live"},
  "win_probability": {"amber": 0.4, "sapphire": 0.6}
}
```

The engine still had `_reconfirm == 2`. The probability came from the test model, demonstrating that the production prediction path was reached.

This requires a structure confirmation coinciding with a side contradiction or recovery frame. It is realistic when minimap processing is enabled.

**Smallest fix:** Preserve the engine’s feature eligibility when refreshing structure features. Gate structure attribution where it depends on the rejected mapping. Add a pipeline-level regression with a mocked tracker.

### 5. Two command-line tools can still write outside the isolated project

**`tools/eval_minimap.py:81–89,95–116,317–319`; `tools/train_glyph.py:541,585–598`**

The in-scope tool entry points still accept raw output paths. This violates D21 at `docs/decisions.md:28` independently of the underlying vision implementations.

**Reproduced** by mocking evaluation and filesystem writes, then invoking the equivalent of:

```sh
python -m dlns_live.tools.eval_minimap eval \
  --crops example --clock example --match 1 --json ../data/example.json
```

The resulting call was `Path('../data/example.json').write_text(...)`. The glyph collection command likewise allows an absolute `--out` to replace the intended base directory.

These are ordinary operator-supplied paths. No symlink or hostile input is necessary.

**Smallest fix:** Apply `writable_path` to every resolved output destination before creating directories or writing, including model, JSON and crop destinations. Add CLI-level refusal tests.

### 6. Scan binding can still mix recordings and certify the wrong portraits

**`tools/scan.py:59–70,88–112`; `tools/enrich.py:28–42`; `tools/train_dead.py:59–64`**

Two realistic paths remain.

1. A URL is not a local file, so `fingerprint=None` bypasses `bind_source`, even if the output folder already belongs to another recording.
2. A legacy folder can be replaced and bound to a different recording without replacing or invalidating its existing strips.

**Reproduced with mocked I/O:** A URL scan targeting an existing bound folder merged one old row and one new row without calling `bind_source`. A legacy `--replace` without `--strips` installed the new fingerprint and observations while leaving old JPEGs available to enrichment.

All four supplied scan directories lack `source.json`, making legacy handling directly relevant to this checkout.

**Smallest fix:** Refuse unidentifiable sources in existing caches or require explicit recording identity. When initializing a legacy folder, invalidate or segregate all existing strips before accepting new observations. Publish sidecar images consistently with their recording.

### 7. Voiding a confirmed match end leaves the stored winner intact

**`engine/engine.py:619–649`; `pipeline.py:190–195`; `db/store.py:278–290,358–369`**

The winner is assigned before `_emit` applies a void. `clear_derived()` also leaves broadcast outcomes behind.

**Reproduced** with ten live observations, two agreeing Amber-winning scoreboard readings, a `void_event` correction naming the resulting match end, and a fresh pipeline rebuild.

| Rebuilt value | Result |
|---|---|
| `match_end.status` | `voided` |
| `engine.match.winner` | `amber` |
| `outcomes` | `(112691800, amber, 10, broadcast)` |

The correction succeeds in the event table while the stored outcome continues to assert the rejected result.

**Smallest fix:** Apply the winner only after checking the emitted event’s status. Reconcile source-derived broadcast outcomes transactionally during rebuild, preserving API/manual outcomes and valid evidence from other sources.

## P2 — Medium

### 8. Early contradictory team names can survive mapping confirmation

**`engine/engine.py:363–377,398–442,490–491`**

Before `amber_screen` is established, any complementary colour pair contributes names.

**Reproduced:** One initial Sapphire-left frame carrying reversed names, followed by 30 Amber-left frames with readable match ID but missing names, then a left-side death. The engine reported `side_status="conflict"` yet emitted the death as `confirmed`, affected team `cloud9` instead of `new-legacy`.

This requires an initial bad mapping followed by unsuccessful name OCR, a narrower case than the original regression.

**Smallest fix:** Associate candidate names with the faction mapping that produced them, discard inconsistent startup votes, and withhold disputed team attribution while the registry conflict remains.

### 9. The soul band accepts impossible small totals at full confidence

**`engine/engine.py:37–42,774–785,797–806`; `docs/decisions.md:30`**

With six boxes reading 800 each, I repeated the original test with additional totals.

| Displayed total | Accepted | Confidence |
|---:|:---:|---:|
| 2k | Yes | 1.0 |
| 4k | Yes | 1.0 |
| 6k | Yes | 1.0 |
| 9k | No | 0.0 |

The empirical justification for a tolerance is supported. I counted 8,313 complete **team-side observations**, including 2,072 with the total 1–2k below the box sum. That aggregate does not establish that the same absolute margins are appropriate at 4.8k.

This is a synthetic early-game boundary case. I found no corresponding large accepted jump in the cached opening sequences.

**Smallest fix:** Cap the empirical allowance relative to the box sum, or calibrate it by total range. Reduce confidence or withhold totals outside physically plausible early-game bounds.

### 10. Coverage still invents initial zero kills and carries alive counts across cuts

**`engine/engine.py:496–535,808–819,837–855`**

Two residual cases:

- With no portraits from clock zero, kill features are `0.0` on accepted seconds 2–12. They become unknown at 13.
- After eight valid frames followed by a cut to clock 600 and six missing-portrait frames, Amber remains six alive at accepted clocks 604 and 605. The first returning dead reading also reports six.

`_coverage_break` resets the debounce runs but retains the old accepted states and slot timestamps. The original delayed-death uncertainty fix works.

**Smallest fix:** Distinguish never-established coverage from a short dropout. Invalidate alive eligibility per slot on a discontinuity until fresh evidence establishes its state, while retaining historical state separately for uncertain-event detection.

### 11. Very early side flips permanently disable recent kills

**`engine/engine.py:389–397,521–529,837–839`; `tests/test_engine_review_r2.py:201–205`**

The mapping reset sets `_window_gap_t=None`. The next portrait update restores it only if the game clock is already beyond twelve seconds or another gap occurs.

**Reproduced:** Four Amber-left frames beginning at clock zero, then 195 Sapphire-left frames with static OCR disabled. At the end `_window_gap_t` was still `None` and `amber_kills_180s` remained unknown.

The regression starts at clock five, allowing the reset to cross the threshold and masking the defect.

**Smallest fix:** Start the rolling recovery interval explicitly on the first usable coverage after a mapping change regardless of game time.

### 12. Same-span renaming can duplicate starts and shrink a stored match

**`db/store.py:177–209`; `pipeline.py:258–278`**

Checking whether the provisional start lies inside the destination span does not establish that the two passes cover the same segment.

**Reproduced:** Process seconds 100–119 into one store, then use a second pipeline for the same source and process only seconds 108–113.

| Stored value | After second pass |
|---|---|
| Observation count | 20 |
| Match span | 108–113 |
| Match starts | 100 and 108 |

The normal CLI resume path rebuilds first, limiting exposure to direct pipeline reuse and partial reprocessing.

**Smallest fix:** Refuse overlapping partial renames unless the operation explicitly reconciles the complete segment. At minimum, require identical segment starts and preserve the full existing span.

### 13. A retry after failed resume reuses partially rebuilt engine state

**`pipeline.py:102–125`**

The SQLite rollback is correct. The engine, frame counter, stored-match reference and other in-memory state survive the failure.

**Reproduced:** Store ten frames, fail prediction at clock six, restore the working model, then call `resume()` again on the same pipeline.

| Value | Expected | Actual |
|---|---:|---:|
| `_n` | 10 | 16 |
| Match starts | 1 | 0 |
| Snapshots | 8 | 7 |
| Predictions | 8 | 7 |

The CLI normally exits after such an exception, so this primarily affects programmatic recovery.

**Smallest fix:** Initialize all replay-dependent state afresh for every resume, or construct temporary reconstruction state and install it only after successful commit.

### 14. Existing void corrections silently stop working after the event-ID change

**`engine/engine.py:141–143,471–477`; `db/store.py:351–369`; `docs/decisions.md:24`**

The new scheme is stable for the tested boundary correction. I found no credible millisecond collision at the supported sampling rates. The upgrade itself changes every pre-D17 event ID.

**Reproduced:** The original round-2 death ID `dc188f841ed078d0` corresponds to `test@104000|death|slot:left:0|1`. Rebuilding the corrected stream with that active void now produces `c3ea74d32f62046e`, `confirmed`, at video second 110.

I also reproduced a stored ordinal-based void becoming a confirmed death through `Pipeline.resume()`.

This affects existing corrected databases retained across the upgrade.

**Smallest fix:** Before deleting old events, migrate active void references using the stored source, type, subject and evidence timestamp. Reject ambiguous or unmatched migrations explicitly.

### 15. Device cancellation cannot interrupt a blocked read

**`video/source.py:178–200`; `pipeline.py:359–371,413–420`**

`DeviceSource.cancel()` only sets a flag. The capture handle is local to the producer, which cannot observe the flag until `read()` returns.

**Reproduced:** A mocked capture delivered one frame and blocked on its next read. Closing `_latest_only` waited 3.01 seconds and returned with `cap.release()` still uncalled. Release occurred only after independently unblocking the read.

The corresponding blocked-FFmpeg mock was killed and waited successfully. A separate `Pipeline.run()` reproduction also showed no cancellation at the point where a processing exception reached the caller.

**Smallest fix:** Explicitly close the frame iterator in `Pipeline.run()` cleanup. For devices, provide a backend-supported interruptible read or bounded capture mechanism and detect unsuccessful joins.

### 16. FFmpeg diagnostic truncation can expose URL credentials

**`video/source.py:100–103,125–153`**

The final text is sliced to 1,500 characters before redaction. A slice beginning inside a URL has no scheme for the regular expression to match. `readline()` also allocates the entire line before retaining its first 500 bytes.

**Reproduced:** A mocked diagnostic containing a signed URL followed by ten 125-character error lines produced an exception containing:

```text
le/file?token=SECRET...
```

Ordinary single-line signed URLs pass the redaction regression. Multi-line decoder failures are realistic. Exceptionally large newline-free diagnostics are a hardening concern.

**Smallest fix:** Redact complete diagnostic records before final truncation. Read stderr in bounded chunks and discard overlong record continuations safely.

### 17. Zero-frame replacements still erase the previous scan

**`tools/scan.py:77–92,95–121`**

A successful decoder exit does not guarantee that any frames were sampled.

**Reproduced:** Mocking an empty, normally terminating source with `--replace --start 99999` reached `write_rows(cache/obs.jsonl, [])`. Seeking past the end of a recording or selecting a zero-length range can produce this condition.

The original `SourceError` case correctly preserves the earlier file.

**Smallest fix:** Require at least one decoded frame before publishing a replacement over a nonempty cache. Leave the prior recording marker and strips unchanged on an empty result.

### 18. Observed recall includes portraits that the engine rejected

**`eval/cv_eval.py:194–210`; `engine/engine.py:752–762`**

The evaluator checks raw portrait presence and accepted clock time. It does not check whether the engine actually accepted portrait evidence for that tick.

**Reproduced:** In the synthetic two-death archive, reverse bar colours at seconds 97–103 around the death at 100. All seven ticks have rejected features and no death-tracker update.

| Metric | Actual |
|---|---:|
| API deaths counted as observed | 2 |
| Correctly attributed detections | 1 |
| Observed recall | 0.5 |

Only the death at 250 had usable surrounding coverage. Under the stated definition, observed recall should be 1.0.

**Smallest fix:** Expose accepted portrait coverage on each tick and derive the observed denominator from that signal. Retain the independent four-second matching tolerance.

### 19. The evaluation report overstates independent identity and side verification

**`eval/cv_eval.py:26–29,94–113,161–175,249–255`; `tools/labels.py:109–115`; `docs/reports/cv-eval.md:54–71`**

The report marks all five sides as right, including equality with the registry. The documented evaluation command supplies no registry. Every corresponding cached evaluation JSON contains `side_status="unverified"` and null team IDs.

Slot matching also restricts candidate players to the faction selected by the engine. This checks consistency within that assignment but cannot independently establish the original faction assignment.

The OCR statement needs its denominator explained. Across A1–A3 I counted 550 static ID observations, 54 without parsed values and **496 parsed values**. Comparing those parsed values against the nominal scan IDs gives 76 discrepancies, including legitimate earlier-game highlight IDs. The reported denominator of 482 is not reproducible from the stated procedure.

**Smallest fix:** Separate registry validation from player/death matching, record the registry comparison in evaluation output, and document the exact observation exclusions for the ID error rate. Qualify the clock discussion to acknowledge OCR failures and the rerun leakage demonstrated above.

## Evaluation and decision-log checks

The cached evaluation JSON supports the five reported death-count rows and the held-out arithmetic of **117/119 = 98.3%**. Replaying the current engine reproduced the reported per-game detected counts, and all 70 reported team-soul snapshot values matched the cached evaluation rows.

| Decision | Assessment |
|---|---|
| D17 | New event IDs survive the tested boundary correction. Legacy void migration is missing. |
| D18 | Verified within the documented sampled-fingerprint limitation. |
| D19 | Verified for recognized pauses and stale clocks. |
| D20 | Contradicted by both recorded broadcasts. |
| D21 | Incomplete across the in-scope command-line tools. |
| D22 | Near misses still affect voting and rerun recognition. |
| D23 | Aggregate frequency supports the stated empirical motivation. Small-total bounds remain insufficiently constrained. |

I could independently verify the stored evaluation results and engine replay, but not the underlying API payloads, registry comparisons or claimed manual image inspections without leaving the requested isolation boundary.

**Final recommendation: do not sign off on the CV engine in its current state.** The original destructive rerun overwrite is fixed, which removes the P0 finding. The remaining recorded-footage failures still produce live predictions and confirmed events during replays. Those are the highest-priority corrections after this final review round.