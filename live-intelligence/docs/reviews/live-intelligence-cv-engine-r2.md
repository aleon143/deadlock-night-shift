**2 P0 · 8 P1 · 9 P2 · 0 P3 — 8 VERIFIED FIXED, 13 PARTIALLY FIXED, 0 NOT FIXED.**

| R1 | Severity | Verdict | Evidence |
|---:|:---:|---|---|
| 1 | P0 | VERIFIED FIXED | `pipeline.py:76–78,245–248` holds the match object. In-memory reproduction retained 30 distinct starts and eight observations per game. |
| 2 | P0 | PARTIALLY FIXED | `run.py:36–60` distinguishes ordinary same-stem files, but session IDs collide within a second and file fingerprints omit the middle. |
| 3 | P1 | PARTIALLY FIXED | `engine/engine.py:657–694` rejected the actual cached 41k error. Impossible totals still pass the bounds, and incomplete boxes bypass the check. |
| 4 | P1 | PARTIALLY FIXED | `engine/engine.py:193–201,248–260,583–586` quarantines two consecutive finished-ID reads. The first read and the actual complete rerun still contaminate state. |
| 5 | P1 | VERIFIED FIXED | `engine/clock.py:87–98` keeps a separate return track. The original sequence returned to live at 103. |
| 6 | P1 | PARTIALLY FIXED | `engine/engine.py:303–381,647–655` suppresses deaths and souls on contradictory frames, but still accepts their team names and can publish probability. |
| 7 | P1 | PARTIALLY FIXED | `engine/engine.py:437–462,696–703,721–739` handles initially dead players and some recovered gaps. The original empty-portrait reproduction still returns zero kills. |
| 8 | P1 | PARTIALLY FIXED | `engine/engine.py:424–431,463–483` stores the first supporting clock and handles the tested cut. A missing portrait on the cut frame defeats uncertainty. |
| 9 | P1 | VERIFIED FIXED | `pipeline.py:191–210` gates prediction by phase and health. In-memory pause and resume returned `None` and then a probability. |
| 10 | P1 | PARTIALLY FIXED | `db/store.py:177–215`, `engine/engine.py:183–188,400–405` fix ordinary late renames. Changed segment boundaries resurrect voided events, and back-dating leaves inconsistent rows. |
| 11 | P1 | PARTIALLY FIXED | `video/source.py:88–130`, `pipeline.py:368–403` propagate nonzero FFmpeg exits and producer exceptions. Device read failures and blocked shutdown remain. |
| 12 | P2 | VERIFIED FIXED | `engine/engine.py:671–673,705–714` deduplicates by game second and scales the interval. Original reproduction returned 4,000 with both pause lengths. |
| 13 | P2 | VERIFIED FIXED | `pipeline.py:268–299` reported ages 1–8 and became stale at six seconds, consistent with contract §4's `> 5 s`. |
| 14 | P2 | VERIFIED FIXED | `pipeline.py:98–110,117` restores `_n`. Eight stored frames resumed at `_n=8`. |
| 15 | P2 | VERIFIED FIXED | `engine/engine.py:167–175,592–600` preserves the accepted tracker. The reset regression passed. |
| 16 | P2 | PARTIALLY FIXED | `tools/labels.py:106–143` correctly rejects absent evidence and exact ties, but twelve readings need not comprise two complete snapshots. |
| 17 | P2 | PARTIALLY FIXED | `tools/train_dead.py:137–142` rejects duplicate match IDs. `tools/labels.py:48–62` still assigns some next-game frames to the previous game. |
| 18 | P2 | PARTIALLY FIXED | `eval/cv_eval.py:55–68,167–192` checks attribution correctly. Observed recall still includes deaths outside the observed interval. |
| 19 | P2 | PARTIALLY FIXED | `tools/scanio.py:30–58` deduplicates timestamps and detects ordinary stale copies. Replacement failures and cache provenance remain unsafe. |
| 20 | P2 | PARTIALLY FIXED | `config.py:13–30` validates several direct destinations. `tools/enrich.py:20–42` bypasses validation entirely. |
| 21 | P2 | VERIFIED FIXED | `run.py:63–81`, `tools/scan.py:48–57` produce actionable errors for unavailable readers, as permitted by R1. |

Reviewed fix commit `1e2c721`. All 89 selected read-only tests passed. I also replayed the three cached scans and ran synthetic reproductions with in-memory SQLite and mocked I/O. No files were written. Source references below are relative to `live-intelligence/src/dlns_live/`.

## P0 — Critical

### 1. The actual game-2 rerun overwrites the original match

**`engine/engine.py:170–171,272–278,592–599`; `db/store.py:177–192`**

A match enters `finished_ids` only when another match starts. A complete rerun of the most recent game therefore reaches the 150-second clock reset. The resulting unidentified match can subsequently attach a finished ID because the `match_id is None` branch lacks the finished-ID guard. `rename_match` then deletes the existing match row.

**Reproduced** by processing the three cached `kSoLtekXbKk` scans in chronological order through one pipeline.

| Stored game 112714806 | Before rerun | After rerun |
|---|---:|---:|
| First video second | 3,850 | 7,266 |
| Match starts | 1 | 2 |
| Death events | 54 | 79 |

The rerun also generated 431 prediction rows. At video second 7,410, an OCR reading of `12714806` broke quarantine and allowed the older winning vote to attach `112714806`.

**Smallest fix:** Prevent any automatic attachment of a finished ID, including to unidentified segments. Recognize same-ID restarts before promoting the replay to a new match. Reject rename collisions instead of deleting the destination. Add the combined cached replay as a regression.

### 2. Source collisions still permit destructive reuse

**`run.py:36–60,166–176,209–225`; `pipeline.py:71`**

Two immediate calls to `source_id_for("device:0")` returned the same ID. The default session component has one-second resolution. Streams differing only in query parameters collide in the same second too.

I also supplied two mocked same-stem files with identical first and last MiB, identical sizes, and different middle bytes. Both produced `file:finals-c42c5dfb0f`.

Explicit live `--source-id` reuse also starts timestamps from zero without restoring or offsetting the previous timeline. Observation upserts can overwrite the earlier capture.

**Smallest fix:** Generate unique session and run IDs, establish a collision-resistant recording identity, and reject live identity reuse unless the previous timeline is resumed safely. Test the default session generator instead of passing distinct explicit sessions.

## P1 — High

### 3. A finished-game highlight can still emit a confirmed death

**`engine/engine.py:193–201,248–260,583–591`; `tests/test_engine_review.py:38–52`**

Quarantine requires two equal reads. A finished-ID frame followed by absent or unreadable IDs continues through the live trackers.

**Reproduced** with A followed by B, then one A reading at game second 10, two frames without static OCR, and further A readings. The first three highlight frames were `in_game`. B received a confirmed death at 10.

The regression explicitly checks replay beginning on the second read, leaving the first-frame failure uncovered.

**Smallest fix:** Suspend updates immediately on a finished-ID reading and retain quarantine through missing readings until credible current-game evidence returns. Keep quarantine votes separate from live identity votes.

### 4. Back-dating changes observation keys without repairing derived state or training labels

**`engine/engine.py:278–287,601–618`; `pipeline.py:174–182`; `db/store.py:194–200`; `tools/labels.py:48–62`**

With A at video seconds 0–9 and B starting at video second 100 with a clock continuing at 10, I obtained:

| Video seconds | Observation key | Snapshot and prediction key |
|---|---|---|
| 100–103 | B | A |

A retained a death from second 100 and a `last_video_time_s` of 103. B's start event was recorded at 104 despite its declared first frame being 100. `match_frames(rows, A)` also returned all four B frames.

Additionally, `min(_id_seen)` can reach behind a genuine match boundary. A single erroneous B vote at 10, followed by A at 11–12 and sustained B from 13, reassigned both genuine A frames to B.

**Smallest fix:** Buffer the prospective segment until confirmation, then replay it from its credible contiguous boundary through fresh trackers. Apply the same finalized segmentation to training and evaluation. Test overlapping clocks and an isolated earlier wrong ID.

### 5. Correcting a later game's start resurrects a voided event

**`engine/engine.py:183–188,226–236,282–286,399–405`**

The segment identifier depends on the first *recognized* frame, which can change under a correction.

**Reproduced** with B actually starting at video second 100, its ID first readable at 104, and a death at 110. Applying `set_match_id` from 100 alongside the existing void produced:

| | Segment | Death ID | Status |
|---|---|---|---|
| Original | `test@104000` | `dc188f841ed078d0` | confirmed |
| Corrected | `test@100000` | `3c4996513e531b7e` | confirmed |

The void references the first ID and silently stops applying.

**Smallest fix:** Preserve a stable segment identity across boundary corrections or migrate corrections using stable event evidence during rebuild. Add this two-game regression to D17's tests.

### 6. The soul cross-check accepts impossible totals

**`engine/engine.py:657–694`; `engine/filters.py:39–53`**

Six boxes showing 800 each permit a displayed total of 4k. Repeated 9k readings nonetheless produced `amber_souls=9000` with confidence `1.0`. Removing one player reading allowed 41k with confidence `0.7`.

The fixed `+6500` allowance ignores each box's actual display precision. An unchecked reading can also become trusted solely through repetition.

**Smallest fix:** Compute per-box lower and upper bounds from HUD precision, then compare the floored team total against their aggregate. Require independent support for an implausible jump when boxes are incomplete. Add both reproductions alongside the actual cached 41k sequence.

### 7. Contradictory bars still alter team attribution and permit live predictions

**`engine/engine.py:308–312,322–381,647–655`; `pipeline.py:191–210,286–287`**

Team-name voting and assignment occur before `_update_sides` returns `False`. One contradictory reading after 15 agreeing frames also leaves the majority above 90%, allowing `side_status="confirmed"` and a live probability.

With 30 frames lacking team names, one reversed-bar frame carrying reversed names, and two normal frames carrying a dead left portrait, I obtained a confirmed Amber death attributed to `cloud9`. The registry identifies Amber as `new-legacy`.

**Smallest fix:** Reject contradictory name evidence before updating team votes. Gate faction-dependent event emission and prediction on current-frame consistency, and require reconfirmation following a conflict.

### 8. Missing portraits still produce invented zero kills and stale alive counts

**`engine/engine.py:437–454,696–703,721–739`; `tests/test_engine_review.py:81–93`**

The early return on missing portraits prevents coverage expiry. Nonempty lists containing `None` also refresh the global coverage timestamp.

**Reproduced:**

- Fifty frames with no portraits yielded `kills_complete=True` and zero total and recent kills.
- Eight valid frames followed by 42 missing frames retained six alive and complete zero kills.
- Removing just one slot's probability had the same result.

The regression checks completeness only after portraits return.

**Smallest fix:** Evaluate coverage on every accepted tick, track valid readings per slot, and expire missing alive states. Withhold kill features until sufficient coverage exists, including during an ongoing gap.

### 9. Capture-device failure still looks like normal completion

**`video/source.py:145–168`**

`cap.read()` returning `False` executes `break`. A mocked opened device immediately returning `(False, None)` produced `list(_latest_only(DeviceSource(0))) == []` without an exception.

The new producer-exception regression cannot catch this because the device never raises.

**Smallest fix:** Raise `SourceError` on unexpected capture failure, distinguishing deliberate cancellation. Test failure both before and after a successful frame.

### 10. A failed replacement scan erases the previous cache

**`tools/scan.py:65–75,81–85`**

The `finally` block installs the part file even after decoding fails. With `--replace`, failure before the first frame replaces the previous scan with an empty file.

A mocked `SourceError` reproduced `write_rows(cache/obs.jsonl, [])`.

**Smallest fix:** Publish a replacement only after successful completion. Preserve interrupted work separately, or explicitly merge partial results without discarding the previous cache.

## P2 — Medium

### 11. Kill-window recovery and unobserved-time accounting are inconsistent

**`engine/engine.py:324–330,424–447,625–629,721–723`**

A short mapping flip can set `kills_complete=False` without setting `_window_gap_t`. Four Amber-left frames followed by 205 Sapphire-left frames left recent kills `None` indefinitely.

A gap from video second 8 to 24 also produced `unobserved_s=32`, because clock and portrait handling each added the same 16 seconds.

**Smallest fix:** Use one coverage-break operation for mapping changes and overlapping clock/portrait gaps. Track the union of uncovered intervals and start the rolling recovery window when coverage resumes.

### 12. A death first visible after a cut can be incorrectly confirmed

**`engine/engine.py:424–431,463–483,630–631`**

I repeated the forward-cut regression from game second 6 to 600, removing portraits only on the frame accepting the jump. The death was emitted at 605 as `confirmed`.

`first_v <= _gap_end_v` tests the clock's recovery frame, which can precede the first usable portrait.

**Smallest fix:** Retain per-slot uncertainty across the discontinuity until the first usable portrait establishes its state.

### 13. Failed rebuilds commit a mixture of old and corrected metadata

**`pipeline.py:98–110,220–221`; `db/store.py:349–360`; `run.py:209–212`**

`resume()` calls `_advance`, which commits at frame zero and every `commit_every` frames.

I rebuilt ten observations with a corrected ID and a model raising on its first prediction. After rollback, nine observations retained the old key, one had the corrected key, and all prior snapshots were gone.

**Smallest fix:** Perform `clear_derived` and the entire replay in one transaction. Suppress periodic commits during rebuild and roll back on failure.

### 14. Early realtime shutdown cannot interrupt a blocked producer

**`pipeline.py:346–357,368–403`; `video/source.py:102,125–130,156`**

The consumer sets `stop`, but only the producer calls `source.close()`, after its blocking read returns. There is no join.

A mock yielding one frame and blocking before the next remained open after closing `_latest_only`. It closed only once the mock was independently released.

**Smallest fix:** Give sources an interruptible cancellation mechanism. Invoke it from the consumer's cleanup, explicitly close the iterator, and join the producer with a bounded timeout.

### 15. FFmpeg diagnostics are unbounded and expose signed URLs

**`video/source.py:92–95,113–122`**

`errors.read()[-2000:]` loads the entire diagnostic file before slicing. A noisy long-running stream can consume substantial temporary storage and memory. The exception also includes the complete URL and raw FFmpeg diagnostics.

A mocked failure exposed `https://example.invalid/live?token=SECRET` in `SourceError`.

**Smallest fix:** Capture a bounded diagnostic tail and redact URL credentials and query strings from both the source description and diagnostic text.

### 16. Slot evidence does not enforce the documented two complete snapshots

**`tools/labels.py:38,113–143`; `docs/review-log.md:29`**

Three snapshots with one missing reading each pass the evidence threshold. A slot missing from every snapshot can still receive a player assignment. Missing API statistics also contribute zero cost, and evidence availability is checked against `players[0]` alone.

I reproduced a resolved mapping with no complete snapshot and another with an entirely unseen slot.

The exact-tie comparison itself works.

**Smallest fix:** Require two common timestamps with six usable HUD readings and six corresponding API values, or specify and enforce an equivalent per-slot evidence rule.

### 17. Observed recall includes unseen deaths

**`eval/cv_eval.py:167–192`**

The four-second death-matching tolerance is also used to define coverage.

Using the synthetic archive with a scan starting at 102, its first accepted clock was 104. The API death at 100 counted as observed, reducing observed recall from 1.0 to 0.5. A scan with no portrait probabilities also counted both API deaths as observed.

The subtraction of misattributions is valid under the current matching invariant. Every paired death necessarily falls within four seconds of a live tick. The denominator is the defect.

**Smallest fix:** Compute observed intervals from actual usable portrait coverage, then intersect correctly attributed matches with those intervals. Keep matching tolerance separate. Report undefined recall when the observed denominator is zero.

### 18. Scan provenance can still mix footage or certify stale enrichment

**`tools/scan.py:58–74`; `tools/enrich.py:23–37`; `tools/scanio.py:12–14,37–45`**

Default scan directories still depend on filename stem. Two unrelated `finals.mp4` recordings merge by timestamp, potentially retaining old rows and JPEG strips.

There is also a race between reading observations and stamping enrichment. If a scan replaces `obs.jsonl` during enrichment, `mark_enriched()` records the *new* file's stamp against results computed from the old rows.

**Smallest fix:** Bind scan directories to a recording fingerprint. Capture the input version before enrichment and verify it again before publishing. Invalidate or segregate strips when source identity changes.

### 19. Output confinement is bypassed by enrichment and nested scan paths

**`config.py:13–30`; `tools/enrich.py:20–42`; `tools/scan.py:58–67,81–96`; `tools/scanio.py:21–27`**

Mocked enrichment of `../data/example` reached writes to `../data/example/obs_enriched.jsonl` and its metadata without validation.

Validating the scan directory alone also leaves nested symlinks unchecked. An existing `top`, `map`, part-file or temporary-file symlink can redirect a write outside the allowed roots.

**Smallest fix:** Apply `writable_path` to enrichment destinations and all derived writable paths. Use safely created temporary files and test nested symlinks.

## Documentation verdict

The statement that all 21 findings were fixed in `docs/review-log.md:9` is premature.

| Decision | Assessment |
|---|---|
| D17 — `docs/decisions.md:24` | Segment hashing is implemented. Stability across corrected segment boundaries is overstated. |
| D18 — `docs/decisions.md:25` | Session uniqueness is overstated. Full file IDs still include the stem, so renaming a recording also changes its ID. |
| D19 — `docs/decisions.md:26` | Verified for recognized pauses and stale clocks. |
| D20 — `docs/decisions.md:27` | Directly contradicted by the combined cached replay. |
| D21 — `docs/decisions.md:28` | Directly contradicted by enrichment and nested output paths. |

The review log also overstates portrait coverage, slot evidence, and first-frame reassignment at lines 20, 29 and 40. Its lines 43–45 reference `docs/reports/cv-eval.md`, which is absent from the reviewed checkout. I could reproduce 50, 55 and 55 detected deaths in the three separate cached scans. I could not independently verify the claimed 47/47, 53/53 and 53/53 API matches within the requested isolated scope.

**Recommendation: keep the review open.** The combined-rerun corruption and source-identity collisions remain release blockers.