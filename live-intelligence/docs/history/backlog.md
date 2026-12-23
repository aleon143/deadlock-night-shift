> Kept as a record; parts are out of date. The current list is [../project/status.md](../project/status.md).

# Backlog

Ordered by what most improves the live number or the trust in it. "Why not done" is the
honest reason, not a plan.

## First, before trusting any of it

0. **Review the unreviewed fixes.** Codex's third (last allowed) round on the vision layer
   and engine ended with "do not sign off"; sixteen of its nineteen findings were fixed
   afterwards and nobody has reviewed those fixes. The same holds for all eighteen fixes of
   the model and service review. A fresh review of `engine/engine.py` and `pipeline.py` is
   the first thing to run. Open and not fixed (docs/project/review-log.md): r3 #12 (partial
   reprocessing of the same footage through a second pipeline can duplicate a match start),
   r3 #14 (void corrections stored before the event-ID change are not migrated), r3 #15
   (a capture device blocked in a read cannot be cancelled).
1a. **Check the extra and missed deaths on the held-out broadcast by eye.** 11 extra and 2
   missed detections in B1 and B2 were never looked at.
1b. **Kill counts for games joined late: decided (D38, 30 s floor plus API check).** Still
   open: week-40 joins at 0:41 and 1:13 are past the floor. **False coverage breaks on week 52: fixed (D39, match-ID misreads).** Also left:
   objectives and Mid Boss lines from the compact feed.
   **Week-52 misses checked by eye** (docs/reports/week52-misses-by-eye.md): a portrait read
   dead all game (8), long player names read as objective lines (3), a victim panel under a chat
   bubble (1), a kill-streak banner over the feed (1, cause not traced), portrait time kept over
   the feed time (3 + 3 extra), wrong line paired (1), late countdown (1). Fixed in D40 and
   after Codex week-52 r1 and r2: 176 of 178; after r3 (D40c) 175 of 178: 961 s of 100521177
   no longer pairs. Its line was read; the feed tracker merged the DMB line at 958 into the
   948 line event across a pause (Codex week-52 r4 B), so deaths shift by one line. Left: 867 s of 100512229 (late portrait) and
   1276 s of 100521177 (unconfirmed death; its line, LOMEIN kills BRAEDEN, is covered by a chat
   bubble, not a long name: corrected after Codex week-52 r3). Codex round 4 left the revive
   tie-break, provisional-portrait reservation and the tracker merge across a pause open
   (about one kill a game; `docs/reports/kill-sensitivity.md` puts that well inside the
   noise). Souls reading matters more for the win probability than kills.
   **Souls** (`docs/reports/souls.md`, D44): the reader is at the rounding limit; what is left
   is the HUD's ~3 s delay (a lump of souls reaches the screen late) and whole-thousand
   rounding after the early game. A refitted model would now get a souls gain that matches its
   training; v5 ignores it.
   **Alive reader, late errors** (`docs/reports/alive-accuracy.md`): the three long late runs
   were checked by eye. They are mostly API truth errors: a titan loss cuts the dead side's
   respawn timers on screen, which `death_duration_s` ignores. With those seconds left out,
   no run of 2+ off lasts over 4 s. Left: (a) the status badge over dead portraits (5 runs, 20
   side-seconds) is fixed by D43; check it on an unseen broadcast. (b) The training features take alive from the same `death_details`, so after a
   titan falls they count players dead up to 20 s too long; apply the titan cut in
   `ml/features.py`, refit and compare.
1b2. **Week 55 NA Challenger (unseen, `docs/reports/week55-clean-test.md`).** Check the 4
   missed and 1 extra kill by eye. The minimap is done (D45: round-map geometry). Left there:
   a drained guardian on the round map is drawn dark and can read as lost early (one case in
   seven games, `docs/readers/minimap.md`).
1c. **Countdown and portrait readers on unseen broadcasts.** The countdown position differed
   by 7 px on week 40 (D34, fitted there); the 21 missed and 19 extra week-40 deaths are not
   looked at by eye yet.

## Next

1. **Try everything inside OBS** (blocker B1). Browser source, virtual camera as input,
   obs-websocket scene awareness. Nothing here has run inside OBS.
2. **Held-out footage from more broadcasts.** Two older layouts are now profiled
   (docs/readers/layouts.md) on partial scans; full games on them, and their deaths, are not scored
   (player slots could not be mapped for week 20).
3. **Done in the second iteration: Mid Boss, Rejuvenator, kill feed, respawn countdown**
   (PROGRESS section 0). Left: use the feed's "revived" lines as a second revive signal; pass
   the context heroes to `read_killfeed(heroes=...)`; hero icons for the 26 heroes the footage
   did not cover.
4. **Draft reader on other broadcasts.** 2025 hero art and week-20 bans fail; panels without
   faction colour need team-name OCR to map them to teams. Draft does not help the model yet
   (D28), so this matters only for display.
5. **Second replay-banner style** (scene reader misses it, about 0.41 against 0.6). Needs
   labelled frames from a recording that is not the held-out one.
6. **Rerun mode** (decision D20). A game aired again in the same source is treated as a
   replay; a flag could process it as a game instead.
6a. **Clean latency numbers.** Every reader's timing was taken on a loaded machine.

## Later

7. Player identity: the HUD slot order is not the API slot order; it is found per game by
   matching player souls at API snapshot times, which works only after the game. Reading the
   names above the portraits would give it live. Handles are personal data from Steam only if
   taken from Steam; the names drawn on the broadcast are the league's own, but the rule for
   storing them should be the owner's.
8. A second calibration pass on DLNS-only games once more of them have API snapshots.
9. Live capture from the stream URL end to end (blocker B2: terms not read; only VODs used).
10. Scene awareness from obs-websocket. The frame-based scene reader exists (D27); the OBS
    side does not.
11. Windows: built and passing its automated tests there (D55); the test on a real PC with OBS
    is open ([windows.md](../use/windows.md)). Linux uses the same readers and is untested.
12. Correction tooling: corrections are rows in the database (`set_match_id`, `set_sides`,
    `void_event`) with no interface to enter them.

- **2 fps double-counts deaths (live trial, D47).** At 2 fps the engine counted portrait `left:2` of week 57 dead at 495, 500 and 505 s (10 extra kills in the game; 2 at 1 fps). Find the filters that count frames where they mean seconds (debounces, vote windows, feed-tracker gaps), make them time-based, and re-evaluate kills, alive and tier 3 at 2 fps before raising the live default again.

- **720p input (docs/reports/res720.md).** Digit templates or a resolution-aware reader for upscaled 720p glyphs with a meaningful confidence; then kill feed and portraits re-measured at 720p. Engine guards independent of the reader were tried twice and removed (D48b): fix the reader; any new guard must pass `tests/test_misread_guard_traps.py`. The scan replays read the match ID every 10 s, so one stray ID read holds frames for 10-20 s and breaks kill coverage there; the live pipeline re-reads the ID on every held frame. Replaying with the live cadence would remove that artefact from the evaluations.
- **Naming an unnamed game (Codex late r9 #11, older path).** Check that events stored before the ID is known follow a later `set_sides` correction, and that the overlay's probability history survives the change of match key.
- **Restart during a live game (docs/reports/restart-test.md).** (1) Done: D49, models without the kill count ([report](../reports/kill-gap.md)); (2) and (3) Done: D50, `--resume` ([report](../reports/live-resume.md)). Start-up on long sessions: done, D51. Open: test with a real camera and OBS.
- **A feed that stops for 5 to 11 s can hide a kill line (Claude r4, older path).** The death is found but stays uncounted while the count says complete. The rule for skips (`Engine._near_skip`) could cover such gaps; measure first how often it would mark real games incomplete.
