# Review of b2ebab9..74d84a2 (round 6 fixes, Windows package, "Experimental" label, documentation), round 7

**Verdict.** Fit for the supervised test on the real PC; I found no P0 or P1. Fix findings 1 to 4 before the first show. If the Windows user name on that PC has an accent or other non-ASCII character, fix finding 2 before the test too, because the analyzer would probably crash in every game. All nine round 6 findings are fixed; #3 leaves one narrow gap (finding 5). The background model's scoring did not change after the freeze, apart from the documented calibration check.

All runs used HEAD `74d84a2` on macOS. Nothing here was run on Windows. "The package" means the existing `data/package/night-shift-live.zip` (built from `74d84a2`), unpacked outside the repository and installed with `uv sync --locked --no-dev`. My scripts are in `/private/tmp/claude-501/s/648846633317/scratchpad/review7/`. I deleted the unpacked package and the database copies some of them need.

## Findings

### 1. P2: the operator's table sends them the wrong way for the two likeliest faults
`docs/use/show-day.md:60`, `docs/use/obs.md:41-45`; cause in `src/dlns_live/pipeline.py:724-736`

**What is wrong**
- The table says *Signal lost* means "The virtual camera stopped: start it again".
- A stopped OBS camera still delivers a picture, OBS's logo. `docs/reports/obs-restart.md` says so under "Found", item 1. The card then says **Waiting for match**, and no row of the table covers that during a game.
- During a game, *Signal lost* appears when the game clock has been unreadable for more than 5 s, while the camera is fine. `obs.md:45` ("No new picture for 5 seconds") is incomplete for the same reason.

**Failure scenarios**
- **Long fight:** the clock is unreadable for 6 s and the card says *Signal lost*. The operator follows the guide and restarts a working camera. If that takes 12 s or more, the kill count is incomplete for the rest of the game. The rehearsal report mentions clocks unread "for up to 7 s at a time".
- **Camera really stopped:** the card says *Waiting for match*, and the guide does not say what to do.

**Evidence**
- **Reproduced** on macOS with the package on recorded footage:
  - `off.py`, a still logo-like picture after game frames: `idle / no game HUD on screen / unknown` on all 15 frames. The overlay shows that as "Waiting for match".
  - `clock.py`, only the clock blacked out: `stale / no trusted game clock` from the 6th second until the clock returned. The overlay shows that as "Signal lost".
- **Suspected:** that the camera on Windows also shows a placeholder when stopped.

**Fix**
- Add a row: "*Waiting for match* during a game: is the virtual camera started, and does it show the clean scene?"
- Change the *Signal lost* row: "Normal for some seconds in a fight. If it stays, look at the debug page."
- Correct `obs.md` in the same way.

### 2. P2: a non-ASCII character in the folder path probably crashes the analyzer in every game
`src/dlns_live/vision/killfeed_compact.py:134, 142`

**What is wrong.** Two small template images are loaded with `cv2.imread(path)`. OpenCV opens the file with plain `fopen`. On Windows that normally cannot open a path containing characters such as `é` or `ü`, and `imread` returns nothing. The code then raises `FileNotFoundError` while reading a game frame, not at start.

**Failure scenario.** The user folder is `C:\Users\José`, and the guide says to unpack there. Setup says READY and every check says `ok`. At the first frame with the game HUD the analyzer stops, and the launcher restarts it again and again. There is no number all evening.

**Evidence**
- **Reproduced** (consequence only): with `cv2.imread` returning `None` (`imread.py`), the run ends with `FileNotFoundError: .../killfeed_compact_arrow.png`.
- **Read in code:** `fopen(filename.c_str(), "rb")` in OpenCV's `loadsave.cpp` at tag 5.1.0, the installed version. The launcher's restart loop.
- **Suspected:** the behaviour on a real Windows PC.

**Fix.** Use `cv2.imdecode(np.fromfile(path, np.uint8), ...)` in both places, and in `draft.py:120`. Load the two templates when the reader is built, so that a failure shows before the show. Run the CI package job in a folder such as `C:\é x`.

### 3. P2: the draft reader is missing from the package
`scripts/make_package.py:19`; `src/dlns_live/vision/draft.py`, `default_card_dir`

**What is wrong.** The reader needs the hero cards in `data/assets/heroes` of the dashboard repository, one level above the project (4.7 MB). Neither the ZIP nor the web setup copies them.

**Failure scenario**
- At every start on the PC the black window shows a line like the one below. The guide says every line should be `ok`.
- Picks and bans are never read or stored there. `docs/how-it-works/broadcast.md:47` says they are.
- The rehearsal on the Mac read draft panels, so it did not test what the PC will run. The PC test cannot measure the slow draft read that the launcher's 30 s limit was made for.
- The win probability is not affected.

**Evidence: Reproduced** with the package:
```
reader 'draft' not available: [Errno 2] No such file or directory: '.../zip1/data/assets/heroes'
```

**Fix.** Put the cards in the package and point `DLNS_HERO_CARDS` or the default path at them. Or leave the draft reader out on purpose, without the message, and say so in the documents. Either way, add a test that all four extra readers load from an unpacked package.

### 4. P2: neither READY nor CI shows that the installed program can start
`windows/setup.ps1:28-34, 65-66`; `.github/workflows/live-intelligence.yml:36-38, 64-68, 84-85`; `docs/use/windows.md:9`

**What is wrong**
- **Setup** says READY when `models\v6\manifest.json` exists. It loads neither the model nor a reader.
- **Visual C++ runtime:** the result of its installation is not checked. Any installed version since 2015 counts as present.
- **CI** checks the package only up to "no OBS Virtual Camera found". `live.py` answers that before any check runs, so the job never loads the model (it is `{}`), the minimap, the text reader or the extra readers from the package. Finding 3 went unnoticed that way.
- **The runner is not a new PC.** Its log shows a preinstalled Python 3.12.10 and "the Visual C++ runtime is here". uv's Python download and the runtime installation are therefore not tested.
- **"Every command of the manual guide"** is not quite true: the last block, the start itself, is not run.

**Failure scenario.** The operator declines the permission question, or the PC has an old runtime. Setup says READY. The failure comes later, at the first start, as `FAIL text` or a Python traceback. `show-day.md` has no row for either.

**Evidence: Read in code** and in the log of CI run 51238190376. **Suspected:** that the pinned onnxruntime 1.32.0 fails with an old runtime.

**Fix**
- Let setup load the model and all readers, without a camera, and say READY only if that works.
- Run the same command in the CI package job. A small valid stand-in model would do.
- Check the runtime's version, or always offer the current one.
- Add a `FAIL` row to `show-day.md`.

### 5. P3: one unanswered request during a slow read still kills a healthy analyzer
`src/dlns_live/live.py:201-206, 278-281`

**What is wrong.** If `/health` takes more than 2 s once, the answer counts as "not reading slowly". When more than 5 s have passed since the last state, the launcher ends the analyzer at once. Round 6 named this under #3. The race it reproduced is fixed; this part is not.

**Failure scenario.** On a PC busy with encoding, a draft or scoreboard read takes 8 s and one request is late. The analyzer is restarted for nothing.

**Evidence: Reproduced** in simulation with the real `Supervisor` and `one_answer` (`race7.py`, 1,000 poll phases):
```
one 6 s read:                              0 of 1000 killed
12 s read, one late answer 7 s in:       962 of 1000 killed ("published nothing for 9 s")
```
How often a request is that late on the PC is unknown.

**Fix.** Require two unanswered requests in a row after an answer that said `slow_read`.

### 6. P3: `-Resume` after a practice run looks in the wrong database
`docs/use/show-day.md:65`; `windows/start.ps1:42-43`

**What is wrong.** Practice sessions are stored in `practice.sqlite`. The table gives only `.\2-start.cmd -Resume`, which looks in `live.sqlite`.

**Failure scenario.** The window is closed during the two-hour test. The documented command answers `not started: nothing to resume`.

**Evidence: Read in code.**

**Fix.** Add "in practice: `-Practice -Resume`". The launcher's own hint ("the same command with --resume") should also name `-Resume` on Windows.

### 7. P3: started from inside the ZIP, the window closes without a message
`scripts/make_package.py:61-62`

**What is wrong.** Windows Explorer usually unpacks only the clicked file to a temporary folder. `windows\setup.cmd` does not exist there, and the only `pause` is in that missing file. Separately, *Extract All* with its suggested folder gives `Downloads\night-shift-live\night-shift-live`. Then `cd $HOME\night-shift-live` in `show-day.md:25, 65` fails, and only the manual guide explains why.

**Evidence: Read in code; Suspected** for Explorer's behaviour.

**Fix.** In `1-setup.cmd` and `2-start.cmd`: `if not exist "%~dp0windows\..."`, print "Unpack the ZIP first" and `pause`. In the checklist, say to open PowerShell in the program's folder.

### 8. P3: the documents contradict the code in several small places

| Where | What it says | What is true | Evidence |
|---|---|---|---|
| `docs/use/obs.md:78` | On a Mac, `--cameras` shows the number | It answers "only Windows can list them" and exits with 1 | Reproduced |
| `docs/use/obs.md:41` | The card can say "Draft" | The engine never sends a draft phase; the card says "Waiting for match" | Read in code |
| `docs/use/obs.md:44` | *Reading unreliable* means two readings contradict each other | It also appears before the clock is confirmed, for example in the countdown | Read in code |
| `docs/how-it-works/README.md:18` | "It never keeps an old number" | The overlay keeps the last number for up to 2 s when the clock is not read (`HOLD_MS`) | Read in code |
| `docs/how-it-works/broadcast.md:30` | A match ID needs 3 agreeing reads and a registry hit | An unregistered ID is accepted after 5 reads with an 80% share (`engine.py:439-442`). This is the normal case for a new live game | Read in code |
| `README.md:6`, `docs/images/overlay-states.png` | Shows the overlay | The picture predates the "Experimental" label | Seen |

## Round 6 findings

| # | Verdict | Evidence |
|---|---|---|
| 1 Looks can be skipped or changed | **Resolved** | Reproduced with the real `score` (`looks.py`): the 70 look is taken in its turn, its 70 matches stay the same when 12 earlier ones arrive late, and they stay in the 200 look. The suite covers stopping at a final verdict and reporting changed data |
| 2 Ratings silently out of date | **Resolved** | The start line names the count and newest date (`534 results, the newest from 2026-12-18`). The warning, the guide and the scorer's comparison exist and have tests. The broadcast PC has no archive, so there the ratings grow only by games it saw itself |
| 3 Slow read that just ended looks like a hang | **Resolved** for the race; the unanswered-request part remains | 0 of 1,000 against 6 to 40 of 1,000 before; see finding 5 |
| 4 One cut-off archive file turns it off | **Resolved** | Read in code; regression test passes |
| 5 Calibration not covered | **Resolved** | Version and calibration are compared; both match `models/v6` (`frozen.py`) |
| 6 Replayed evening leaks later results | **Resolved** | The earliest kickoff counts; regression test passes. The scripts use a separate practice database |
| 7 Full disk ends the frame's transaction | **Resolved** | The error is raised again when the transaction is gone; regression test passes |
| 8 Wrong duration in the message | **Resolved** | The simulation prints the real duration |
| 9 Unknown reader accepted | **Resolved** | `choices=READERS`; regression test passes |

**The freeze.** Between `b2ebab9` and HEAD, `team_shadow.json` differs only in the added `base_calibration`. Heads, slopes, K, cap, freeze time and results are the same. Elsewhere in `ml/` and `engine/` only comments changed. The rule, its limits, the prediction and the rating calculation are unchanged. The changes to match order at a look, kickoff and calibration check are documented in `team-strength.md`, section 5, or the review log. No look has been taken yet.

## Checked and found right

- **Isolation.** I ran the stored OBS rehearsal (2,110 frames) through the package's live write path, with and without the background model (`iso.py`). Published states and all 1,712 live predictions were identical. "team1" was in no state, and 1,711 background rows were stored.
- **Package.** It installs from the lock file and starts offline once installed. It loads the right model version, and all six `check()` lines say `ok` with the portable reader (camera check replaced by a stand-in). It holds no private data.
- **Tests.** 1,167 passed in 139 s. Both CI jobs passed for this commit.
- **Scripts, by reading.** Registry files are replaced only after all five downloads succeed. Without a network the last ones are used. The PowerShell files are plain ASCII, as Windows PowerShell 5.1 needs. The start script's exit code is passed on. A second start is refused by the port check.
- **"Experimental" label.** By reading, it is on by default in every state and in compact mode, and only `experimental=0` or `false` hides it.
- **`obs.md` options.** Every option, value and default agrees with `overlay.js`.
- **Numbers.** Every figure in `accuracy.md` agrees with its source report. The accuracy report is for v5; v6 gives the same probability while the kill count is complete, as `model.md` says. The figures in `status.md` agree too.
- **Old paths.** I found no reference that still uses an old document path, outside the reviews and history folders.

## Could not check

- Anything on Windows: PowerShell 5.1, SmartScreen and *Unblock*, winget on a new account, OneDrive folders, Ctrl-C through `cmd`, closing the window, DirectShow and OBS.
- Whether a `.venv` inside a OneDrive folder causes trouble. The checklist's user folder avoids it.
- Whether the camera's number can change while the program runs. It is looked up once at start, and restarts reuse it.
- Reading speed and processor load on that PC.
- A setup re-run or a newer ZIP over an existing folder; I only read the code for both.
