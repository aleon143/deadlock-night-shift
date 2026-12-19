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

## Next

1. **Try everything inside OBS** (blocker B1). Browser source, virtual camera as input,
   obs-websocket scene awareness. Nothing here has run inside OBS.
2. **Held-out footage from more broadcasts.** Two VODs were used. Layout changes across
   seasons are unmeasured; older broadcasts need their own `LayoutProfile`.
3. **Mid boss and Rejuvenator.** The model has the feature (`<side>_mid_boss`), the broadcast
   shows it (cyan glow on portraits, kill-feed line), nothing reads it yet. It also explains
   every "extra" death the detector reports against the API.
4. **Kill feed.** Gives the killer, not just the victim, and would let deaths be confirmed by
   two independent regions. Not started: text is small and overlaps the casters' camera.
5. **Rerun mode** (decision D20). A game aired again in the same source is treated as a
   replay; a flag could process it as a game instead.
6. **Respawn countdown OCR.** The red number on a dead portrait gives the respawn time, which
   would feed an `alive` forecast rather than only the current count.

## Later

7. Player identity: the HUD slot order is not the API slot order; it is found per game by
   matching player souls at API snapshot times, which works only after the game. Reading the
   names above the portraits would give it live. Handles are personal data from Steam only if
   taken from Steam; the names drawn on the broadcast are the league's own, but the rule for
   storing them should be the owner's.
8. A second calibration pass on DLNS-only games once more of them have API snapshots.
9. Live capture from the stream URL end to end (blocker B2: terms not read; only VODs used).
10. Scene awareness from obs-websocket to pause reading during desk segments instead of
    relying on the HUD gate alone.
11. Windows and Linux: Apple Vision OCR is macOS only. The glyph reader is the portable path;
    the post-game scoreboard reader has no portable equivalent yet.
12. Correction tooling: corrections are rows in the database (`set_match_id`, `set_sides`,
    `void_event`) with no interface to enter them.
