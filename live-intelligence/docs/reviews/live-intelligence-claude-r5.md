# Review of 2960ba4..49f4b60 (Windows port, second text reader)

No P0 or P1 found. There is one P2 and five P3. macOS behaviour has not regressed in anything I ran or read.

## Findings

### 1. P2: the 5 s hang limit was tuned on this Mac, and a slower PC will restart a healthy analyzer at the draft screen
**Where:** `src/dlns_live/live.py:52` (`STALL_S["device"] = 5.0`), `vision/extra_readers.py` `_draft`, `docs/windows.md` "The test on a real PC".

**What is wrong:** The first draft-panel read blocks the frame loop, so nothing is published while it runs. D53 chose 5 s because that read took 4.36 s through OBS on this Mac. That leaves a 15% margin, and the limit is now applied unchanged to unknown Windows PCs that are also encoding in OBS. The portable reader narrows it further. A scoreboard read can fall on the same non-HUD frame, and it costs about 0.5 s against Apple's 0.1 s.

**Failure scenario:** On a PC about 15% slower than this M1 Pro, the first draft of the show appears and the launcher says "published nothing for 5 s". It then kills a working analyzer, and the card is gone while it restarts. This is round 4's finding #2 again, on slower hardware.

It should happen about once per show, not in a loop. After a restart the first draft read falls before the first publish, where the long start limit applies. Later reads are faster because the templates are cached.

**Evidence:**
- Reproduced: `read_draft` on synthetic full panels on this Mac took 3.0-3.5 s for the first read and 1.7-2.1 s for later ones. More OpenCV threads did not help.
- Reproduced: I ran the real `Supervisor.watch` on a fake clock. First reads of 3.5 s and 4.36 s pass. A first read of 5.6 s is declared hung while running, and passes after a restart.
- Inferred: that a given Windows PC is slow enough.

**The guide would not reveal it.** `windows.md` step 5 asks for "a game for 15 minutes or more". It never requires a draft panel or a post-game scoreboard, which are the slowest reads and the ones the new reader affects.

**Suggested fix:**
- Warm up the draft templates at start-up (read a dummy panel before serving), or let the analyzer report "busy on a frame" separately from `published`. Raising the limit costs the kill count.
- Add to the PC test: include one draft and one match end, and check that the launcher printed no restart.

### 2. P3: `--check` says the portable reader is ready without loading a model
**Where:** `live.py` `check()` (`text_reader(name)`), `vision/rapid.py` `_recogniser`.

**What is wrong:** RapidOCR 3.10.1 loads its models lazily, on first use. `RapidReader()` only builds the wrapper. The recognition model loads on the first text field. The detection model loads at the first scoreboard, in the middle of the show.

**Failure scenario:** A model file is missing or damaged (partial install, antivirus quarantine). The check prints `ok text: reader portable ready`. On first use RapidOCR then tries to download the file from modelscope.cn, or raises, and the analyzer crashes. If only the detection model is bad, this happens at the end of the first game.

**Evidence:** Reproduced.
- After construction, `text_det` and `text_rec` are both `None`. After ID reads the detection model is still not loaded.
- With an empty model folder and the downloader stubbed, `text_reader("portable")` succeeded. The first read then raised at the download call.
- Not a problem in a healthy install: both models are in the package, and first-use loading costs only about 0.1 s here.

Related: the check always tests the default reader, even if `-- --reader ...` selects another.

**Suggested fix:** In `_recogniser()`, run one tiny recognition and one detection. That also moves the load out of the show.

### 3. P3: closing the console window does not reliably give the analyzer its 4 s to clean up
**Where:** `process.py` `_break_as_ctrl_c`, `CLOSE_WAIT_S`.

**What is wrong:** The handler assumes the interpreter lives until it returns. In a virtual environment the interpreter is a child of the `python.exe` trampoline.
- The trampoline's handler returns TRUE for every console event, and Microsoft documents that for a close event the system then terminates that process.
- The trampoline's job object has `KILL_ON_JOB_CLOSE`, so the real interpreter is killed with it.

Even without that, the launcher disappearing makes `stop_with_parent` raise a second Ctrl-C about 1 s into the clean-up.

**Failure scenario:** The operator closes the window. The analyzer may be killed before it closes the session. The harm is small, because every frame is committed and nothing should be left running.

**Evidence:** The parts are documented: `uv-windows/src/ctrl_handler.rs` and `job.rs`, CPython `PC/launcher.c:750-788`, and Microsoft's HandlerRoutine page. The combined outcome is inferred. No test covers a window close.

**Suggested fix:** Correct the comment and don't rely on the grace period. Make the parent watcher skip its interrupt if one was already raised. Add "close the window; nothing of ours is left; `--resume` works" to the PC test.

### 4. P3: the "wait in steps" fix is not where the main thread waits
**Where:** `video/source.py` `LiveBuffer.__iter__`; the real wait is `pipeline.py` `_latest_only`, `q.get()`. Also `LiveBuffer.wait_first`, up to 60 s.

**What is wrong:** In a live run `LiveBuffer` is iterated by the pump thread. The main thread blocks in `q.get()` with no timeout. On Windows, CPython lock waits cannot be interrupted (`thread_nt.h`: "lock acquires are uninterruptible").

**Failure scenario:** A stream stalls and the launcher is killed. The analyzer cannot react to its own interrupt and is ended by `os._exit(1)` after 10 s. A normal Ctrl-C is probably fine, because ffmpeg gets the same Ctrl-Break and its exit wakes the queue. The 10 s fallback bounds the damage.

**Evidence:** Documented in CPython source and by code reading; not run on Windows. The CI test stops an analyzer whose stream is still delivering frames, so it would pass either way.

**Suggested fix:** Use `q.get(timeout=0.5)` in a loop, and the same in `wait_first`.

### 5. P3: `--cameras` can list a device that is not a camera
**Where:** `video/source.py` `parse_cameras`.

**What is wrong:** ffmpeg prints video devices, then audio devices, in one list. An audio device it cannot query is also marked `(none)`, which the pattern accepts as a camera.

**Failure scenario:** A busy microphone appears as `device:N`. It comes after all the cameras, so real camera numbers do not shift. Choosing it only fails to open.

**Evidence:** Documented in FFmpeg `libavdevice/dshow.c`. Not reproduced.

**Suggested fix:** List `(none)` entries with a "?" note, or read the device category from the "Alternative name" line.

### 6. P3: Visual C++ runtime missing from the Windows set-up steps
**Where:** `docs/windows.md` "Set up".

**What is wrong:** ONNX Runtime's install page requires the Visual C++ 2019 runtime or later on Windows. GitHub's runner is not a fresh PC, so CI does not prove a fresh PC has it. Without it, `import onnxruntime` should fail. `--check` would then say FAIL, but without naming the cause.

**Evidence:** The requirement is documented; the failure on a fresh PC is inferred. OBS may already install the runtime; I did not check.

**Suggested fix:** One line with the redistributable link.

## Checked and found sound

**Tests**
- On this Mac, 102 tests pass: `test_live`, `test_live_whole`, `test_rapid`, `test_postgame`, `test_live_resume`. I did not run the full suite.
- Windows CI at 49f4b60: 1,123 passed, 3 skipped, as PROGRESS.md claims. The failure at f69bdbe was a 13 ms clock step against a 10 ms tolerance; the new 50 ms tolerance does not weaken those tests.

**`process.py`**
- Job structure layout, argument types and handle lifetime are right. Nested jobs work with the trampoline's silent breakaway.
- The parent handle is held open, so PID reuse is covered.
- In CPython 3.12, `os.kill` with Ctrl-Break fails cleanly with `OSError`.
- `raise_signal(SIGINT)` from another thread does wake a sleeping main thread.
- macOS: process group kill, SIGHUP/nohup and launcher-gone behaviour are kept.

**Camera numbering**
- ffmpeg and OpenCV (4.x and 5.x source) enumerate the same DirectShow category in the same order. The numbers can be trusted, except for a device whose properties cannot be read.
- DirectShow reads time out after 1 s, so a dead camera fails instead of blocking.

**`rapid.py` and `postgame.py`**
- The shared recogniser is called only from the frame loop, and each call sets all three mode flags.
- I degraded the scoreboard fixture. Noise, 720p, heavy JPEG and a 6 px shift read identically. Blur gave no reading. Dimming lost only the faction colour, which the engine ignores. No case gave a wrong winner or ID.

**Workflow**
- Read-only token, own concurrency group, path filter, no secrets. It does not touch the dashboard's CI or its required checks.

**Guide**
- Copying only `models\v6` works: without a `current` link the newest model is used.

## Could not check
- Anything on real Windows: OBS, its Virtual Camera, processor load, window close, speed.
- Whether a relaunch right after Ctrl-C can report the port in use. Microsoft documents such a delay when the *closed* socket used `SO_EXCLUSIVEADDRUSE`. Here only the checking socket does, so I expect no problem. Worth trying in the PC test with the OBS overlay connected.
- The accuracy figures in `text-readers.md`; I did not re-run those measurements.
- `.agents/skills/dlns-review` is not in this worktree, so I used your brief as the rubric.

## Verdict
**Sign off for macOS and for keeping the port on the research branch.** **Not signed off for a Windows broadcast** until #1 is fixed, or the PC test (extended with a draft and a match end) shows no false restart. #2 is a small fix worth making before that test, so that `--check` means what it says.

The repository is unchanged. My scripts and downloaded sources are in `/private/tmp/claude-501/s/648846633317/scratchpad/review5/`.
