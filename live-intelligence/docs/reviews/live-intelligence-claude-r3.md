# Claude review r3 of the r2 fixes (2a490a4)

By the same independent Claude reviewer (Opus 5.6, read-only), not Codex. Verbatim report, 2026-12-21.

Round 3 review of `git diff f53a7b2 HEAD` (2a490a4). A, B, E and both notes are resolved. C and D are partial. The diff introduces two new P2s in the launcher, one of which is why D is partial. I found no P1.

The repo is untouched and I stopped every process I started. Scripts are in `/private/tmp/claude-501/s/648846633317/scratchpad/review/`.

## Verdicts

| Item | Verdict | Evidence |
|---|---|---|
| A. Misread clock or highlight at the restart | **Resolved** | Both misread cases in `test_r2.py` now give 1,188 of 1,188 frames `in_game`, with nothing in `finished_ids`. The 45,710 trials on real readings give 0 stuck in replay. |
| B. Ended stream session | **Resolved** | 0 stored frames overwritten, 370 frames in the end, no replay, last clock 369, in both cases. |
| C. Launcher never stops after the broadcast | **Partial** | With an end marker: "the broadcast is over: done", no second run, no duplicates. Without one it still loops, see below. |
| D. Orphaned analyzer | **Partial** | Real process, SIGHUP: nothing left. Launcher killed with SIGKILL: the analyzer stopped. Terminal closed (pty): storing stopped. The watchdog still fails if its output is gone too, see new finding 1. |
| E. Session named after `--` | **Resolved** | Checked by reading and through the new tests: `--source-id` is now the launcher's own option, and the options it sets are refused after `--`. I did not rerun `rest.py`: it builds the old command line by hand. |
| Note: silent while frames are left out | Resolved | An `idle` state is published for each left-out frame (code and new test). |
| Note: second Ctrl-C | Resolved | By reading. |

### What is left of C (P2, not introduced by this diff)
**When:** the encoder or server stops without writing an end marker. The playlist stays up, frozen.

ffmpeg then does not end; it waits. The run finishes as "published nothing for 20 s", not "ended", so neither the end marker nor the 5-minute deadline is looked at. The next run reads the last segments again, and outside a game it stores them as new.

**Evidence** (`end3.py ... frozen`, real launcher, port 8792):
```
run 1  14 frames    0.0 -  34.0 s
run 2  15 frames   45.9 -  59.9 s
run 3  15 frames   81.7 -  95.7 s
run 4  15 frames  129.3 - 143.3 s
run 5  15 frames  161.9 - 175.9 s   (I stopped it here)
```
obs.md's "a stream that ends has 5 minutes to come back" does not hold for this case.

**Smallest fix:** for a stream, apply the same deadline to stalls: start it at the first stall or end, and clear it only after a run of at least `BACK_S`.

## New P2s in this diff

### 1. The watchdog dies on its own message when the output is gone
**Where:** `src/dlns_live/run.py`, `stop_with_parent`.

It prints "the launcher is gone: stopping" before it sends SIGINT. If the terminal or pipe went away with the launcher, `print` raises, the thread ends, and the analyzer keeps running. An example is an IDE or terminal whose whole process tree is force-killed.

**Evidence** (`orphan.py`, the real function in a child process):
```
pipe child still running 6 s after the launcher
tty child still running 6 s after the launcher
```
**Smallest fix:** wrap the print in `contextlib.suppress(Exception)`, or send the signal first.

### 2. A cut-off playlist reply crashes the launcher
**Where:** `src/dlns_live/live.py`, `playlist_over`, which catches only `OSError` and `ValueError`.

`http.client.IncompleteRead` and `BadStatusLine` are neither. The function runs right after a stream ended, which is when a server is most likely to answer badly. The launcher then exits with a traceback, instead of waiting for the stream to come back.

**Evidence:**
- `trunc.py`: a chunked reply that is cut off raises `IncompleteRead(0 bytes read)`, and a non-HTTP reply raises `BadStatusLine`.
- `sup.py`: the same reply through the real `Supervisor.run` ends it with that traceback.

**Smallest fix:** catch `Exception` there; the docstring already says "False when in doubt".

## Claims checked
- **live-resume.md §8, trial table:** I get the same numbers: 0 stuck, 32 with extra replay frames (at most 11 extra), 2 where only the kills differ, 154 with over 12 seconds left out.
- **Same trials at 0 and 25 s back:** also 0 stuck. 23 had extra replay frames (at most 21) and 2 had only different kills.
- **obs.md, closing the terminal and a killed launcher:** confirmed on the real process, apart from new finding 1. In one of three terminal-closing runs, one process was still there after 8 s. I did not identify it; it is within the 10 s stop wait, and two repeats left nothing.
- **obs.md timings** (4-6 s, 25 s, 9 s): not repeated.

## Below P2
- **`nohup` no longer protects the launcher.** It installs a SIGHUP handler even when SIGHUP was ignored, so it stops when the terminal closes (reproduced in `pty3.py`). Install it only if `signal.getsignal(SIGHUP)` is not `SIG_IGN`.
- **`Rejoin` limits count frames, not seconds.** At 10 fps and above, `HOLD_MAX` and `UNREADABLE_MAX` run out before the repeated seconds have passed (`fps.py`). From 0.5 to 5 fps the placement was right in every case I tried.
- **One flaky test.** `test_an_analyzer_stops_when_its_launcher_is_gone` failed once in the full suite (1 failed, 1,096 passed) while I had other jobs running. It then passed 5 of 5 alone. Its 20 s budget is probably too short on a loaded machine.

## Also checked, nothing found
- Pauses and new games in `Rejoin`.
- Left-out frames while an ended session is continued.
- `last_snapshot` in the saved state.
- The end deadline and backoff for streams that do end.

## Not checked
- A real camera, OBS, or a real YouTube or Twitch playlist.
