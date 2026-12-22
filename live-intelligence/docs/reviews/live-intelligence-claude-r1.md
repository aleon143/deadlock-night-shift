# Claude review r1 of D49-D51 (ead0246, ba0f70a, 6f36731)

By an independent Claude reviewer (Opus 5.6, read-only, not the author's context), not Codex.
Verbatim report, 2026-12-21.

Review of `git diff a1fbde7 6f36731` (D49, D50, D51). There is one P1 and two P2s. The repo is untouched (`git status` clean) and I stopped every process I started. All scripts and outputs are in `/private/tmp/claude-501/s/648846633317/scratchpad/review/`.

## Findings

### 1. P1: resuming an HLS stream quickly either loses the rest of the game or is refused with a false reason
**Where:** `src/dlns_live/video/source.py` `LiveBuffer.wait_first` (~l.265-280); `src/dlns_live/run.py` `resumed_offset` (~l.168-175).

**What happens.** A live playlist starts several segments behind the live edge. After a quick restart, the first new frames show content the session has already stored. The code has no case for this overlap. The result depends on how much of the initial burst has been read when `wait_first` returns, and it returns as soon as one frame exists.

- **Burst not caught up yet.** This is likely now that D51 makes start-up take about 3 s.
  - The gap comes out positive, so already-seen content is stored after the last frame and the game clock jumps back.
  - From 4 s back, the clock tracker calls it a replay. After 150 s the engine takes it as a rerun of the same match ID, adds that ID to `finished_ids`, and stays in `replay` for the rest of the game.
  - No kills, events or predictions are stored from then on.
- **Burst caught up.** Both clock differences are ≤ 0, so `elapsed_since` returns None. The run exits with "cannot resume: the clock was set back while starting", although no clock moved.

**Evidence, real process.** I ran `dlns_live.run` against a local HLS playlist (5 s segments, 1080p60, `dzTBAt8Ec7c` from 1000 s, model v6), with SIGKILL and then an immediate `--resume`. Script `cyc.py`, output `cyc.out`, five cycles:

| Cycle | First attempt | Then |
|---|---|---|
| 0 | resumed, "unread for 1.9s", clock 128 -> 120 | `replay` until killed about 22 s later |
| 1 | resumed after 6.5 s | started in `replay`, live again one frame later |
| 2 | refused ("clock was set back") | next try: clock 158 -> 151, `replay` until killed |
| 3 | refused | next try: started in `replay`, live again one frame later |
| 4 | refused | next try: live |

Two earlier HLS runs (`hls.py`, `hls60.py`) were refused repeatedly for about 6 to 10 s before resuming.

**Evidence, engine only** (`back.py`, 1,200 frames after the restart):
```
first new clock 3 s behind the last stored: {'in_game': 1200} finished_ids set()
first new clock 4 s behind the last stored: {'in_game': 2, 'replay': 1198} finished_ids {112691800}
... the same for every value up to 12 s
```
The permanent lock after 150 s is shown in this simulation and in `test_exp.py` through `run.main`. In the real process I saw `replay` for about 22 to 40 s before my script killed it. Another restart within the 150 s can clear it.

**Reach:** HLS stream sources, which includes the `yt-dlp -g` command in the `run.py` docstring. The author's test feed was a TCP relay with no backlog, so it could not show this. A capture device (OBS) is not affected.

**Docs to correct:** live-resume.md §6 says a gap that is too long "only costs completeness". Decision D50 and "Which clock" in §1 say an error that lengthens the gap invents nothing or only costs completeness. None of these hold when the content overlaps.

**Smallest fix:**
- For a stream, wait until the initial burst has been read (clock minus own time stops falling) before fixing the offset.
- Allow a zero or negative gap when the new capture overlaps, and drop new frames whose session time is ≤ the last stored one.
- Keep the "clock set back" refusal for a gap that really cannot be measured.
- Add a regression test with a bursting source.

### 2. P2: an interruption in the middle of a frame permanently loses that frame's events (regression from D51)
**Where:** `src/dlns_live/pipeline.py:659-670` (`run`'s handler), `run.py` `finally: store.commit()`, and `pipeline.py:229-276` (`resume_from_checkpoint`, `_replay_stored`).

**What happens.** On Ctrl-C or any exception, the handler commits the open transaction. If that lands after `put_observation` but before `put_event` or `put_snapshot`, the observation is stored without its derived rows. `resume_from_checkpoint` assumes "every frame was committed together with the rows derived from it" and writes nothing. The kill is then in the engine's count but never in `events`. The D50 full replay repaired this; D51 does not.

**Evidence** (`test_exp2.py::test_interrupt`, KeyboardInterrupt raised at `put_event` of a death):
```
checkpoint deaths in events table 1 uninterrupted 2 snapshots 441 442
full       deaths in events table 2 uninterrupted 2 snapshots 442 442
```
The window is short, because most of a frame's time goes on reading the picture. SIGKILL is safe. An exception raised between those writes takes the same path (from reading the code; I only ran the interrupt).

**Smallest fix:** put each live frame in a savepoint, or roll back to the last per-frame commit when `process_frame` raises. The alternative is to replay with writes for the frames after the checkpoint.

### 3. P2: saved state is used after `minimap_model*.json` changed
**Where:** `src/dlns_live/checkpoint.py:30-37` (`_code_digest` hashes only `*.py`).

**What happens.** `StructureTracker` takes its thresholds (`arm_s`, `window_s`, `absent_s`, `late_absent_s`, `max_dt_s`) from `vision/minimap_model.json` when it is built, and they are pickled with the state. After an edit to that file, a resume continues with the old thresholds, and with minimap evidence learned under the old geometry. A full replay would use the new ones. This contradicts "used only if all of those are unchanged" (live-resume.md §7, D51, contracts §7).

**Evidence** (`test_exp2.py::test_json`): `used True absent_s 10.0 new 99.0`

**Reach:** only when the file is edited between a crash and the resume.

**Smallest fix:** add `PACKAGE.glob("vision/*.json")` to the digest. `db/store.py` (`registry_game`, `team_for_name`) also feeds the engine and is not hashed.

## Below P2, for information
- **`LiveBuffer.backlog()` has no end condition other than "empty".** If a frame takes longer to process than the frame period, the run never switches to newest-frame-only and stays up to 90 frames behind. Reproduced with 22 ms work per 20 ms frame (`test_backlog`: 73 to 89 frames waiting while the source ran). It is not reachable at the default 1 fps with the measured 47-56 ms per frame.
- **Checkpoint key outside the `try`.** `_checkpoint_key()` reads the source files outside the `try` in both `_save_checkpoint` and `resume_from_checkpoint`. An unreadable file would stop the live run, against the comment "a shortcut must not stop a live run". Not reproduced.
- **`docs/model.md` contradicts itself.** The v6 heading says "not yet `current`", while the text and the symlink say it is.

## Checked, no defect found
- **Tests:** the full suite passes (1,044).
- **Saved state coverage:**
  - I read the engine, clock, filters, structure feed and minimap state for anything omitted.
  - I ran real readers on 96 frames from two VODs (in game, idle, draft). Every state saved and loaded under the restricted unpickler.
  - The kill-feed style learned by the reader is lost at a restart. Simulated around 33 claim windows, it moved a Mid Boss claim by 1 to 2 s and never lost or changed one.
- **Resume logic, by reading:**
  - session choice, origin and age checks, and clock choice, including reboot, sleep and a clock set back
  - ended sessions and their rollback, and older databases
  - `--fresh` clean-up, corrections or registry changed during a run, and a partly restored state followed by a full rebuild
- **Threads:** `LiveBuffer` and `_latest_only` hand-over, cancel and shutdown. I found no deadlock, and memory is bounded at 90 frames.
- **D49:**
  - Fit, tune, calibration and decision sets are separate, and the missing-kill simulation matches the engine's rules as I read them.
  - The validation figures I compared (A, B+, C-min, C-k, D-k in both pools) match the stored JSON.
  - The v6 manifest differs from v5 only in name, version, base version and the new section.
  - A variant can be chosen only when both cumulative kill inputs are absent, so a complete count is never overridden.

## Not checked
- A real camera, OBS, or a real YouTube or Twitch stream. The HLS test was a local playlist.
- I did not rerun the 120-restart check, the 81,438-tick comparison or `scripts/kill_gap.py`; I read their code or stored output only.
- A post-game scoreboard frame did not come up in the pickling check.
- Power loss, and two analyzers on one session (documented as undetected).
