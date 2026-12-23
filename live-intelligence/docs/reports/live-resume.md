# Resuming a live session after a restart (2026-12-21)

`dlns_live.run --resume` continues the stored session of a device or stream after the analyzer
was killed or restarted, with its kills, events, graph and Mid Boss claims. Without the option
nothing changes. Background: [restart-test.md](restart-test.md). The model side of an
interruption (what to predict when the kill count is incomplete) is D49,
[kill-gap.md](kill-gap.md).

Measured on one game (week 57, match 107374334) with a simulated live feed, twice. Read the
sizes as rough; no real camera was used (section 6).

## 1. What was built

| Part | What it does | Where |
|---|---|---|
| `--resume` | Continues the stored session of the same device or stream address that has the newest frame; `--source-id <id>` names one. Refuses otherwise (below). | `run.py` (`resume_target`) |
| Timeline | A new capture counts from zero. Its frames are stored at *last stored time + real gap + own time*, so session time goes on monotonically and the engine sees the true gap. | `run.py` (`resumed_offset`), `video/source.py` (`LiveBuffer.offset`) |
| Capture clocks | Each stored frame of a device or stream session records the wall clock and the monotonic clock at its capture (one `meta` row a session, replaced per frame). | `Frame.captured`, `Store.put_capture_clock`, `Store.last_frame` |
| Every frame on disk | A commit per frame instead of every 20th. | `run.COMMIT_EVERY = 1`, passed to `Pipeline` |
| Capture during start-up | With `--resume` the source is opened first; its frames wait, in order, while the readers load and the session is rebuilt. At most 90 frames (about 560 MB of 1080p); beyond that the oldest is dropped and counted. | `video/source.py` (`LiveBuffer`), `Pipeline.run(backlog=)` |
| Graph | The rebuild puts the running match's probability history back in the service, sent to no client. The overlay fetches it when it reconnects. | `StateBus.restore`, `Pipeline._advance` |

The engine, `clock.py` and the identity logic are untouched. The rebuild is the one a file
resume already used (`Pipeline.resume`): stored frames go through a fresh engine. So nothing is
added for the time not seen, and every rule about gaps applies as it does inside one process.

### Decisions

- **How a session is named.** `--resume` alone: the newest session of this device (or stream
  address). `--resume --source-id <id>`: that one; the ID is printed at every start. No new
  naming was added: `--source-id` already named a session.
- **Refusals** (exit with the reason, nothing written, the source not opened): nothing stored
  for this source; the named session is of another kind or another device; `--fresh` given too;
  a video file (it resumes by itself); the session's last frame is over 30 minutes old; its last
  frame is dated after the present and no monotonic clock can measure the gap.
- **A stream whose address changed** is not found by `--resume` alone (the ID is a digest of
  the address). It can be continued by naming the session; the run prints a note. A device can
  never continue another device's session.
- **30 minutes.** A restart takes seconds, with a reboot of the machine and OBS a few minutes.
  A Night Shift game lasts 25 to 50 minutes and the break between games about 10. Within 30
  minutes the stored game is usually still on, or is the one just before the game on screen.
  Beyond that nothing stored would describe the game on screen, and the session may be another
  evening's on the same device. The limit is a constant (`RESUME_MAX_GAP_S`), not an option.
- **Which clock.** The wall clock is the only one that survives a reboot, but it can be set
  back. `time.monotonic()` cannot go back, but starts over at a reboot and stands still while
  the machine sleeps, so a positive difference of it is never more than the true time. The gap
  is the **larger of the two positive differences**. A wall clock set back between the two
  processes is then corrected on the same boot; an error that remains can only lengthen the
  gap, which for a device costs completeness and invents nothing (a stream may show stored
  seconds again: section 8). If neither clock gives a positive
  difference, the resume is refused.
- **What wall time was stored before.** Only `observations.processed_at` (when a frame was
  processed, not captured). It is used for a session stored by earlier code; it is a little
  later than the capture, so the gap comes out a little short.

## 2. Cost of writing every frame

Stored observations of week 57 through the pipeline's write path into a database on disk
(`data/eval/resume/commit_cost.py`; SQLite in WAL mode, `synchronous=FULL` as before).

| Frames | Commit | Time in commits, per frame | One commit: median / p95 / max |
|---|---|---|---|
| 2,281 at 1 fps (OBS trial) | every 20 frames | 0.04 ms | 0.50 / 4.09 / 6.4 ms |
| | every frame | 0.18 ms | 0.19 / 0.23 / 5.5 ms |
| 4,400 at 2 fps (VOD scan) | every 20 frames | 0.04 ms | 0.50 / 3.88 / 5.9 ms |
| | every frame | 0.19 ms | 0.18 / 0.23 / 4.2 ms |

So about 0.15 ms more per frame: 0.015 % of the frame period at 1 fps and 0.03 % at 2 fps, against
47 to 56 ms that a whole frame took in those trials. The second repetition of each row is in
`commit_cost.txt` (the same within 0.01 ms; it ran while the process test did).

**A file replay is not slower.** 240 s of the week 57 VOD through `dlns_live.run` as fast as
it goes, alternating, three times each (`file_speed.py`): 215, 211 and 205 ms a frame with a
commit every 20 frames; 203, 209 and 205 ms with a commit every frame (start-up included). The
difference is inside the spread between runs.

A process killed with `SIGKILL` loses the frame it is working on and no stored one: in the
process test the kill came 0.11 to 0.31 s after the last stored frame's capture, at one
frame a second (section 3). This is durable against a killed process. Against a power cut it
is what SQLite's `synchronous=FULL` gives on this system; macOS does not flush the drive's own
cache on `fsync`, and that was not changed or tested.

## 3. The real process, killed and started again

**How the live source was simulated** (`data/eval/resume/relay.py`, `process_test.py`). ffmpeg
reads the week 57 VOD at its own speed and encodes it again (x264, every frame a key frame,
near lossless, 10 frames a second, MPEG-TS); a small script hands the bytes to every TCP client
connected at that moment and discards them when none is. The analyzer reads
`--source tcp://127.0.0.1:9131`, which it treats as a stream: each connection's own time starts
at zero and what was sent while nobody read is gone. Four analyzers read the same feed at once
(`--serve` on ports 8771 to 8774, own databases under `data/eval/resume/`, model v6, 1 fps):

- **ref**: never interrupted;
- **quick**: `SIGKILL` at two game times, started again at once with `--resume` (what a
  supervisor loop would do);
- **slow**: `SIGKILL`, started again after 20 s with `--resume` (a person noticing);
- **new**: `SIGKILL`, started again at once without `--resume` (what happened before).

Two runs of the whole game, with different kill times. A second reference, **file**, is the
earlier uninterrupted run of the same VOD as a file (`data/live_trial/w57_fps1.db`, model v5,
whose tiers 1 to 3 are v6's).

### The restart itself (six restarts with `--resume`)

| Run, analyzer | Killed at game second | Session time stored | Started again after | First frame captured, after launch | First state, after launch | Caught up, after launch (frames that had waited) | Gap the engine saw | Game clock before -> after | Feed seconds never read |
|---|---|---|---|---|---|---|---|---|---|
| 1 quick | 600 | 669 s | 0.01 s | 3.2 s | 12.9 s | 14.1 s (10) | 3.41 s | 600 -> 603 | 2 |
| 1 quick | 1300 | 1,369 s | 0.01 s | 2.9 s | 21.2 s | 23.1 s (19) | 3.20 s | 1300 -> 1303 | 2 |
| 2 quick | 300 | 369 s | 0.01 s | 3.0 s | 7.2 s | 7.3 s (3) | 3.21 s | 300 -> 303 | 2 |
| 2 quick | 1550 | 1,619 s | 0.01 s | 2.9 s | 24.9 s | 26.5 s (23) | 3.20 s | 1550 -> 1553 | 2 |
| 1 slow | 1150 | 1,220 s | 20.1 s | 2.8 s | 18.6 s | 19.8 s (16) | 23.21 s | 1150 -> 1174 | 23 |
| 2 slow | 1250 | 1,319 s | 20.3 s | 2.8 s | 20.3 s | 21.7 s (18) | 23.20 s | 1250 -> 1274 | 23 |

- **Frames lost at the kill: none stored.** Each kill came 0.11 to 0.31 s after the capture of
  the last stored frame (eight kills), so at most the frame in work. Before this change the
  last 16 s were lost (restart-test.md).
- **Frames lost to the restart:** 2 game seconds when started again at once, the 20 s of
  waiting plus 3 when started after 20 s. Before, the whole start-up was lost as well: 19 to
  21 s at game second 1080.
- **The gap the engine saw matches the game clock** to within the clock's own one-second
  steps (differences of -0.8 to +0.4 s over the six restarts). No clock event followed any
  restart.
- **Start-up** is the rebuild: about 13.5 ms per stored frame, so the first state came 7 to
  25 s after launch. The frames of those seconds were kept and processed in order, 3 to 23 of
  them in 0.1 to 1.9 s.
- The new session without `--resume` had its first state 6 s after launch and never read 7 or
  8 game seconds.

### What each analyzer had at the end of the game

| Run, analyzer | Kills amber-sapphire (complete?) | Death events | Mid Boss claims | Result | Model after the restart, game seconds |
|---|---|---|---|---|---|
| file (reference) | 27-25 (yes) | 60 | amber 1039, amber 1474 | amber, 1789 | tier 3 |
| 1 ref | 26-25 (no: own clock jump at 984) | 58 | both | amber, 1789 | tier 3 to 986, then kills-unknown models |
| 1 quick, two restarts | 27-25 (yes) | 58 | both | amber, 1789 | tier 3: 1,085; tier 2: 39 |
| 1 slow, 23 s gap at 1150 | 25-26 (no) | 59 | both | amber, 1789 | `structures` 177, `structures_k180` 424, tier 1: 2 |
| 1 new, second session only | 11-5 (no) | 17 | the second only | amber, 1789 | tier 1: 56, `structures` 123, `structures_k180` 438 |
| 2 ref | 27-25 (yes) | 58 | both | amber, 1789 | tier 3 |
| 2 quick, two restarts | 28-26 (yes) | 58 | both | amber, 1789 | tier 3: 1,365; tier 2: 39 |
| 2 slow, 23 s gap at 1250 | 27-25 (no) | 58 | both | amber, 1789 | `structures` 177, `structures_k180` 331, tier 1: 2 |
| 2 new, second session only | 11-4 (no) | 16 | the second only | amber, 1789 | tier 1: 63, `structures` 112, `structures_k180` 340 |

- **Kills.** In every resumed run the kills confirmed after the restart equal the file
  run's for the same game seconds (run 1: 13-10 and 10-4 quick, 11-5 slow; run 2: 7-1 after
  the second quick restart, 11-4 slow), except one stretch below. None was created at a
  restart, and no death fell in a 23 s gap of this game. The count of run 1 slow differs from
  the file's before its kill already (14-21 against 16-20 at game 1150).
- **Run 2 quick ended 28-26, one more for each side than both references.** It has the same 58
  death events; two of them, at game 745 and 752 in one fight, 7 minutes after its first
  restart, are `confirmed` where ref has them `uncertain`. After a restart the analyzer samples
  a different frame of each second, and that changes such calls: in run 1, ref and file differ
  the same way with no restart (15-20 against 16-20 at game 1150). It cannot be ruled out that
  the restart is why this run differs, only that it is the kind of difference two readings have
  anyway.
  **Traced in review: not the restart.** Replaying stored frames through the engine
  (`data/eval/resume/extra_kill.py`): `ref`'s uninterrupted frames up to 600 s followed by
  `quick`'s give 28-26 again, and `quick`'s restarted start followed by `ref`'s frames gives
  27-25. The difference comes from which frames of the fight were sampled. The final score was
  28-25, so one of its sapphire kills is false; that is a reading error of the kill count, open
  with or without a restart.
- **After a restart at once the count stayed complete and the model stayed on tier 3** (tier 2
  in the seconds where a tier 3 input is briefly missing, as in the references).
- **After 23 s the kills, events and both Mid Boss claims were kept, the count was marked
  incomplete**, and the probability came from D49's models: `structures` for 177 s, then
  `structures_k180`.
- **A new session** knew 16 or 15 of the game's 52 kills at the end, did not have the first
  Mid Boss claim, started its event list and graph empty, and spent about a minute on plain
  tier 1 until the structures were known.

### Probability after the restart, against the uninterrupted file run

Absolute difference in points, per game second, from the restart to the next kill or the end.

| Run, analyzer, game seconds | Median | p95 | Max |
|---|---|---|---|
| 1 quick, 603-1300 | 0.00 | 0.76 | 4.67 |
| 1 quick, 1303-1795 | 0.00 | 0.71 | 9.44 |
| 2 quick, 303-1550 | 0.00 | 2.88 | 13.43 |
| 2 quick, 1553-1795 | 0.00 | 0.41 | 2.88 |
| 1 slow, 1174-1795 | 0.21 | 3.81 | 9.36 |
| 2 slow, 1274-1795 | 0.19 | 6.26 | 9.47 |
| 1 new, 1159-1795 | 0.22 | 7.12 | 26.34 |
| 2 new, 1258-1795 | 0.22 | 9.64 | 17.46 |
| *no restart:* 2 ref, 60-1794 | 0.00 | 0.85 | 6.64 |
| *no restart:* 1 ref before its clock jump, 60-986 | 0.24 | 3.74 | 15.32 |
| *no restart:* 1 quick before its first kill, 60-600 | 0.00 | 4.02 | 15.32 |
| *no restart:* 1 slow before its kill, 60-1150 | 0.64 | 4.42 | 11.84 |
| *no restart:* 2 slow before its kill, 60-1250 | 0.00 | 0.98 | 6.64 |

### What the reference shows about the method

Two uninterrupted readings of one game do not agree exactly: the 1 fps sample falls on a
different frame of each second. The "no restart" rows above are that floor: medians of 0.0 to
0.6 points, p95 of 0.9 to 4.4, single seconds up to 15. The runs restarted at once are inside
it. The runs restarted after 23 s are at its upper edge or a little above (p95 3.8 and 6.3):
that is D49's model against tier 3, as measured in kill-gap.md. The new sessions are above it.

In run 1 the uninterrupted **ref** lost its kill count by itself: at game second 984 it read
16:17, then 16:16, then a clock 2 s ahead, which the clock tracker took for a forward jump
(fixed since, and not the same as the `XvxxODx2enQ` jump, which is a real skip: [clock-skips.md](clock-skips.md)). The other three analyzers
of that run read the same seconds without it. So from 987 on, ref is not a whole-count
reference, and the tables use the file run. Run 2's ref had no such event.

## 4. Tests

`tests/test_live_resume.py` (27 tests, synthetic observations, no camera, socket or video).
The first process is the pipeline's own write path; the second is `run.main` with a scripted
capture in place of the device and of the picture reading, so the option, the refusals, the
buffer, the timeline and the rebuild are the real code.

| Case | Checked |
|---|---|
| Restart mid-game, 5 s gap | one session, one match; the stored death and a new one both counted; count still complete; timeline continues by 5.0 s; no clock event |
| Restart mid-game, 20 s gap | the stored death kept; count marked incomplete (the engine's 12 s rule); the model stops using the kill count |
| Two restarts in a row | one session, three runs, each gap as measured |
| **A new match began in the gap** (ID readable) | the old match keeps its kills and its last state; the new match starts at 0 kills with no event but its start; no frame after the restart is written to the old match |
| **A new match began in the gap** (ID not readable) | the clock far behind the old game's keeps every new frame off the old match; no death added |
| **The game ended in the gap** (desk on screen) | the old match is left as stored |
| **Restart between games** (killed during a desk segment) | the next game starts clean, its count complete from 0:00 |
| **Restart during a pause** (40 s gap) | still `paused` at the same clock after the restart, then running; kills kept; count marked incomplete, since a pause on screen before and after does not show the game stood still in between; no clock event |
| Without `--resume` | a new session with its own ID and timeline; the stored one untouched |
| Refusals | nothing stored; another device, by default and by name; a stream session from a device; a file; `--fresh`; over 30 minutes old (and never an older session instead); clock set back with nothing to measure by. The source is not opened in any of them |
| Clocks | wall clock set back by more or less than the gap; reboot; both unusable; a session stored by earlier code |
| Durability | after each processed frame another connection finds it on disk |
| Start-up buffer | order, bound and drop count, a failed source, the gap taken from the frame read soonest |
| Graph | history after a restart equals the uninterrupted one; stored frames are sent to nobody again |

On the code before this change (`ead0246`) all 27 fail or cannot run
(`data/eval/resume/tests_on_ead0246.txt`). Two of them describe behaviour that did not change
(the default new session, and part of the durability test); they fail there only because their
set-up uses the new store methods.

Whole suite: 1,031 passed (1,004 before, plus these 27). `ruff check` and `ruff format --check` clean.

## 5. What did not change

- **Without `--resume`:** a device or stream start is a new session with its own ID, read
  through the same newest-frame-only path as before. Two things do differ for every run: the
  commit per frame (section 2), and one `meta` row per live session with the capture clocks,
  plus one with its origin.
- **A file resume** now also puts the probability history back in the service.
- **The seven 1080p scans** do not run through any changed code (`eval/cv_eval.run_engine`
  uses the engine, not the pipeline, the sources or the new store methods). Run anyway with the
  part 1 method: 81,438 ticks, with and without the registry, model v6, before and after this
  change: 0 differences (`data/eval/resume/compare_new_v6_resume_v6.txt`).

## 6. Limits and what was not tested

- **No real camera, no OBS.** The simulated feed is a stream read by ffmpeg, not a capture
  device read by OpenCV. Not shown: how long a virtual camera takes to open again, whether its
  index is the same after a restart of OBS, whether macOS asks for permission again, and that
  `DeviceSource` behaves in the start-up buffer as in the test (it is the same iteration, in a
  thread, as the path used today). The first frame of the test feed arrived 2.8 to 3.2 s after
  launch, most of it ffmpeg probing the stream; a device has no such step.
- **One game, one machine, four analyzers at once.** Start-up times were measured under that
  load.
- **Start-up no longer grows with the session** when the saved state is used (section 7). It
  still does in a full replay (about 9 to 13.5 ms a stored frame), the fallback when the code,
  the registry, the corrections, the model or the settings changed since the state was saved.
- **During catch-up the overlay is behind.** The waiting frames are published as they are
  processed, each with its own game clock: up to 22 s old for about 2 s in the test.
- **Nothing is shown between the restart and the first processed frame** (7 to 25 s in
  the test): the service is up after about 3 s but has no state yet and reports `idle`, "no
  snapshot received yet", for which the overlay's text is "Waiting for match". Read from the
  code, not looked at in a browser.
- **A person is slower than 12 s.** Restarted by hand, the gap will nearly always mark the
  kill count incomplete; D49 then gives the probability. Only an automatic restart keeps it.
- **Stream sources** are placed by the game clock on screen, not by the measured gap (section
  8). Tested with a local HLS playlist, not with a real platform.
- **A wall clock set back with a reboot or sleep in between** by less than the gap is not
  detected: the gap comes out short. Set back by more, the resume is refused.
- **Two analyzers on one session** are not detected; both would write.
- **Not tested in the real process:** a restart during a pause, between games, or across the
  end of a game (covered by the tests in section 4 only); 2 fps; a kill during the rebuild or
  during catch-up (the rebuild is one transaction and each new frame its own, but no test kills
  there).
- The overlay page in OBS across the restart was not looked at (its reconnect was tested in
  Chromium earlier; `/history` after a resume is covered by a test of the service object, not
  through HTTP).

Scripts and raw output: `data/eval/resume/` (git-ignored).

## 7. Resuming from a saved state (added in review, 2026-12-21)

Sections 1 to 6 describe the first version, which replayed the whole session. Now a live session
saves the analyzer's state (engine, structure tracker, minimap choice; about 60 to 125 KB, 2 to
4 ms) every 20 frames, in the frame's own transaction, one row per session (`checkpoints`).
`--resume` loads it and reads only the frames stored after it. Each of those was committed
together with the rows derived from it, so nothing is written again.

The state is a function of the stored frames, the code, the registry, the corrections and the
settings. It is used only if all of those are unchanged; if not, if it cannot be read, or if the
session had ended, the whole session is replayed as before. Loading accepts only the analyzer's
own classes.

| Check | Result |
|---|---|
| Seven 1080p scans joined into one session (40,712 frames, 11.4 h, 12 games, minimap, model v6), dropped at 120 random frames and resumed each time | every row of matches, events, snapshots, predictions and observations equal to an uninterrupted run (wall times and latency aside) |
| Restoring at those 120 points | median 0.04 s, max 0.1 s |
| At the end of that session | saved state 0.05 s, full replay 331 s |
| Real process on a stored 10.5 h session (37,473 frames), fed the week 57 relay, started three times, SIGKILL between | first new frame stored 3.0 to 3.4 s after launch, feed unread for 2.9 to 3.9 s |

The graph differed at 11 of the 120 points: after a resume it also has the running game's first
13 points, from before its match ID was read, which a live graph drops when the ID appears.

Tested with OBS later: [obs-restart.md](obs-restart.md). A code update during a broadcast makes the next resume a full
replay, with the old limits. Scripts: `data/eval/resume/checkpoint_check.py`, `long_process.py`.

## 8. Corrections after the Claude review (2026-12-21)

[Review](../reviews/live-intelligence-claude-r1.md); findings and answers in the review log.

**A stream starts again some segments back.** Its first frames after a quick restart show seconds
that are already stored. Stored again as new, they set the game clock back, and from 4 s back the
engine took the rest of the game for a replay; other restarts were refused as "clock set back".
Clocks cannot settle it: a first fix that measured when each frame was shown failed on the real
process, because a stream's delay can differ between two runs. The game clock on screen decides now
(`pipeline.Rejoin`, streams only): frames up to the last stored game second are left out, and the
first one past it follows by the game time between them. A reading counts only when at least three
of the last ten, and more than half, run together; one that is behind, or further ahead than the
time that passed allows, is not believed in the stream's first 30 s (review r2 A). With no
game on screen, another game's clock, or no readable clock for 30 frames, the measured gap is used.

| Five restarts of the real process on a local HLS playlist (5 s segments) | Before | After |
|---|---|---|
| Went on with the game at the first attempt | 0 | 5 |
| Game clock across the restart, where the report gives it | back by 7 to 8 s | forward by 1 to 2 s |
| Frames taken for a replay | up to the end of the run | 0 |

(Before: the reviewer's run, by the same script with shorter runs.)

**A frame's rows are now written all together or not at all** (a savepoint per frame), so an
interrupted write cannot leave a frame without its events, which the saved state would never repair.
**The saved state also depends on the data files** beside the code (minimap geometry and the
others) and on `db/store.py`.

The reviewer's trial (r2): a restart after every in-game frame of the 12 stored games, 8 and 14 s
back, 45,710 in all; the engine was then run on for 260 frames in the cases where a stored frame
was placed as new.

| Outcome | Two readings (f53a7b2) | Now |
|---|---|---|
| Stuck in replay to the end | 24 | 0 |
| More than 3 extra replay frames | 153 | 32 (at most 11) |
| Only the kills differ | 26 | 2 |
| Over 12 new seconds left out (kill count incomplete) | not reported | 154 (0.3 %) |

A stream session that had ended is placed the same way, and stays ended if only stored seconds
come. While frames are left out the service reports `idle`, so the launcher does not take the
analyzer for hung. Left as it is: with an unreadable clock up to 30 frames are left out.
