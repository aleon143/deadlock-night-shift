# Claude review round 4: 587f9c6..6d940a3 (D54, 4 s device limit, still picture, SIGINT)

**Verdict: no sign-off yet.** There are two P2 findings, both reproduced. No P0 or P1. The rest of the range holds up. D54 does not conflict with D48b, because it second-guesses no reading.

Scripts are in `/private/tmp/claude-501/s/648846633317/scratchpad/review4/`. "Old" means the engine at 587f9c6.

## Findings

### 1. P2: a death around a short skip is dropped while the count still says complete
`src/dlns_live/engine/engine.py:745-760` (`_skip`), called at `:1457`

**What goes wrong**
- After a jump, the 4 frames before it is believed are `pending`, so the engine ignores their kill-feed lines. The skipped seconds are lost too.
- A line stays up 5-9 s (compact style 4-5 s). A line that starts in or just before the skip is therefore seen on at most one accepted frame. `FEED_KILL_FRAMES` needs two.
- The portrait death then waits 11 s, gets no witness, and is recorded as `uncertain`, `counted_as_kill: False` (D33).
- Before D54 the jump also set `kills_complete = False`, so the shortfall was declared. Now the total is one short, `kills_complete` stays true, and the full kill model uses it.

**Reproduction**: `.venv/bin/python <review4>/kill.py`. Synthetic, 1 fps, feed read on every frame. Two earlier deaths have lines, so the feed is trusted. The third death lasts 25 s with a 7 s line.

```
no skip (control)                        new kills 3 true 3 complete True  [(401, 'confirmed', True, 'line')]
3 s skip, death+line in the skipped part old kills 2 true 3 complete False [(407, 'uncertain', False, 'no line')]
3 s skip, death+line in the skipped part new kills 2 true 3 complete True  [(407, 'uncertain', False, 'no line')]
skip 2 s at 400: missed with complete=True when the death starts at [399, 400]
skip 3 s: [399, 400, 401]    skip 5 s: [399..403]    skip 6 s: [399..404]
```

**Repeated skips, same root.** Each skip is judged alone, so two 3 s skips 5 video seconds apart hide a whole 13 s death. The portrait is read only once between them.

```
two 3 s skips, 13 s death between        old kills 2 true 3 complete False []
two 3 s skips, 13 s death between        new kills 2 true 3 complete True  []
```

**Reach**
- It needs a real skip with a death within about 2-6 s of it. A clock misread low (no seconds skipped) was not tested for this.
- The stored data does not contain the case. Only two replayed sessions have a jump where the count was still complete, and neither has a death there. "None gained or lost" is true but does not test this.
- A feed that stops for the same 8 s has the same hole (`feed stop of the same 8 s: 2 True`). That part predates the range. D54 extends it to jumps, which used to be declared incomplete.

**Direction** (either one)
- Keep the kill-feed readings of the pending frames and give them to the feed tracker once the jump is accepted. They were read; they are only discarded. This does not recover a line that falls wholly in the skipped seconds.
- If a death next to a skip ends without a witness, mark the count incomplete. This means a portrait first dead at its first reading after the skip, or a death still waiting when the skip came.

Add a test with `killfeed` set. `test_deaths_around_a_short_skip_are_counted_once` never sets it, so the witness path is not exercised. The two-skip case needs its own rule, for example not resetting the unseen time until a portrait has `PORTRAIT_RECONFIRM_READS` readings.

### 2. P2: the 4 s device limit can restart a healthy analyzer at the draft screen
`src/dlns_live/live.py:38-42`, `tests/test_live.py:239-244`

**What goes wrong**
- The comment justifies 4 s with "one pause of 3.0 s in 3,300 frames from OBS, else at most 1.2 s". That 3.0 s is the spacing of capture times. The supervisor measures time between **publishes**.
- At that same moment in the stored OBS session, nothing was published for **4.36 s**. The camera was fine: the analyzer was reading the draft panel (`draft` hook, first non-HUD frame).
- The frame is in `data/live_trial/obs.db`: 254.011 processed at 22:46:49.955, and 255.005 (with a full draft payload) at 22:46:54.311. The next frame is 258.006, which is the "3.0 s pause".
- This is the only draft panel ever read through OBS. `obs_full.db` and the restart test's `s.db` contain no draft frame, so neither tested this.

**Reproduction**: `<review4>/stall_real.py`. It uses the real `Supervisor.watch`, real `health()` over HTTP and real sleeps. The counter follows the recorded publish times of seq 250-258, over 10 polling phases. Two runs gave the same result:

```
limit 4.0  6 of 10 watches call the healthy analyzer hung
limit 6.0  0 of 10 watches call the healthy analyzer hung
```

(A variant with a fake clock and polls of exactly 0.5 s gives 0 of 10. The real poll period is slightly longer, which is enough to cross 4 s.)

**How slow draft reads are**

| Where | Time |
|---|---|
| Week-57 draft frame, this machine without OBS, first read | 3.64 s |
| Same, later reads | 2.1 s |
| Stored stream runs, draft frames near the start (run1, run2) | 3.2-3.7 s |
| Through OBS, first read | 4.36 s |

The panel is read every 5 s while it is up (`DRAFT_EVERY_S`).

**Effect**
- The analyzer is killed during the draft before a game. The next frame takes 11-16 s by the report's own figures.
- I did not see a restart loop and do not expect one on this machine: after a restart the cold read falls under the start-up limit, and warm reads are shorter. On a slower machine it is possible. Three starts that each fail within 10 s would also open a new session (`BAD_RESUMES`). Unverified.

**Direction**
- 5 s covers the recorded case plus one poll, and leaves 5 + 5.6 = 10.6 s against the 12 s limit.
- Better: warm up the draft reader at start-up, or let the analyzer signal "working on a frame" separately from publishing.
- Correct the comment, and make the test assert against the longest healthy **publish** gap (4.36 s), not 3.0 s.

## Checked and found sound

- **Large jumps** (12 s or more from the last accepted clock) still take the full break.
- **Portraits:** time unread before the skip is added correctly, also when sides are in doubt on the jump frame. By reading, `_alive` and `_full_cover_v` stay consistent.
- **Right after a match start or side change:** `_last_live` or the per-portrait times are `None`, so the old, stricter path applies (by reading).
- **Countdowns:** an accepted jump is at least about 7 s of game time, beyond `COUNTDOWN_PAIR_S` and `RESPAWN_FRESH_S`, so readings do not pair across it. The projected respawn still prevents a double count.
- **Mid Boss and glow:** these use game time with their own 12 s and 30 s gaps, so they are unaffected.
- **Saved state:** the change alters only existing float fields, and a code change already invalidates saved states.
- **Structure feed:** not touched by the change.
- I found no double-counted kill.

## Tests

- In the foreground, `test_live.py` and `test_clock_skip.py` pass (39).
- My full run gave 1,107 passed and 2 failed. The two are `test_an_analyzer_stops_when_its_launcher_is_gone[None]` and `[-1]`. I had started that run as a shell background job, and both passed in the foreground. The likely cause is the inherited ignored SIGINT: that test calls `stop_with_parent` without `run.main`, so it does not get the new handler. It predates the range and is not a product defect.
- All five clock-skip tests fail with the old engine.
- With the old `run.py` and `live.py`, the SIGINT, still-picture and hang-limit tests fail, as they should.

## Claims checked

| Claim | Result |
|---|---|
| Week 55: complete count 2,177 → 2,201 of 2,201 | Consistent. My count uses clocked ticks: 2,168 → 2,192 of 2,192, the same 24 s |
| Week 57 run 1: 959 → 1,726 of 1,726 | Consistent. Mine: 937 → 1,704 of 1,704, the same 767 s |
| No confirmed death gained or lost, 12 games and 7 live sessions | True on 7 scans (12 games) and on every stored live session I replayed. Weak evidence for finding 1, as noted there |
| Five scans without such a jump: no change | True. The seventh scan, `dzTBAt8Ec7c`, has two jumps (2024 s and 1879 s) and also does not change; the table leaves it out |
| 60,456 readings, 31 misreads at 0.9, about 1 in 1,800 | True |
| 24 tracker runs: 7 jumps, 6 real and 1 misread | True |
| Limit 0.97 removes one jump; no clock 12.6 % → 13.5 % | True |
| Run 1 has 26-25 | True |
| "All five fail with the old rule" | True |
| Restart test: 3.1, 11.6 and 4.6 s missed; one session | True (`s.db`, `live.out`) |
| Freeze costs 5.6 s on top of the limit | True for the one freeze measured |
| "One pause of 3.0 s in 3,300 frames from OBS, else at most 1.2 s" (`live.py`) | **Misleading**: publish gaps were 4.36 s, and up to 1.6 s in the full run (finding 2) |
| "Below 12 s the kill count stays complete, as after a feed that stops" | True of the code, but such a count can be one short (finding 1). The report's Limits section says "complete" does not mean every kill was found; it does not name this cause |
| Nearly all misreads fall on the frame where the clock changes | Not checked |
| Overlay 100-117 s, `--startvirtualcam`, 3 minutes without frames, Ctrl-C 0.5 s | Could not check without OBS |

## Not covered

- A real camera, OBS or a real live stream. No false restart was provoked on a real analyzer process, only on the real watcher with recorded timings.
- Real footage of a death inside a skip: none is stored, so finding 1 rests on synthetic frames.
- Rates other than 1 fps for the skip cases.
- Win-probability differences caused by finding 1.
- The partial `N1SiFHm7XiA` dense file. The minimap was not used in my replays.

The repository was not changed: `git status` is clean at 6d940a3.
