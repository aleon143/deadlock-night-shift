# Review log (live intelligence)

Codex reviews this project read-only; the reports are in [reviews/](reviews/). Each finding
gets a verdict here. "Test" names the regression test. This log is separate from the
dashboard's `docs/review-log.md`, which this project does not touch.

## CV and engine, round 1 ([report](reviews/live-intelligence-cv-engine-r1.md))

All 21 findings were confirmed and fixed. Tests are in `tests/test_engine_review.py` (engine)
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

Found while fixing, not in the report:

| Finding | Fix |
|---|---|
| The first frames of a new game were stored under the previous match until the new ID had enough votes | The game starts at the first read of its ID and those frames are re-keyed; the ID is read on the first frame after a break. Covered by `r1_1` |
| The NA finals VOD shows game 2 twice with the same match ID | D20 |

After the fixes, the three cached scans were evaluated again against the API: deaths matched
47 of 47 (game 1), 53 of 53 (game 2) and 53 of 53 (second airing of game 2), with every
matched death credited to the right side. Details in [reports/cv-eval.md](reports/cv-eval.md).
