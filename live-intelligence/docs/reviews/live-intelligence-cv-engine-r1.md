# CV-engine review

Reviewed `research/live-intelligence` at `17b1b05` against `main`, restricted to the requested phase under `live-intelligence/`.

**2 P0, 9 P1, 10 P2 findings.** The 61 selected read-only tests passed. Additional in-memory reproductions and replay of the cached broadcast observations exposed the following defects.

All file references below are relative to `live-intelligence/src/dlns_live/`. No files were modified.

## P0 — Critical

### 1. Python object-ID reuse merges unrelated matches

**`pipeline.py:211–215`, `db/store.py:175–184`**

`_match_keys` retains integer `id(m)` values after their match objects are garbage-collected. Python can reuse those IDs for subsequent games. The pipeline then interprets an unrelated game as a rename and moves the previous game's observations, events, snapshots and predictions into it.

**Evidence:** Processing consecutive synthetic games with distinct IDs, eight frames per game and 60-second spacing reproduced this at game index 13. SQLite contained 13 matches for 14 games, with two `match_start` events assigned to `src#100000013`.

**Smallest fix:** Keep a strong reference to the current match and its previous key. Rename only when the same match object changes key. Add a multi-game regression asserting that every game retains its own observations and start event.

### 2. Source identity collisions overwrite or erase unrelated footage

**`run.py:35–42, 132–142, 174–179`, `db/schema.sql:67–78`**

File identity uses only the filename stem. Capture devices reuse their device index, and URL identity discards the query string. Independent recordings can consequently share a source ID and overlapping video timestamps.

**Evidence:** `a/finals.mp4` and `b/finals.mp4` both become `file:finals`. The second run resumes using the first recording's observations. With `--fresh`, it deletes them. Two separate captures from `device:0` both begin near video time zero, allowing observation upserts to overwrite earlier footage.

**Smallest fix:** Derive file IDs from a stable recording fingerprint, give independent live capture sessions distinct IDs, and require explicit identity reuse for reconnection. Test same-stem files and consecutive device sessions.

## P1 — High

### 3. A demonstrated OCR error produces a near-certain false prediction

**`engine/filters.py:39–52`, `engine/engine.py:505–514, 531–549, 581–583`, `pipeline.py:157–176`**

Repeated implausible soul readings become accepted values even when all six player readings contradict them. The calculated souls confidence has no effect on feature eligibility or health.

**Evidence:** Replaying the cached `kSoLtekXbKk` scan with the local `v0-dlns` model produced:

| Video time | Sapphire souls | Souls confidence | Sapphire probability |
|---:|---:|---:|---:|
| 982 | 4,000 | 1.0 | 50% |
| 983 | 41,000 | 0.0 | ≈100% |
| 989 | 41,000 | 0.0 | ≈100% |
| 990 | 4,000 | 1.0 | 50% |

The player boxes totaled 4,964 throughout the error. OCR read `41` instead of `4k`.

**Smallest fix:** Reject implausible totals contradicted by fresh player readings. Expire the previous trusted value and supply `None` when no reliable total remains. Turn this actual sequence into a regression fixture.

### 4. Highlights from a finished game corrupt the current game

**`engine/engine.py:213–235, 431–445, 488–514`**

A confirmed ID in `finished_ids` prevents a new match from starting, but the frame still updates the current game's clock, team votes, souls and deaths.

**Evidence:** Extending `test_replay_of_a_finished_game_is_not_a_new_match` with a dead left portrait and different souls in the highlight produced:

- Current match ID `112714806`.
- Highlight match ID `112691800`.
- Current game clock advanced to 911 seconds.
- Current game received a death at 904 seconds and a Sapphire kill.
- Team names reverted to the earlier game's ordering.

The existing test checks only the final match ID.

**Smallest fix:** Quarantine frames identified as a finished match before updating any live trackers. Assert unchanged clock, sides, souls, events and kills across the highlight.

### 5. Returning from replay after a pause can suppress live play for 150 seconds

**`engine/clock.py:77–91, 108–117`**

The first plausible return from replay replaces `_cand` with the return reading. The next consecutive live reading then satisfies `on_cand`, resetting `_return_n` instead of confirming the return.

**Evidence:** At successive video seconds, feed:

```text
100, 101, 102, 62, 63, 64, 102, 103, 104, 105, 106, 107
```

The tracker reports replay continuously after the first three backward readings. The game resumed at 102 after being paused during the replay. Its clock remains offset from the uninterrupted live track, so `_runs_on` never succeeds.

**Smallest fix:** Track the possible live return separately from the replay candidate. Confirm consecutive readings on that return track without overwriting the replay track.

### 6. Conflicting faction evidence still generates confirmed events

**`engine/engine.py:238–257, 296–305, 351–390, 505–513`**

The engine detects conflicting bar colours but continues applying the previous majority mapping to current screen observations. Health suppression occurs after events and features have already been generated.

**Evidence:** Feed ten frames with Amber left, followed by two frames with Sapphire left and a dead left portrait. The engine reports `side_status="conflict"` while emitting a **confirmed** death affecting Amber and benefiting Sapphire. The observed bar colours indicate the reverse.

**Smallest fix:** Suspend faction-dependent updates whenever current bar evidence contradicts the established mapping. Resume after reconfirmation and reset screen-specific temporal filters if the mapping changed.

### 7. Missing portrait observations produce invented zero kills

**`engine/engine.py:351–365, 476–487, 551–564, 584–597`**

Kill completeness depends on clock coverage, with no corresponding check for portrait coverage. Missing probabilities leave stale portrait states intact. A player already dead when tracking begins also produces no death event.

**Evidence:** Twenty-four consecutive valid clock observations starting at zero with `player_dead_p={}` produced:

```json
{
  "amber_kills": 0.0,
  "sapphire_kills": 0.0,
  "amber_kills_180s": 0.0,
  "sapphire_kills_180s": 0.0,
  "amber_alive": null,
  "sapphire_alive": null
}
```

A stream beginning with an already-dead Amber player similarly reported five alive, zero opposing kills and `kills_complete=True`.

**Smallest fix:** Track portrait coverage independently of the clock, invalidate completeness when a death could have gone unseen, and expire stale alive states. Track rolling-window coverage separately so recent kills can recover after 180 observed seconds.

### 8. Death timestamps cross pauses and discontinuities incorrectly

**`engine/engine.py:363–386, 478–503`, `engine/filters.py:69–78`**

Death time is reconstructed by subtracting elapsed video time from the confirmation frame's game clock. That arithmetic assumes uninterrupted one-to-one progression. Pending portrait transitions also survive discontinuities.

**Evidence:** A first dead frame at video/game `(8,8)` confirmed at `(9,8)` generated a death at game second 7. Confirming the same pending transition at `(24,10)` generated a death at game second 0. A forward cut from game second 6 to 600 generated a confirmed death at 599, despite no observation at that time.

**Smallest fix:** Retain the accepted game clock of the first supporting frame. Break pending transitions across discontinuities and classify deaths first visible after forward jumps as uncertain.

### 9. Paused snapshots publish win probability

**`pipeline.py:157–176, 235–253`**

The pipeline gates probability by health alone. A paused clock has an accepted game time and receives live health, so the pipeline publishes a probability in violation of contract §4.

**Evidence:** Six running frames followed by eight frames frozen at game second 5 produced `phase="paused"`, `health.status="live"` and a non-null probability using the existing pipeline test model.

**Smallest fix:** Require both `tick.phase == "in_game"` and live health before publishing probability. Add a pipeline-level pause and resume regression.

### 10. Corrections leave inconsistent match references and can resurrect voided events

**`pipeline.py:93–105, 137–150`, `db/store.py:175–184`, `engine/engine.py:221–226, 328–332`**

Resume recalculates derived state without updating the derived columns of stored observations. Match renames update relational keys without updating embedded snapshot keys. Event IDs also depend on the mutable match key.

**Evidence:**

- After applying `set_match_id` to ten stored frames and rebuilding, all ten observations retained `src#112691800`, while matches, events and snapshots used `src#123456789`.
- In the cached first-game replay, 33 snapshots had `match_key <> json_extract(state, '$.match_key')`.
- A death detected before ID confirmation changed from `156d1b9ff713730e` to `a021233f1c339981` when a correction supplied the same final match ID earlier. The existing `void_event` stopped applying.

**Smallest fix:** Use an immutable source-segment identity for event IDs. Rebuild observation metadata and embedded snapshot references consistently with corrected match identities, within one transaction.

### 11. Decoder and capture failures appear to be successful completion

**`video/source.py:83–110`, `pipeline.py:325–347`**

FFmpeg stderr is discarded and its exit status is never checked. The realtime producer sends the normal completion sentinel even when its iterator raises.

**Evidence:** `list(FfmpegSource("no-such-file.mp4"))` returned an empty list without raising. A realtime iterator yielding one frame and raising `RuntimeError("device lost")` returned `[1]` normally to the consumer while the worker raised separately.

**Smallest fix:** Check FFmpeg exit status after natural EOF, preserve bounded diagnostic output, and propagate producer exceptions through the queue. Add cancellation and cleanup for consumers that exit early.

## P2 — Medium

### 12. The 180-second souls feature changes with pause duration

**`engine/engine.py:509–510, 566–573`**

The historical baseline is the middle element of a list of frame samples within a 20-second window. Repeated paused frames disproportionately influence that selection. The result is also unscaled when the sample interval differs from 180 seconds.

**Evidence:** With souls increasing from 10k to 14k at game second 15, the feature at second 190 was 4,000. Adding 30 paused video frames at game second 15 changed it to zero, with identical game-time economics.

**Smallest fix:** Deduplicate history by game second, select the nearest suitable baseline to `t-180`, and scale by the actual elapsed game time as required by contract §2.

### 13. Trusted-frame staleness is never reported correctly

**`pipeline.py:30–31, 235–263`**

`stale_s` is always zero. A missing clock is considered live for up to six seconds and subsequently unreliable. The service watchdog measures time since publication, so continuously published untrusted frames keep resetting its age.

**Evidence:** Following a trusted frame at video second 7, seven unreadable-clock frames produced `unreliable` with `stale_s=0.0`. At second 13 the pipeline was still reporting live, despite six seconds without a trusted clock.

**Smallest fix:** Compute elapsed time since the last trusted observation and report stale after five seconds. Preserve unreliable status for failed consistency checks. Test continuous incoming frames with an unreadable clock.

### 14. Resume changes the OCR sampling schedule

**`pipeline.py:93–105, 109–126`**

`resume()` reconstructs engine state without advancing `_n`. Static OCR sampling therefore restarts at frame zero after every restart.

**Evidence:** After eight frames, the uninterrupted pipeline had `_n=8`, while the resumed pipeline had `_n=0`. The resumed pipeline read the match ID on frame nine, which the uninterrupted pipeline skipped.

**Smallest fix:** Restore the processed-frame count during replay, or base static sampling on a persisted source-frame index. Compare uninterrupted and interrupted observation streams in a regression test.

### 15. Reset handling discards the accepted clock track

**`engine/engine.py:152–157, 435–443`**

`keep = self.clock` saves a reference to the same tracker that `_start_match()` immediately resets. Assigning it back restores the cleared tracker.

**Evidence:** After a sustained backward track, the engine accepted a reset at game second 150. The next two consistent readings were pending, and the clock was reacquired only at second 153.

**Smallest fix:** Allow `_start_match` to preserve the accepted tracker during clock-based resets. Test the engine across a reset, including the immediately following frames.

### 16. API slot mapping invents assignments when evidence is absent

**`tools/labels.py:38–68`, `eval/cv_eval.py:100–113`**

With no usable snapshots, every permutation costs zero. The first API ordering is returned as a perfect match. Evaluation also defaults an unknown Amber position to left.

**Evidence:** `slot_map(match, {})` on a twelve-player fixture returned the original API order and cost zero. A late-starting scan without snapshots at 180–900 seconds can therefore receive entirely unsupported player-level labels.

**Smallest fix:** Require an observed faction mapping and sufficient discriminating player-soul evidence. Return an unresolved mapping for absent or ambiguous evidence and withhold player-level scoring and training samples.

### 17. Classifier training can mix games and report training footage as held out

**`tools/train_dead.py:29–54, 128–143`**

`game_samples` considers every top-bar image with an in-range OCR clock. It never verifies that the image belongs to the requested match. The train/test loop also accepts the same match or scan on both sides of the split.

**Evidence:** Passing the same specification to `--game` and `--test` produces a `held_out` entry scored on the fitted samples. A multi-game scan can label a second game's 10-minute frame using the first game's death intervals.

The committed training report correctly has an empty `held_out` list. The defect concerns subsequent evaluations.

**Smallest fix:** Select frames by confirmed match segment and accepted clock, then reject overlapping match IDs and footage across training and test sets. Record the split provenance in the report.

### 18. CV evaluation misses wrong event attribution and misleading partial coverage

**`eval/cv_eval.py:114–167`**

Death matching checks player slot and timing but never verifies the matched event's benefiting or affected faction. Attribution is reduced to aggregate kill counts. Recall also includes every API death, including deaths outside a partial scan's observed interval.

**Evidence:** Reverse the beneficiaries of two correctly timed opposing deaths. Both still count as true positives, and aggregate faction totals remain unchanged. An evaluation beginning at game second 900 counts every earlier death as missed.

**Smallest fix:** Check `side` and `affected_side` for each matched API death. Report attribution accuracy and separate observed-interval recall from whole-match coverage.

### 19. Re-running a scan duplicates observations and can leave stale enrichment

**`tools/scan.py:50–63`, `tools/enrich.py:23–39`, `eval/cv_eval.py:24–30`**

Scanning opens `obs.jsonl` in append mode without deduplication. Reprocessing the same interval appends a second copy with backward video timestamps. Evaluation always prefers an existing enriched file, even after the underlying scan changes.

**Evidence:** Running the same scan command twice writes two observations per timestamp. A previously generated `obs_enriched.jsonl` continues to take precedence over both.

**Smallest fix:** Replace the scan atomically by default, or explicitly resume with timestamp deduplication. Invalidate enrichment whenever its source observations change.

### 20. Writable output paths are not confined to the research project

**`run.py:115, 134`, `db/store.py:24–33`, `tools/scan.py:38–51`, `tools/train_dead.py:124–125, 144–147`, `eval/cv_eval.py:176–185`**

The default destinations are isolated, but writable CLI paths are accepted without checking the project boundary.

**Evidence:** `--db ../data/example.sqlite` reaches directory creation and SQLite schema initialization outside `live-intelligence/`. Training output, scan output and JSON reports accept similarly unrestricted destinations. This follows directly from the path handling. No external writes were attempted.

**Smallest fix:** Centralize writable-path validation against the resolved research-project root, including symlink resolution. Keep registry and archive paths read-only.

### 21. Advertised OCR reader options cannot run on this branch

**`run.py:45–65, 112`, `tools/scan.py:37–49`**

Both CLIs advertise the glyph reader, and the main CLI also advertises hybrid mode. The required `vision/glyph.py` module is absent from the reviewed branch.

**Evidence:** `build_reader("glyph")` raises `ModuleNotFoundError: No module named 'dlns_live.vision.glyph'`. Hybrid mode imports the same module.

**Smallest fix:** Advertise only available readers until the glyph implementation lands, or reject unsupported selections during argument validation with an actionable message. Add a smoke test for every advertised reader.