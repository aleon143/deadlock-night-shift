# Claude review r2 of the r1 fixes and `dlns_live.live` (f53a7b2)

By the same independent Claude reviewer (Opus 5.6, read-only), not Codex. Verbatim report, 2026-12-21.

Round 2 review of `git diff 6f36731 HEAD` (f53a7b2). Findings 2 and 3 are resolved. Finding 1 is partial: normal restarts now work, but there are two remaining ways to break it. The launcher has three new P2s. I found no P1.

The repo is untouched (`git status` clean) and I stopped every process I started. The suite gives 1,077 passed and `ruff check` is clean. Scripts are in `/private/tmp/claude-501/s/648846633317/scratchpad/review/`.

## Verdicts on round 1

| Finding | Verdict | Evidence |
|---|---|---|
| 1. P1, stream shows stored seconds again | **Partial** (now P2, see A and B) | `cyc.py` on the real process, port 8791: 5 of 5 restarts resumed at the first attempt. The clock went 148->150, 175->176, 210->211, 240->241 and 270->271, with no `replay` frame. |
| 2. P2, half-written frame | **Resolved** | My interrupt test now stores the same deaths (2 of 2) by saved state and by full replay. `whole_frame` also undid only its own rows when a transaction was already open. I read the live and file paths and found no commit inside the savepoint. |
| 3. P2, data files not in the key | **Resolved** | Editing `minimap_model.json` in a copy of the package changes the digest. |
| Note: backlog | Resolved | My slow-consumer test now leaves the backlog and reaches the newest frame. |
| Note: key outside the guard | Resolved (by reading) | |
| Note: `model.md` | Resolved | |

## Open findings (all P2)

### A. `Rejoin` can still turn the rest of a game into a replay after a misread clock or a highlight
**Where:** `src/dlns_live/pipeline.py`, `Rejoin.place`.

Three ways in:
- **One reading far behind.** `gain < -BACK_MAX_S` places the stream at once, with no second reading. A single misread among the repeated seconds is enough.
- **Two agreeing readings ahead.** They are believed even when they need far more time than has passed. On real scans a 5 is read as a 6 for several seconds (334, 335 read as 394, 395), so the second reading confirms the error.
- **A highlight inside the repeated seconds.** Its clock is taken for another game, and the live seconds that follow are stored again.

**Evidence, engine only** (`test_r2.py`, stored clock 1799, stream starts at 1788):
```
None                {'in_game': 1188}               ends in_game  finished_ids set()
{3: 181}            {'replay': 1194, 'in_game': 3}  ends replay   finished_ids {112691800}
{3: 1850, 4: 1851}  {'replay': 1193, 'in_game': 3}  ends replay   finished_ids {112691800}
```

**Evidence, real readings** (`rejoin_real.py`, `rj2.py`). I simulated a restart after every in-game frame of the 12 stored games, starting 8 or 14 s back: 45,710 trials. I ran the engine 260 frames past the 818 most suspicious ones.
- 24 ended stuck in `replay` where the uninterrupted run was live.
- 153 had extra replay frames, up to about 126.
- 26 ended with different kills only.
- That is about 0.4 % of restarts. Many are neighbouring frames of the same event.

| Killed after frame | Clocks read at the restart | Result |
|---|---|---|
| 5147 | 1010, **780**, 1021 | 82 replay frames instead of 6; kills 18-11 instead of 19-12 |
| 24313 | 394, 395, 336, 337 | stuck to the end; kills 2-2 instead of 8-9 |
| 7903 | highlight at 667-673 | 126 replay frames; kills 16-8 instead of 17-9 |

**Smallest fix:**
- Require two consecutive agreeing readings for the backward case too.
- Reject a forward placement that is later than the estimate by more than a segment delay (about 30 s).
- While a steady clock is behind the stored one and the stream is still within its first 30 s or so, keep leaving frames out, unless the screen shows another match ID.

### B. A resumed stream session that had ended can overwrite stored frames, or fall into the old replay trap
**Where:** `pipeline.py` `rejoin()` returns early when `_continuing_finished`; `run.py` `resumed_offset(..., may_overlap=True)` still allows a negative gap.

**When:** plain `run` on a stream marks the session ended on any clean end of the source. `--resume` then gets no placement at all.

**Evidence** (`test_r2.py::test_finished_overlap`, stored clock 0-299, stream restarts at 290):
```
estimate 9 s back:    stored frames overwritten 10
estimate 3 s forward: 'replay' 78 of 80 new frames, last state stays at 299
```
The overwrite is new in this commit. Before it, the gap was never below one frame period. It contradicts contracts §7 ("a new frame never overwrites a stored one"). live-resume.md §8 says ended streams are "not placed this way", but not that data is overwritten. `dlns_live.live` avoids this through `--keep-open`.

**Smallest fix:** use `Rejoin` here too, and treat a left-out frame as "no new frame yet" in `run`'s continuation branch. At the least, pass `may_overlap=False` for an ended session; that stops the overwrite but not the trap.

### C. The launcher never stops after an HLS broadcast ends, and can keep storing its last seconds as new
**Where:** `src/dlns_live/live.py`, `Supervisor.run` ("ended" branch) and `comes_back`.

**What happens.** When the broadcast ends, the playlist stays up with an end marker. The probe gets a frame from it, so "it came back" is true at once. The analyzer reads the same last segments, ends, and is started again. `worked = True` resets every counter, so neither the 5-minute limit nor the backoff applies.

**Evidence** (`endlist.py`, real `dlns_live.live`, port 8792, local playlist that ends):
- **Ending in a game:** a restart about every 6.5 s until I stopped it (last start 40.9 s after the last stored frame). No duplicate rows, because `Rejoin` leaves them out.
- **Ending outside a game** (the normal end of a broadcast): the same seconds are stored again on every round:
```
run 1   32 frames     0.0 -  64.0 s
run 2   35 frames    65.0 - 103.0 s
run 3   35 frames   106.0 - 144.0 s
run 4   35 frames   146.5 - 184.5 s
run 5   (stopped by me)
```
Each round renews the session's age, so the 30-minute limit never applies either. obs.md and D53 say an ended stream has 5 minutes to come back; for this case that is not so.

**Smallest fix:** keep one deadline across consecutive "ended" results, and clear it only after a run has gone on for clearly longer than a playlist window in real time.

### D. Closing the terminal leaves the analyzer running with no supervisor
**Where:** `live.py`, `start_new_session=True` with handlers only for SIGINT and SIGTERM.

SIGHUP, or a SIGKILL or crash of the launcher, ends it without its `finally`. The child is in its own session, so it lives on, holding the camera, the port and the session.

**Evidence** (`endlist.py ... hup`):
```
supervisor exit -1
analyzers left: ... -m dlns_live.run ... --port 8792
frames stored by it in 6 s 4
```
The next launch on the same port fails its check. On another port there would be two analyzers on one source. obs.md does not mention any of this.

**Smallest fix:** handle SIGHUP like SIGTERM, and let the child stop when its parent is gone (a parent-pid check, or a pipe from the launcher that closes).

### E. `live ... -- --source-id <name>` is never recovered after a crash
**Where:** `live.py` `command()` appends `args.rest` after its own `--source-id`; `next_start` looks at `self.session`, which then never has frames.

obs.md documents `--source-id` as the way to name a session, and the launcher's help says options after `--` go to `run`. The first start works. After a crash, every start is made without `--resume` and is refused, forever.

**Evidence** (`rest.py`, using the real `Supervisor` and `run`):
```
start 2 resume False
source finals already has 1 stored frames from an earlier capture. Drop --source-id ...
the analyzer stopped with code 1; starting it again     (same for starts 3, 4, 5)
```
**Smallest fix:** give `live` its own `--source-id` and use it as `self.session`. Refuse options in `rest` that the launcher sets itself (`--source-id`, `--resume`, `--fresh`, `--db`, `--port`, `--source`).

## Below P2
- **Held frames and the stall limit.** If a resumed stream first shows a break (published) and then a highlight behind the stored clock, `Rejoin` publishes nothing for more than 20 s, so the launcher would kill it. In my test it was silent for 60 frames. I did not run this on the real process.
- **A second Ctrl-C** during the 10 s gentle stop would skip the kill of the process group. This matters only if the analyzer hangs. From reading, not reproduced.

## Checked, nothing found
- **`Rejoin`, by reading and in the trials:** pauses, breaks, a new game or scoreboard in the gap, an unreadable clock, and a second restart before frames are placed. Left-out frames change neither `_n` nor the saved state.
- **6 s device stall limit against slow readers:** the slowest frame I measured was 2.3 s, on draft panels across four VODs.
- **Launcher, by reading:** the frozen-analyzer path, giving up a session after three failed resumes, sessions over 30 minutes old, and a source that is off. SIGTERM left no process behind on the real launcher.

## Not checked
- A real camera, OBS, or a real YouTube or Twitch playlist.
- The obs.md timings (4-5 s after a kill, 24 s after a freeze, 8 s after the feed came back). I did not repeat them.
- A full disk or a locked database during a savepoint.
