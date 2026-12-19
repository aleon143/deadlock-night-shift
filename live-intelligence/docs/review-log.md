# Review log (live intelligence)

Codex reviews this project read-only; the reports are in [reviews/](reviews/). Each finding
gets a verdict here. "Test" names the regression test. This log is separate from the
dashboard's `docs/review-log.md`, which this project does not touch.

## CV and engine, round 1 ([report](reviews/live-intelligence-cv-engine-r1.md))

All 21 findings were confirmed. Round 2 found 13 of the fixes incomplete; see below. Tests are in `tests/test_engine_review.py` (engine)
and `tests/test_review_r1.py` (the rest), named `test_r1_<finding>_…`.

| # | Sev | Finding | Verdict | Fix |
|---|---|---|---|---|
| 1 | P0 | `id()` of a freed match reused, merging two games' rows | Confirmed | The pipeline holds the match object itself. Test `r1_1` (30 consecutive games) |
| 2 | P0 | Source IDs collide (same file stem; repeated device captures) | Confirmed | Decision D18. Tests `r1_2` (two) |
| 3 | P1 | Team total misread ("4k" for 41k) reached the model | Confirmed | A total must agree with the six player boxes of its frame; a total older than 15 s is unknown. Test `r1_3` |
| 4 | P1 | Highlights of a finished game changed the current game | Confirmed | Frames showing a finished game's ID are quarantined before any tracker sees them (D20). Test `r1_4` |
| 5 | P1 | Live clock suppressed for 150 s after a replay over a pause | Confirmed | Separate track for the return to live. Test `r1_5` |
| 6 | P1 | Confirmed events while the bar colours contradicted the sides | Confirmed | Faction-dependent updates are skipped on such frames; a flipped mapping resets per-screen trackers and marks kills incomplete. Tests `r1_6` (two) |
| 7 | P1 | Zero kills reported when portraits were never read | Confirmed | Portrait coverage is tracked apart from the clock; recent kills recover 180 s after a gap, the total does not. Tests `r1_7` (two) |
| 8 | P1 | Death time taken from the confirming frame, across pauses and cuts | Confirmed | Time of the first dead frame; a death first seen after a cut is `uncertain`. Tests `r1_8` (two) |
| 9 | P1 | Probability published while paused | Confirmed | D19. Test `r1_9` |
| 10 | P1 | Late or corrected match ID left mixed keys; voided events returned | Confirmed | D17; rename rewrites the stored state JSON; a rebuild rewrites each frame's match and clock columns. Tests `r1_10` (four) |
| 11 | P1 | Decoder and capture failures looked like a normal end | Confirmed | ffmpeg's exit code and last error text raise `SourceError`; a producer's exception reaches the consumer. Tests `r1_11` (two) |
| 12 | P2 | 180 s souls feature changed with pause length | Confirmed | History keyed by game second, baseline nearest to t−180, scaled. Test `r1_12` |
| 13 | P2 | `stale_s` always 0; never `stale` | Confirmed | Real value; `stale` after 5 s. Tests `r1_13` (two) |
| 14 | P2 | Resume changed which frames read the match ID | Confirmed | The frame count is restored. Test `r1_14` |
| 15 | P2 | Clock re-acquired from scratch after a reset | Confirmed | The accepted track is kept. Test `r1_15` |
| 16 | P2 | Slot mapping invented when there was no evidence | Confirmed | Unresolved (`None`) without two full snapshots, without known sides, or on a tie. Tests `r1_16` (two) |
| 17 | P2 | Classifier training could mix games and score its own training set as held out | Confirmed | Frames chosen by the engine's match segment and trusted clock; the same match in both sets is refused. Tests `r1_17` (two) |
| 18 | P2 | Evaluation ignored which side a death was credited to; partial scans looked like misses | Confirmed | Sides checked per matched death; recall over the observed part reported next to whole-match recall. Tests `r1_18` (two) |
| 19 | P2 | A second scan duplicated rows; stale enrichment used silently | Confirmed | Scans merge by timestamp; an enriched copy not made from the current file is an error. Test `r1_19` |
| 20 | P2 | Output paths could leave the project | Confirmed | D21. Test `r1_20` |
| 21 | P2 | CLI offered readers that are not in the checkout | Confirmed | A clear error naming the reader that works. Test `r1_21` |

## CV and engine, round 2 ([report](reviews/live-intelligence-cv-engine-r2.md))

19 findings, all confirmed. 8 of the round-1 fixes were verified, 13 were found partial; the
round-2 findings cover those. Tests: `tests/test_engine_review_r2.py` and
`tests/test_review_r2.py`, named `test_r2_<finding>_…`. Back-dating a game's start (added in
round 1) was removed rather than repaired.

| # | Sev | Finding | Fix |
|---|---|---|---|
| 1 | P0 | A full rerun overwrote the original match (reproduced on the real VOD order) | D20. A rename onto another stretch of video is refused. Tests `r2_1` (three); the real VOD order was replayed by hand, result in reports/cv-eval.md |
| 2 | P0 | Session IDs collided within a second; fingerprint skipped the middle; reused live ID overwrote frames | D18. Tests `r2_2` (three). The fingerprint is still a sample, stated in D18 |
| 3 | P1 | One read of a finished ID followed by unreadable IDs still reached the trackers | The hold starts on one read and lasts until the current ID is read twice. Test `r2_3` |
| 4 | P1 | Back-dating left snapshots under the old key and could reach behind a real boundary | Back-dating removed. Frames between the first read of a new ID and its confirmation belong to no match. Tests `r2_4` (three). Without a break and with a clock that happens to continue, one frame can still reach the old game before the second read |
| 5 | P1 | A correction that moved a game's start changed event IDs, undoing a void | D17. Test `r2_5` |
| 6 | P1 | Soul cross-check accepted impossible totals; a total without boxes was believed by repetition | D23. Tests `r2_6` (two) |
| 7 | P1 | Names were voted from frames with contradicting colours; probability still published | Names only from consistent frames; no features on a contradicting frame nor on the next one. Test `r2_7` |
| 8 | P1 | Missing portraits still gave zero kills and a stale alive count | Coverage is checked per portrait on every trusted frame. Tests `r2_8` (three) |
| 9 | P1 | A capture device that stops delivering looked like a normal end | `SourceError`. Test `r2_9` |
| 10 | P1 | A failed `--replace` scan emptied the previous cache | Published only on success. Test `r2_10` |
| 11 | P2 | Recent-kill window never recovered after a side flip; unobserved time counted twice | One accounting, by full coverage. Tests `r2_11` (two) |
| 12 | P2 | A death first seen after a cut was `confirmed` when portraits came a frame late | Uncertainty is kept per portrait until its first reading. Test `r2_12` |
| 13 | P2 | A failed rebuild left a mix of old and new rows | One transaction. Test `r2_13` |
| 14 | P2 | Leaving early could not stop a producer blocked in a read | The source is cancelled and the thread joined. Test `r2_14` |
| 15 | P2 | ffmpeg diagnostics unbounded; signed URLs in errors | Last 12 lines kept in memory; URLs lose user info and query. Test `r2_15` |
| 16 | P2 | Slot mapping accepted incomplete snapshots | Two snapshot times with all six boxes and all six API values. Test `r2_16` |
| 17 | P2 | "Observed" recall counted deaths nobody watched | Observable only if all portraits were read just before and just after. Tests `r2_17` (two) |
| 18 | P2 | Scan folders keyed by file name; enrichment stamp taken after the fact | A folder is bound to one recording's fingerprint; the stamp is taken before reading and checked before publishing. Tests `r2_18` (two) |
| 19 | P2 | Enrichment and temporary files escaped the path check | D21. Test `r2_19`. Strip images inside a checked folder are not checked one by one |

Found while fixing, not in the report:

| Finding | Fix |
|---|---|
| The first frames of a new game were stored under the previous match until the new ID had enough votes | Round 1 back-dated the game and re-keyed the frames; round 2 showed that was unsound and it was removed. Now: the ID is read on the first frame after a break, and frames held back while a new ID is unconfirmed belong to no match. Covered by `r1_1`, `r2_4` |
| The NA finals VOD shows game 2 twice with the same match ID | D20 |

After the round-2 fixes all five scans were evaluated against the API; the numbers, and what
was and was not checked by eye, are in [reports/cv-eval.md](reports/cv-eval.md).
