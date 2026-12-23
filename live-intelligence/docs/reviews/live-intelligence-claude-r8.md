# Review of 74d84a2..6b0712c (round 7 fixes), round 8

**Verdict.** Fit for the test on the real PC. I found no P0, P1 or P2, only three P3 findings, and none of them needs to hold up the test. All eight round 7 findings are resolved; what remains open can only be tested on a real Windows PC.

Everything ran on macOS. Statements about Windows come from the code or from the logs of GitHub's Windows machine. "The package" is the existing `data/package/night-shift-live.zip`, unpacked outside the repository and installed with `uv sync --locked --no-dev`.

HEAD moved during the review to `7b169f2`. That commit changes only the workflow and `docs/use/windows.md`. The code and the content of the ZIP are the same as at `6b0712c`.

## Findings

### 1. P3: from the second game on, the countdown says *Signal lost*, not *Reading unreliable*
`docs/use/obs.md:45-46`, `docs/use/show-day.md:63`; cause in `src/dlns_live/pipeline.py:733-736`

**What is wrong.** The new row says *Reading unreliable* covers the clock not being confirmed in the countdown. That is true only for the first game after a start. `_last_trusted_v` is not cleared between games. In game 2 the last trusted clock is minutes old, so the state is `stale` at once.

**Failure scenario.** Game 2 of the test starts and the card shows a red *Signal lost* for 10 to 15 seconds. The checklist calls that normal only "in a long fight", so the operator suspects the camera. The same row does say not to restart the camera while the debug page shows the game with its clock, so the damage is limited.

**Evidence: Reproduced** with the package on the stored OBS rehearsal:
- First game: 13 frames of `unreliable / game clock not confirmed`.
- The same opening fed in again after the game, without its match ID: 15 frames of `stale / no trusted game clock (pending)`.

**Fix.** In both tables, write "normal in a long fight and in the countdown of a later game". Or clear `_last_trusted_v` when the game HUD comes back after a long absence.

### 2. P3: the new `screen` check refuses to start because of a reader that was switched off or used to be optional
`src/dlns_live/live.py:183-190`, called at `live.py:483`

**What is wrong**
- The check ignores `--skip` and `--no-extras`, which the launcher passes on to `dlns_live.run`. It checks readers that will not run. Round 6 #9 fixed the same kind of mistake for `--reader`.
- An extra reader that could not be loaded used to be left out with a warning. Now it is a `FAIL` and nothing starts. The docstring of `extra_readers.py` still describes the old behaviour.

**Failure scenario.** One reader's file is damaged on the PC. The natural way around it, `-- --skip <reader>`, is refused too. `2-start.cmd` offers no such option, so this mainly affects whoever helps the operator.

**Evidence: Reproduced** with a stand-in for the camera and `DLNS_HERO_CARDS` pointing to a missing folder. Both `--check -- --skip draft` and `--check -- --no-extras` answer `FAIL screen: draft cannot be loaded` and exit with 1.

**Fix.** Read `--skip` and `--no-extras` from `args.rest`, as is done for `--reader`, and check only what will run. Correct the docstring.

### 3. P3: the web form of the setup probably stops on a PC with Windows' default script policy
`windows/setup.ps1:63` (older than this range)

**What is wrong.** With `irm ... | iex`, line 63 runs the file `windows\start.ps1`. Windows PowerShell's default on a client PC (`Restricted`) does not allow script files. With `$ErrorActionPreference = 'Stop'`, setup would end there, before the new self-test and before READY or NOT READY.

**Failure scenario.** Somebody uses the command in the header of `setup.ps1` on a new PC and gets a red error after the packages are installed. `1-setup.cmd` is not affected, because it uses `-ExecutionPolicy Bypass`. The operator's guides do not mention the web form.

**Evidence: Read in code; Suspected** for the behaviour on a real PC. The workflow's web step passes, but that machine may have a looser policy.

**Fix.** Call it with `powershell -NoProfile -ExecutionPolicy Bypass -File ... -Prepare` and check the exit code. Or remove the web form, now that the ZIP exists.

## Round 7 findings

| # | Verdict | Evidence |
|---|---|---|
| 1 Operator's table sends them the wrong way | **Resolved** | Both rows agree with `_health` and `overlay.js`. One detail remains: finding 1 |
| 2 Path with an accent | **Resolved** | No `cv2.imread` is left outside the developer tools. `read_image` gives the same pixels as `cv2.imread` for all 170 images in three modes. On GitHub's Windows machine, setup from a folder with `é` and a space ended with READY and `readers portraits, killfeed, scene ready`, in two runs |
| 3 Draft reader missing | **Resolved** | Left out on purpose and without a message, recorded as D61. A folder that is named but missing is still reported |
| 4 READY proves nothing | **Resolved**, as far as possible without a PC | `--self-test` loads the model and every reader. In the package it exits with 0, and with 1 when the model is removed. Setup says READY only on 0. The Windows job uses a valid stand-in model and uv's own Python. Not tested: a PC without a current Visual C++ runtime |
| 5 One late answer kills a healthy analyzer | **Resolved** | Simulation below: 0 of 1,000 |
| 6 `-Resume` after practice | **Resolved** | `-Practice -Resume` is in the table, and `start.ps1` combines the two correctly. The launcher's hint names `-Resume` |
| 7 Started inside the ZIP | **Resolved** | The Windows job copies `1-setup.cmd` alone into a folder: message shown, exit code 1. The checklist no longer needs a fixed folder |
| 8 Small contradictions | **Resolved** | All six places corrected; the new picture shows the "Experimental" label |

## Checked and found right

**`one_answer` and the supervisor.** Simulated with the real classes, 1,000 poll phases each:

| Case | Ended by the launcher |
|---|---|
| 12 s slow read, all requests answered | 0 |
| 12 s slow read, one request unanswered | 0 |
| 12 s slow read, two in a row unanswered | 1,000, after 10.5 to 11 s |
| 4 s without a new state in a game, one unanswered | 0 |
| 7 s without a new state in a game | 1,000, after 4.5 to 5.5 s |
| Real hang that begins in a slow read | 1,000, after 4.5 to 7.5 s |
| Slow read that never ends but answers | 1,000, after about 30 s |
| Port refuses for 8 s at the start | 0 |

After a restart no old count survives. The first unanswered request drops `published`, and the second drops the rest.

**Package**
- All 108 program files match `6b0712c` and still match `7b169f2`. The model matches `models/v6`, and the five registry files match `origin/main`. `START HERE.txt` links to `6b0712c`.
- With the portable reader it read 40 s of a recorded show. It found the match ID and both team names and stored 37 predictions.
- The stored OBS rehearsal also ran through it to the end.

**Tests.** 1,172 passed in 138 s. `test_live_whole.py` fails when started in the background with `&` from a script. There the shell makes the launcher ignore Ctrl-C, so this is no defect of the program. In the foreground it passed four times out of four.

**Windows jobs**

| Commit | Result |
|---|---|
| `cc73c47` | Both jobs passed |
| `6b0712c` | Package job passed; the test job was cancelled by the next push |
| `7b169f2` | Both jobs passed |

**Workflow, by reading.** Each step ends with an error when the expected text or exit code is missing. `] READY` cannot match `NOT READY`.

**Scripts, by reading**
- The starters quote their paths, so spaces, parentheses, `&` and accents are safe, and the exit code is passed on.
- `setup.ps1` reads the self-test's exit code directly and does not redirect error output. Under Windows PowerShell 5.1, a message on that channel therefore does not stop it.
- An old runtime, or one without a version number, leads to installation.

**Operator's texts.** The *Extract All* step gives the folder the guides expect. Opening PowerShell from Explorer's address bar and typing `.\2-start.cmd` is not affected by the script policy.

**Note on `7b169f2`.** It takes the accent out of the Windows job's folder name; only the space is left. From now on, only a unit test covers paths with accents: it checks that OpenCV does not open the file. The two earlier runs remain as evidence for Windows.

## Could not check

- Anything on a real Windows PC: OBS and its virtual camera, SmartScreen and *Unblock*, permission questions, Ctrl-C and closing the window, speed.
- Setup on a PC without a current Visual C++ runtime, or when the permission question is declined.
- What a stopped OBS camera delivers on Windows. The new *Waiting for match* row assumes a placeholder picture, as on the Mac.
- How often a `/health` request takes over 2 s on a PC that is busy encoding.

I deleted the unpacked package and `data/eval/review8/`. My scripts and test logs are in `/private/tmp/claude-501/s/648846633317/scratchpad/review8/`.
