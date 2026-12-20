# Backlog

Ordered by what most improves the live number or the trust in it. "Why not done" is the
honest reason, not a plan.

## First, before trusting any of it

0. **Review the unreviewed fixes.** Codex's third (last allowed) round on the vision layer
   and engine ended with "do not sign off"; sixteen of its nineteen findings were fixed
   afterwards and nobody has reviewed those fixes. The same holds for all eighteen fixes of
   the model and service review. A fresh review of `engine/engine.py` and `pipeline.py` is
   the first thing to run. Open and not fixed (docs/review-log.md): r3 #12 (partial
   reprocessing of the same footage through a second pipeline can duplicate a match start),
   r3 #14 (void corrections stored before the event-ID change are not migrated), r3 #15
   (a capture device blocked in a read cannot be cancelled).
1a. **Check the extra and missed deaths on the held-out broadcast by eye.** 11 extra and 2
   missed detections in B1 and B2 were never looked at.
1b. **Kill counts for games joined late.** Two of the three week-40 matches are picked up at
   0:41 and 1:13 of game time, so their kill counts are marked incomplete and the model never
   uses them (docs/reports/week40-before-after.md). Owner decision: whether to accept a
   stated risk (for example, no death possible before a minimum game time) to use the count.
   Evidence (API, 548 DLNS matches): the earliest first death is at 36 s; none at or before
   30 s, 17 by 60 s, 46 by 90 s. Week 52 (clean test) is hit too: matches joined at 0:19
   and 0:29 run without kills all game, and the third (joined at 0:03) loses its count to a
   portrait read dead at 0:14 on its first frame, earlier than any API death.
   Also left: objectives and Mid Boss lines from the compact feed, and a third broadcast used
   for no fit, to test D33-D36 cleanly.
1c. **Countdown and portrait readers on unseen broadcasts.** The countdown position differed
   by 7 px on week 40 (D34, fitted there); the 21 missed and 19 extra week-40 deaths are not
   looked at by eye yet.

## Next

1. **Try everything inside OBS** (blocker B1). Browser source, virtual camera as input,
   obs-websocket scene awareness. Nothing here has run inside OBS.
2. **Held-out footage from more broadcasts.** Two older layouts are now profiled
   (docs/layouts.md) on partial scans; full games on them, and their deaths, are not scored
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
11. Windows and Linux: Apple Vision OCR is macOS only. The glyph reader is the portable path;
    the post-game scoreboard reader has no portable equivalent yet.
12. Correction tooling: corrections are rows in the database (`set_match_id`, `set_sides`,
    `void_event`) with no interface to enter them.
