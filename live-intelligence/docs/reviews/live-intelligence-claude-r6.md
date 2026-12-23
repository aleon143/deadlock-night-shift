# Review of 97cc13b..b2ebab9 and 49f4b60..529ff21 (background team strength, round 5 fixes)

I found no P0 or P1. There are three P2 and six P3 findings. The background model kept its isolation promise in every replay I ran. Its weak spots are the months-long scoring procedure and the data it silently depends on. In part B, one small race can restart a healthy analyzer.

All runs used HEAD `b2ebab9`. Throwaway scripts are kept in `/private/tmp/claude-501/s/648846633317/scratchpad/review6/` (`a.py`, `score.py`, `race.py`, `misc.py`, `live.py`, `full.py`, `dig.py`). They expect to run from the project directory, and some write to `data/eval/review6/`, which I deleted.

## Findings

### 1. P2: the scorer does not enforce the fixed looks; a "worse: drop it" can be skipped or can change
`src/dlns_live/ml/team_shadow.py:239-240, 282-304` (Part A)

**What is wrong.** `score` evaluates only the largest look reached (`reached[-1]`), and no look is recorded. The "first 70" are recomputed on every run from whatever data exists then. The document says "Worse (drop it): at any look", and that matches are looked at after the first 70, 200 and 400, "never in between".

**Failure scenarios**
- **Skipped look:** nobody runs the scorer between 70 and 199 matches. At 200 it reports only the 200 look, and a "worse" at 70 is never seen. If it was seen, a later run does not mention it.
- **Changed look:** an older match is archived late, or a status or team is corrected. The first 70 are then a different set, so re-running gives a second, unplanned test at the same look. `--out` is overwritten, so no trace remains.

**Evidence: Reproduced** with `score.py` (synthetic losses through the real `score`, `first_matches` and `decide`):
```
A n=199: (199, 70,  'worse: drop it', [0.120, 0.205])
A n=200: (200, 200, 'go on',          [-0.038, 0.034])
B before (75, 70, 'worse: drop it', [0.003, 0.083])
  after 12 late, earlier matches (87, 70, 'go on', [-0.031, 0.051])
```
Case B is the first seed that flipped, which shows it can happen, not how often.

**Fix.** Evaluate all reached looks in order and stop at the first final verdict. When a look is reached, write its match IDs, a data digest and the verdict to a committed append-only file. Later runs should reuse it and only report that data has changed. Do this before the first look, which is about two months away.

### 2. P2: with default settings the ratings do not follow archived games, nothing says so, and the scorer assumes they did
`src/dlns_live/ml/team_shadow.py:142-156, 215-227, 340-344`; `src/dlns_live/acquire/paths.py:42-60` (Part A)

**What is wrong.** Without `DLNS_REGISTRY_DIR`, the registry is found by walking upwards. In this worktree that gives the research branch's own copy. The archive comes from the main checkout and is newer. Games missing from the registry are ignored without a message. `load_shadow` prints neither how many later results it loaded nor the date of the newest one. The variable is mentioned only next to the scorer command, not in `docs/obs.md`.

**Failure scenario.** The owner starts the launcher normally. New archived games never enter the live ratings. Only the frozen results and games stored in the same live database count. The scorer run the same way stays at "new rated matches: 0". Run with the right registry, it scores ratings built from every archived game, which the live system did not have. That is the mismatch D56 rejected the model for. `recorded` only counts frames and does not reveal it.

**Evidence**
- **Reproduced:** with both variables unset, the registry resolves to `.../worktrees/live-intelligence/data/nightshift`. That gives 500 usable results, the newest from 2026-12-11. The current registry gives 534, the newest from 2026-12-18. The main checkout's `games.csv` has the same 556 lines as the worktree's, against 589 in the current one.
- **Inferred:** the effect on future scoring.

**Fix**
- At start, print "N results after the freeze, newest <date>", and warn when archived payloads are missing from the registry.
- Document the variable in the show guide.
- In the scorer, report how the live-recorded probability differs from the recomputed one for matches that have both.

### 3. P2: the launcher can kill a healthy analyzer just as a slow read ends
`src/dlns_live/live.py:252-265, 436-450`; `src/dlns_live/pipeline.py:421-430` (Part B)

**What is wrong.** `published()` and `slow_read()` are two separate `/health` requests. If the slow read finishes between them, the launcher holds the old count and sees `slow_read` false. With more than 5 s elapsed, it declares a stall. The pipeline also clears the flag before `_advance` publishes, which widens the window. A `/health` call that times out also reads as "not slow".

**Failure scenario.** A draft panel takes 6 s to read. The analyzer finishes and publishes, and the launcher kills it anyway. The show loses the restart time.

**Evidence: Reproduced** in simulation with `race.py`: the real `Supervisor`, a healthy analyzer, one 6 s read and 1,000 poll phases:
```
request time 3 ms:   6 of 1000 -> 'published nothing for 5 s'
request time 20 ms: 40 of 1000 -> 'published nothing for 5 s'
```
The simulation leaves out the gap before publishing. The race needs a read longer than 5 s. The code comment puts the worst measured on this Mac at 87% of that limit, so it should be rare here.

**Fix.** Take both values from one `/health` response, and clear `slow_read` only after the frame is published. Requiring two consecutive "stalled" polls would also work.

### 4. P3: one truncated archive file turns the background model off
`src/dlns_live/ml/team_shadow.py:129-133` (Part A)

The inner `except` covers `OSError, ValueError, KeyError`. A cut-off gzip raises `EOFError`, and a damaged one can raise `zlib.error`. Both reach the outer handler and disable everything, although the comment says "an unusable payload is not a result". The live model is unaffected.

**Reproduced** (`misc.py`, file cut to 5,000 bytes): `team strength in the background: off (EOFError: Compressed file ended before the end-of-stream marker was reached)`.

**Fix.** Also catch `EOFError`, `zlib.error`, `TypeError` and `AttributeError` per file, and print the skipped ID.

### 5. P3: the digest does not protect the "live" arm of the comparison
`src/dlns_live/ml/team_shadow.py:52-59, 67, 231` (Part A)

`base_digest` covers kind, extras, coefficients and scale, but not the Platt values `cal_a` and `cal_b`, nor a booster. `base_model_version` is stored but never compared. A recalibrated `models/v6` would be accepted and would change the baseline halfway through the test.

**Reproduced** (`dig.py`): with `cal_a` multiplied by 1.5, the shadow still loads and live tier 2 probabilities move by up to 0.090.

**Fix.** Also compare `model.model_version` with `base_model_version`, or include the calibration in the scorer's own check. The frozen file need not change.

### 6. P3: watching an unarchived evening twice lets later results into an earlier game
`src/dlns_live/ml/team_shadow.py:101-116`; kickoff estimate in `src/dlns_live/pipeline.py`, `_live_kickoff` (Part A)

A replayed recording gets "now" as its kickoff in each new session. In the second viewing, game 1 is rated knowing games 2 and 3 of the first. This breaks "no result that was not known before kickoff" for the stored numbers. The scorer does not use them.

**Reproduced** (`misc.py`): the game 1 gap is 158.7 points as live and 226.7 when shown again later.

**Fix.** Use a separate database for rehearsals. Or skip matches already stored with an earlier kickoff in another session.

### 7. P3: on a full disk, the background insert can be the write that rolls back the frame
`src/dlns_live/pipeline.py`, `_predict_in_background` (Part A)

SQLite may answer `SQLITE_FULL` by rolling back the whole transaction. The handler swallows that error, and the frame then fails with a misleading one. This contradicts "a failure turns it off, nothing else". The practical effect is small, because the live write would fail almost immediately anyway and earlier frames stay stored.

**Reproduced** at store level (`full.py`): `background insert: OperationalError('database or disk is full') in_transaction False`, then `frame: OperationalError('no such savepoint: frame')`.

**Fix.** In the handler, re-raise if `not self.store.conn.in_transaction`.

### 8. P3: wrong duration in the stall message
`src/dlns_live/live.py:265` (Part B)

After the extended wait it still names the normal limit. **Reproduced:** `published nothing for 5 s` after 30.5 s. **Fix.** Print `still`, not `limit`.

### 9. P3: `--check` accepts a reader name that does not exist
`src/dlns_live/live.py:171-176`; `src/dlns_live/run.py`, `build_reader` (Part B)

- **Reproduced:** `build_reader("bogus")` returns a `HybridReader`, so the check would say it is ready.
- **Inferred:** the analyzer then rejects the option (`choices=READERS`), and the launcher keeps restarting it.

**Fix.** Give the launcher's small parser `choices=READERS`.

## Checked and found sound

**Isolation.** I pushed a stored three-game broadcast (9,752 frames) through the live write path, with an estimated kickoff and those three results removed from the history (`live.py`). This skips image reading.
- Published states were identical with and without the background model, apart from wall time and latency.
- All 5,994 live predictions were identical, and "team1" appeared in no published state.
- I found no code in `src` or `scripts` that reads the `predictions` table without a model filter, so the extra rows confuse nothing.

**Failure and restart**
- A simulated "database is locked" on the background insert turned it off once. Published states and live predictions stayed identical.
- A restart from a checkpoint two thirds through gave identical live and background predictions.

**Speed**
- Median time per frame, excluding image reading, was 0.51 ms without and 0.52 ms with it in the first fifth, and 1.19 against 1.22 ms in the last fifth.
- A rating takes about 0.4 ms once per match, and a prediction about 0.06 ms.
- Loading later archived games costs about 16 ms each at start. That is negligible now and about 6 s after 400 games.

**Results of the evening**
- Games 1 and 3 were read with the right winner. Game 2 was left out because its sides are disputed.
- By code reading, frozen and archived results take priority over broadcast ones, and results are keyed by match ID, so none counts twice.
- A match's own result is excluded, and a result counts only after its game has ended.

**Frozen file**
- Re-running `freeze` on `dlns_f4` reproduced every field exactly, including heads, slopes and all 534 results.
- All 534 results agree with the current registry and archive. The freeze time is 2026-12-22 16:33:30 PST.

**Scorer arithmetic**
- "Live" and "team" columns match the real single-frame predictions to about 1e-16 at tiers 1 to 3.
- Resampling is by series, and no eligible game lacks a series or team. Interval levels and the better/worse conditions match the document.
- It currently reports 0 new matches and shows no figures.

**Round 5 fixes**
- By code reading, the slow-read flag is cleared on exceptions, and a process that does not answer still gets the 5 s limit.
- Apart from finding 3, the waiting changes look correct. `LiveBuffer.cancel` leads to a notification that ends the endless wait.
- The reader check uses the reader that will actually run, for valid names. The camera list tests pass.

**Tests.** The full suite passed when run alone: 1,153 passed in 135 s. An earlier run beside my other scripts had 2 failures: `test_an_analyzer_stops_when_its_launcher_is_gone[None]` and `test_the_launcher_brings_a_killed_analyzer_back_and_ends_cleanly`. The second was a 30 s timeout. Both passed on two later runs, so I attribute them to machine load, but I did not investigate further.

## Could not check

- A real live game, OBS, the virtual camera, or hours of real image reading and memory use.
- Windows behaviour (camera listing, console close, Ctrl-C), which I only read.
- How long a draft panel really takes on this Mac.
- Real new matches in the scorer, because none exist yet.

## Verdict

**Part A, background team strength**
- **Supervised private live rehearsal: fit.** It did not change, delay or stop the live output in any replay. Set `DLNS_REGISTRY_DIR` to the current registry, or the ratings will be stale (finding 2). Use a separate database for replayed recordings.
- **Public broadcast: fit as far as the show is concerned**, after one clean live rehearsal, because nothing of it is visible. Its scoring is not yet fit to base a decision on. Fix finding 1 before the first look at 70 matches, and finding 2 before relying on the recorded data.

**Part B, round 5 fixes**
- **Supervised private live rehearsal: fit.**
- **Public broadcast: fit on this Mac after a clean rehearsal, with finding 3 fixed first.** The fix is small, and the fault could cause an unnecessary restart on air. On a slower machine, where reads over 5 s are expected, treat it as required.
