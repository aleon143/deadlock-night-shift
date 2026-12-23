# Review log (live intelligence)

Codex reviews this project read-only; the reports are in [reviews/](../reviews/). Each finding
gets a verdict here. "Test" names the regression test. This log is separate from the
dashboard's `docs/project/review-log.md`, which this project does not touch.

## CV and engine, round 1 ([report](../reviews/live-intelligence-cv-engine-r1.md))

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

## CV and engine, round 2 ([report](../reviews/live-intelligence-cv-engine-r2.md))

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
was and was not checked by eye, are in [reports/cv-eval.md](../reports/cv-eval.md).

## CV and engine, round 3 ([report](../reviews/live-intelligence-cv-engine-r3.md))

Last round allowed (three per disagreement). 0 P0, 7 P1, 12 P2; of the round-2 fixes Codex
verified 5 and found 14 partial. Its recommendation was not to sign off. Sixteen findings are
fixed below, **none of these fixes has been reviewed**, and three are open for the owner.
Tests: `test_r3_<finding>_…` in `tests/test_engine_review_r2.py` and
`tests/test_review_r2.py`, and `tests/test_footage_replay.py` on the real scans.

| # | Sev | Finding | Verdict | State |
|---|---|---|---|---|
| 1 | P1 | A HUD gap released the rerun hold; predictions were published during the second airing | Confirmed | Fixed. A gap never lifts a replay hold. Tests `r3_1`, footage replay (NA) |
| 2 | P1 | A repeated misread ID started a phantom match with confirmed deaths | Confirmed | Fixed. Misreads are ignored (D22). Tests `r3_2` (two), footage replay (EU) |
| 3 | P1 | Unreadable IDs let the next game's first frames reach the previous one | Confirmed | Fixed. Any other ID holds from its first read; after a break frames wait for an ID (D24). Tests `r3_3` (three). The 15 s valve reopens the gap where no ID is readable at all |
| 4 | P1 | Structure events restored features on a frame with contradicting sides | Confirmed | Fixed. Test `r3_4` |
| 5 | P1 | `train_glyph` and `eval_minimap` could write outside the project | Confirmed | Fixed by the owning agents (see model and serve section) |
| 6 | P1 | A URL scan or a legacy folder could mix two recordings | Confirmed | Fixed. Files are always bound; a URL into a folder with rows is refused. Tests `r3_6` |
| 7 | P1 | Voiding a match end left the stored winner | Confirmed | Fixed. Test `r3_7` |
| 8 | P2 | Contradicting team names read before the mapping was confirmed can survive | Confirmed | Fixed. Names are counted only once the mapping exists. Test `r3_8`. Team attribution is not withheld while a registry conflict lasts |
| 9 | P2 | The soul band accepted impossible small totals | Confirmed | Fixed (D23). Test `r3_9` |
| 10 | P2 | Zero kills before portraits were read; alive count carried over a cut | Confirmed | Fixed. Tests `r3_10` (two) |
| 11 | P2 | A side flip in the first seconds disabled recent kills for good | Confirmed | Fixed. Test `r3_11` |
| 12 | P2 | Renaming within the same span can duplicate starts when footage is reprocessed in part | Confirmed | **Open** |
| 13 | P2 | A retry after a failed resume reused half-built state | Confirmed | Fixed. Test `r3_13` |
| 14 | P2 | Void corrections stored before the event-ID change no longer apply | Confirmed | **Open**. No such database exists outside this machine's demo files |
| 15 | P2 | Cancelling cannot interrupt a capture device blocked in a read | Confirmed | **Open** |
| 16 | P2 | Truncating ffmpeg output before redacting could expose part of a URL | Confirmed | Fixed. Test `r3_16` |
| 17 | P2 | A replacement scan with zero frames erased the previous one | Confirmed | Fixed. Test `r3_17` |
| 18 | P2 | Observed recall counted portraits the engine had rejected | Confirmed | Fixed in `eval/cv_eval.py` |
| 19 | P2 | The report overstated identity and side verification; ID error denominator wrong | Confirmed | Fixed in reports/cv-eval.md: 74 of 496, sides checked by hand against the registry and said so |

Found while fixing, not in the report:

| Finding | Fix |
|---|---|
| Frames whose clock was behind the live track still moved the match's last-seen time and fed the team-name vote | They return before touching the match. Footage replay (NA) |
| The stricter hold lost three real deaths (two in A3, one in B1) because IDs read with three digits missing held frames | D22 widened to dropped digits. Test `misread_rule_covers_dropped_digits_seen_on_footage`; all five games back to the round-2 counts |


## Model, minimap, glyph reader and service, round 1 ([report](../reviews/live-intelligence-model-serve-r1.md))

0 P0, 4 P1, 14 P2. All confirmed, all fixed, by the agent that owns each part and by the lead
for the service and the pipeline. **No second round was run: none of these fixes has been
reviewed.**

| # | Sev | Finding | Fix |
|---|---|---|---|
| 1 | P1 | The glyph reader's "unseen" game repeats a training match | Splits carry a match ID and a role; a split that shares a match with training is refused. Evaluated instead on the other broadcast (docs/readers/glyph-reader.md) |
| 2 | P1 | The model reversed the effect of a soul lead in long games | Time weights frozen after minute 40, coefficients constrained to be non-negative, retrained as v2. Cost: about 0.005 log loss at tier 3. Monotonicity tests from 20 to 75 minutes |
| 3 | P1 | The minimap tracker counted frames, not seconds, and could declare a standing structure destroyed above 1 fps | Evidence is elapsed time. Real readings replayed at 1, 2 and 6 fps as a test |
| 4 | P1 | Tier 3 used the Mid Boss claimant before it could be known | A claim counts 10 s after the kill. Live never supplies it, so tier 3 is not reached live |
| 5 | P2 | Acquisition stored player identifiers and unneeded API fields | Payloads are cut to an allowlist before they are written; the stored corpus was scrubbed (624 MB to 21 MB) |
| 6 | P2 | The service published contradictory or out-of-phase probabilities | Probabilities must sum to 1; outside `in_game` the probability is dropped. Tests in `tests/serve/test_serve_review.py` |
| 7 | P2 | A snapshot that cannot be serialised poisoned `/state` | Checked before it is accepted. Same tests |
| 8 | P2 | Joining late turned unknown structure history into zero losses | Counts are unknown until every structure's state is known; structures gone before joining are counted without an event. Test `structures_lost_before_joining…` |
| 9 | P2 | Minimap timing was reported from the first absence, not from the declaration | Both are reported; live latency is the declared one (held out: median +21 s, p90 +40 s) |
| 10 | P2 | The live glyph reader returned readings with zero confidence | Default threshold 0.9 |
| 11 | P2 | Partial occlusion gave a confident truncated number | Position check on digits; two occluded fixtures and a sliding-occluder test. An occluder in the plate's own colour over a leading digit is still undetectable |
| 12 | P2 | The glyph split let test frames decide training labels | The split is cut first; the label filter restarts per split |
| 13 | P2 | Interrupted downloads could finish with matches missing | Page size is in the cache name; a page that cannot advance raises |
| 14 | P2 | `Retry-After` was lost when retries ran out | A client-wide deadline survives; HTTP dates are parsed |
| 15 | P2 | A model bundle with an incompatible definition loaded silently | The manifest is validated; v1 bundles are refused |
| 16 | P2 | The report overstated what the evaluation shows | Test-set results are called exploratory, comparator sizes stated |
| 17 | P2 | Missing event lists became observed zeros in training | They raise; explicit empty lists stay valid |
| 18 | P2 | Evaluation rows lacked `label_source` | Added in the ML, glyph and minimap evaluators; mixed sources are refused |

## Second iteration: engine use of the new readers ([report](../reviews/live-intelligence-extras-r1.md))

Round 1 on commits `87a65e2..306fcd1`: 6 P0, 5 P1, 4 P2. All confirmed (Codex reproduced
each with scripts; I re-checked them against the code), all fixed with regression tests in
`tests/test_extras.py` named `test_r1_<finding>_…`. Not yet re-reviewed.

| # | Sev | Finding | Fix |
|---|---|---|---|
| 1 | P0 | Recorded games could get a rating cutoff of today, leaking later results, their own included | The cutoff is the archived start of the identified match; for a live capture (device, or `--live`) the wall time at its first prediction, kept for that match; otherwise no team is passed at all |
| 2 | P0 | A Mid Boss kill line was taken as the Rejuvenator claim; a steal (112691800: killed by sapphire, claimed by amber) went to the wrong side | Kill lines are pending events; only claimant evidence counts; the count is unknown while a kill is unresolved or two claimants conflict |
| 3 | P0 | A draft was reused for every later game; unsure and in-game drafts accepted | A draft must be confident, six distinct picks a side; read off-game only; used by the next match only, within 20 minutes |
| 4 | P0 | Banners alone counted as feed coverage; an unreadable claimant left the count at 0 | Coverage only from feed readings; unreadable claimant makes the count unknown |
| 5 | P0 | A side flip erased the feed-gap history | Only per-screen readings are reset on a flip |
| 6 | P0 | A clock step back exposed later claims and glow state | Claims counted only at or before t; ages must be non-negative |
| 7 | P1 | One misread player box (600 as 9000) produced an impossible soul distribution | The six must agree with a fresh team total, else None |
| 8 | P1 | An old glow state came back after a gap | State reset after a gap; refreshed only by agreeing readings |
| 9 | P1 | A voided Mid Boss event was still counted | Counted from non-voided events |
| 10 | P1 | Disputed team identities reached the model | Teams passed only when attribution is not in conflict and the two differ |
| 11 | P1 | Right after a gap, dead time read 0 from pre-gap state | Each portrait needs three readings after a break before alive or dead time are stated |
| 12 | P2 | The video comparison could use a frame after the snapshot | Only frames at or before it; chosen frame exported (all 28 were at offset 0) |
| 13 | P2 | The comparison mixed reading error with tier fallback | Same-tier baseline added and reported |
| 14 | P2 | D25 overstated its evidence; player boxes under 1000 were offset | Evidence limits stated; boxes use their real display precision |
| 15 | P2 | The start-time test never tested a recorded game | Tests with a mocked archive, an unidentified recording and a live capture |

## Second iteration, round 2 ([report](../reviews/live-intelligence-extras-r2.md))

Range `74cc9c7~1..381de54`. Round-1 verdicts: 6 verified (#5, #7, #9, #10, #12, #13), 9 not
fixed or reopened. Verdict: do not sign off. Every finding was reproduced by Codex with a
concrete case; none is disputed. All fixed below with a regression test named `test_r2_<n>_*`
unless stated.

| # | Sev | Finding | Fix |
|---|---|---|---|
| 1 | P0 | Live cutoff = wall time at first prediction, keyed by object id; rebuilds took a new wall time | Kickoff estimated once as wall time minus game clock, stored in `meta` by source and match; a rebuild reuses it or passes no team. Archived start still first, now tested through the real `load_match`. The model side (results count only once their game ended) is in the ML fix of #2 |
| 2 | P0 | Results were available from kickoff, so overlapping games leaked unfinished results (153 pairs; draft prior) | A result counts once its game ended (start + duration), in the context table and the bundle history; model v4 (`docs/how-it-works/model.md`). Ablation regenerated: no conclusion changed; draft weight 0.218 -> 0.077 |
| 3 | P0 | Context-head CV fitted on features that included held-fold outcomes | Forward-chaining time folds, each fold's features rebuilt from results that ended before it; test flips a held outcome and checks the fold's fitting inputs. Chosen L2 moved to the grid edge (noted) |
| 9 | P0 | Feed hero accuracy was scored on pairs chosen by hero agreement | Pairing by time and sides only; crowded windows reported apart. Held-out known victim heroes now 17/28 and 23/25 on unambiguous pairs (was 32/46 and 40/45) |
| 13 | P1 | Objective lines double-matched and a walker matched a core; objective 8 labelled as non-walker | One-to-one typed matching; shared ID table. Now 8/10, 9/11, 8/8, 8/9, owner side all right. The corrected classifier was installed on 2026-12-19 on the owner's instruction; scans re-enriched, checks re-run (docs/readers/killfeed.md) |
| 14 | P1 | "9 of 18 extras" was wrong; extra detections confused with count error | 16 extras; the two measures separated (now 11 of 16 revives, net error 3, see the report) |
| 15 | P1 | Rejuvenator agreement was with a duration proxy, called API truth | Labelled `weak` proxy; abstentions with coverage; of the 56 snapshot values, 46 are certain zeros (api), 5 manual (5/5), 5 proxy only |
| 16 | P1 | Scene training printed one accuracy over manual and weak rows | Reported per source: manual 0.9977 (3,521), weak 1.0 (33) |
| 18 | P2 | Feed crops checked against the video on disk, not the cached crops | Fingerprint stored with the crops; the four existing caches verified (frame lists and 12 re-decoded crops each) and given sidecars |
| 4 | P0 | Replay-banner frames could start a match, finish the live one, or supply a draft | A replay-labelled frame returns before draft, result, identity and clock |
| 5 | P0 | The last credit spent on a revive cleared the flag first, so the revive became a kill (112691800 at 1015) | Icons seen within 8 s still count as held. On footage, kill-count error over four games 5 -> 4 |
| 6 | P0 | Revives were published to the overlay as kills | Published as `revive` on the revived side; the overlay marks `uncertain` events |
| 7 | P0 | One side's credit box gave a complete count for both; credits back on after a gap without a claim on record | Coverage per faction, both required; credits on at the first reading after a reset with no claim on record end that side's completeness |
| 8 | P0 | Unfinished glow runs crossed clock step-backs and long gaps | A run breaks when the previous reading is 12 s old or later than this one |
| 10 | P1 | Both credit boxes switching on together committed the first side's claim | Contradictory evidence on one frame commits nothing and leaves the count unknown |
| 11 | P1 | A stray line of the other side set the claim time; the count stayed known while votes were open | Claim timed by the winner's first line; count unknown while votes are open; `mid_boss_eval` reports `decided_delay_s` |
| 12 | P1 | Portrait heroes could give one hero to both sides | Context withholds both lineups unless the twelve are distinct |
| 17 | P2 | Three readings after a gap counted even when they disagreed | The slot counts again only after three agreeing readings in its state |
| 19 | P2 | Cutoff, jitter, comparison and precision tests were weak | Archive-backed and rebuild cutoff tests, one-second jitter test (found and fixed: coverage now tolerates 2 s of clock jitter), `tests/test_model_on_video.py`, player-box midpoint test |
| 20 | P2 | D25 misstated the sample boundary and the discrepancy | Corrected in decisions, the report and the engine comment |

## Second iteration, round 3, the last allowed ([report](../reviews/live-intelligence-extras-r3.md))

Range `381de54..254445a`. Round-2 verdicts: 13 verified, 7 not fixed. 9 new findings. Verdict:
do not sign off. No fourth round (CLAUDE.md: three rounds, then the owner decides). Fixed
after the round, with tests `test_r3_*`, and **not reviewed again**:

| # | Sev | Finding | Fix | State |
|---|---|---|---|---|
| r2 #1 | P0 | A delayed capture's estimated cutoff still admits later results | Live ratings only once the match ID is read; archived start if archived, else the stored kickoff under the ID (D30) | Partly: results of other games that ended during a long delay can still enter. Moot while v5 uses no team rating (D32) |
| r2 #3 | P0 | Elo K and half-life are tuned on all training folds, so CV inputs still depend on held folds | Not fixed. The outer validation and test splits never enter tuning or fitting; the effect is on the L2 choice (already at the grid edge) | Resolved 2026-12-19 on the owner's instruction: Elo tuned per fold (choices recorded per fold, leakage tests), result unchanged and not significant under a rule set beforehand; team context removed, v5 ships without it (D32). Not reviewed by Codex |
| r2 #7 | P0 | Feed coverage overrode credits found on with no claim on record | That case now makes the count unknown whatever the feed showed | Fixed |
| r2 #10 | P1 | Staggered credit icons on both sides committed the first side (109111762 at 2 fps) | Icon claims wait 10 s; the other side appearing meanwhile leaves ownership unknown (D31) | Fixed; claims decided 10 s later |
| r2 #14 | P1 | cv-eval.md still said 9 revives, error 5 | Updated (now 10 of 16, error 4, after r3 #2) | Fixed |
| r2 #15 | P1 | The 46 zeros called certain from the API | Called inferred (`weak`); 109111762 example cited | Fixed |
| r2 #19 | P2 | Cutoff tests did not exercise late identification or resume | Test through the real Pipeline and store: no rating before the ID, one kickoff under the ID, `resume()` reuses it | Fixed |
| 1 | P0 | Clock jitter dropped all pending claim votes and published 0 | Only votes dated after the frame are dropped | Fixed |
| 2 | P0 | One unconfirmed credit reading turned a real kill into a revive | Only confirmed icons count as held. Costs one real revive in 109111762 (net kill error 3 -> 4) | Fixed. Correcting a revive later when a long countdown follows is not built |
| 3 | P0 | Kickoff key changed on identification; `--fresh` kept old kickoffs | Keyed by match ID only, provisional matches get none; `--fresh` deletes them | Fixed |
| 4 | P1 | Portrait evaluator labelled 0 after the last labelled tile | Returns not-labelled; 109130915 manual precision 0.997 -> 1.000 | Fixed |
| 5 | P1 | Unknown API killer counted as a correct side | Not scored; 109111762 sides 63/63 (+1 unscored), time-only 59/63 | Fixed |
| 6 | P1 | D28 cited v3 intervals | v4 intervals per tier; combined state features +0.0026 stated | Fixed |
| 7 | P2 | A side-incompatible pair could be unambiguous | Exactly one compatible candidate each way, and the pair compatible | Fixed (held-out numbers unchanged) |
| 8 | P2 | An interrupted crop dump could mix recordings | Written to a new folder, each write checked, swapped in whole | Fixed |
| 9 | P2 | model.md said the report was still v3 | Updated; the report heading now follows the model name | Fixed |


## Week-40 work (D33-D36, pro adaptation), round 1 ([report](../reviews/live-intelligence-week40-r1.md))

All 16 confirmed. Fixes on branches `fix/w40-feed` (1, 2, 11, 14), `fix/w40-deaths` (3, 4, 8, 9, 10, 12), `fix/w40-style` (13), the rest on the research branch. After all fixes: kills one-to-one unchanged (week 40 167 / 172, finals 218 / 219), feed scores unchanged. **The fixes are unreviewed.**

| # | Severity | Finding | Resolution | Status |
|---|---|---|---|---|
| 1 | P0 | Witness use keyed by `id(ev)`; ids reused after expiry (non-deterministic) | Count kept on `FeedEvent.witnessed`; test of 60 create/consume/expire rounds | Fixed |
| 2 | P0 | Compact feed gave Mid Boss coverage with no claim reader | `feed_compact` flag: once a compact line is seen, only credit boxes give coverage. Before the first compact line the style is unknown | Fixed |
| 3 | P0 | A countdown lapse made a second death in one respawn; stale countdown started a death | Per-slot death episode with projected respawn; a confident 0 clears countdown evidence; reset on coverage break and side flip | Fixed |
| 4 | P0 | A future-dated kill reached cumulative kills after a clock step back | Pending deaths held while the clock is behind them; `features()` leaves out deaths after `t` | Fixed |
| 5 | P0 | Lambda prior calibrated on all DLNS train, tuning labels included | Prior recalibrated on the inner fit part only; rerun: lambda 0.1 -> 0.01 at tiers 1-2, refit +0.0036 / +0.0045, still rejected (model.md) | Fixed |
| 6 | P0 | Report gave one match's log loss as the three-match result | Attributed to 85214988; pooled 26 snapshots added (API 0.418, video 0.429 / 0.429 / 0.427) | Fixed |
| 7 | P0 | Countdown coverage 0.81 / 0.994 had no API-labelled denominator | Replaced by `tools.eval_portraits` (api): 0.768, 0.775 on week 40 (85225088 unmappable), finals 0.966; old figures withdrawn | Fixed |
| 8 | P1 | One non-game frame or accepted jitter flushed pending deaths | Pending deaths settle only at match result, 12 s without HUD, coverage break or window expiry | Fixed |
| 9 | P1 | Pre-gap lines witnessed post-gap deaths; match change dropped pending deaths | Coverage break settles then clears tracked lines; `_start_match` settles against the outgoing match and emits under its key | Fixed |
| 10 | P1 | Line first seen at +10 s could not get its second frame | `WITNESS_WAIT_S` 10 -> 11; tests at +9 / +10 / +11 s | Fixed |
| 11 | P1 | One kill frame plus one objective frame confirmed a death | Per-kind frame counts; `confirmed('kill', 2)` in the engine and the reader evaluation (scores unchanged) | Fixed |
| 12 | P1 | Voided deaths took witnesses and reliability history | Event id resolved first; a voided death is emitted voided at once and takes nothing | Fixed |
| 13 | P1 | Feed style misdetected both ways | Compact lines must sit on the line grid (y = 204 + 40k, ±2 px; fitted on 85214988 and the finals); `FeedStyle` confirms the style per broadcast after 3 kill frames; before that only kills pass. False compact entries on finals 3 -> 0, classic claims/objectives on week 40 26 / 10 -> 0, scores unchanged. The grid is a week-40 constant: another compact broadcast may need its own | Fixed |
| 14 | P2 | Missing or short fingerprint crashed the engine | `_trackable` keeps malformed entries out of the tracker; claim lines still read | Fixed |
| 15 | P2 | Compact evaluation said every death was observed | Observed denominators 54/54, 59/60, 58/58 in killfeed.md; near-held-out stated | Fixed |
| 16 | P2 | One-to-one scorer had no label_source and took missing deaths as zero | `label_source: api`; a missing `death_details` list is refused; tests | Fixed |

## Week-52 work (D38-D40), round 1 ([report](../reviews/live-intelligence-week52-r1.md))

Range `20294b5..ec4c12a`. Verdict "do not sign off". All 12 confirmed: each scenario is now a
regression test (`tests/test_week52_r1.py`, `tests/test_id_misreads.py`): 14 of the 15 new
tests fail on the reviewed code (#12's added ID test isolates a rule that already held). Fixing #2
exposed a related pairing error (a death taking an earlier line before its own was
confirmed); fixed in the same pass. After: kills one-to-one week 52 175 -> 176 of 178 (extra
3 -> 1, net error 0 -> 1), week 40 169 of 172 and finals 218 of 219 unchanged. **The fixes
are unreviewed.**

| # | Severity | Finding | Resolution | Status |
|---|---|---|---|---|
| 1 | P1 | One compact kill line confirmed two Rejuvenator revives (capacity gained on screen) | A revive takes only a line that has witnessed nothing (`take_feed_witness(fresh_only)`) | Fixed |
| 2 | P1 | A revive could take an ordinary death's only line inside its 3 s window | Ordinary deaths pick lines first; a revive resolves only after `WITNESS_WAIT_S`, also at settlement. Follow-up: for its first 3 s a death takes only a line from 3 s before it on (`NEAR_S`, `NEAR_WAIT_S`) | Fixed |
| 3 | P1 | D38 kept readings either side of a gap combining, so a death could be dated 9 s | A lapse always breaks the portrait's run; the floor only spares completeness. A death whose onset is at or before 30 s is a misreading (relies on the floor, recorded) | Fixed |
| 4 | P1 | A pause (frozen countdown) could set a healthy classifier aside and double-count a death | The stuck tally counts one reading per second of game time | Fixed |
| 5 | P1 | A coverage break erased the counted death's projected respawn, so the same countdown made a second death | `episode_end` survives a coverage break (a new match makes a new tracker) | Fixed |
| 6 | P1 | A counted revive was published as a confirmed revive of the victim side | Published as the kill; the revive guess stays in evidence | Fixed |
| 7 | P2 | A dead-at-first-sight misreading left the portrait dead (alive counts wrong, an early countdown death lost) | The portrait is set alive and held: until the classifier reads it alive once, only a ticking countdown makes it dead | Fixed |
| 8 | P2 | Unwitnessed revives lowered the feed's witness share | Revives are left out of the witness history | Fixed |
| 9 | P2 | A wide objective panel with its word hidden or missing became a kill | `panel_text` gives friendly / name / unreadable (too little text, or a score between 0.53 and 0.6); over 140 px only "name" is a kill. Residual: a partly hidden word can still score as a name; a kill line only confirms a portrait death, never makes one | Fixed (residual documented) |
| 10 | P2 | `{}` from the archive was stored as a held API check | Roster must be 6 a side with `death_details`, else status `unusable` and nothing stored | Fixed |
| 11 | P2 | "No other portrait over 16 %" is false (24.7 % on 109111762, per Codex's replay); backlog residuals wrong | Comment scoped to week 52 with the higher finals figure; residuals restated from the new run | Fixed |
| 12 | P3 | Two tests did not isolate their fix | Full-length unrelated ID at 0.5 added; panel tests now exercise `is_kill_panel`, which the reader calls. A full synthetic compact line through `read_killfeed_compact` is not built | Fixed (partly) |

## Week-52 work, round 2 ([report](../reviews/live-intelligence-week52-r2.md))

Range `ec4c12a..4fcb6f9`. Verdict "do not sign off": round-1 #1, #4, #5, #6, #8 resolved; #2,
#3, #7, #9, #10, #12 partly; #11 not. New findings A-H below. Regressions in
`tests/test_week52_r2.py`: 9 of its 10 tests fail on the reviewed code (E's future-date case
passes there too, so it does not reproduce Codex's exact sequence). After: totals unchanged
(week 52 176 of 178, 1 extra; week 40 169 of 172; finals 218 of 219), compact feed scores
unchanged in all six games. Remaining week-52 misses: 867 s of 100512229, 1276 s of
100521177. **The fixes are unreviewed.**

| # | Severity | Finding | Resolution | Status |
|---|---|---|---|---|
| A | P1 | A revive took a line an ordinary death was still waiting for (inside `NEAR_WAIT_S`) | Greedy per-death resolution replaced by a joint assignment, recomputed every frame over all waiting deaths (`Engine._assign`, scipy `linear_sum_assignment`): ordinary deaths first, then revives (fresh lines), then smallest gaps. A line stays reserved for the death it suits best until that death is decided | Fixed |
| B | P1 | The near rule let a death take the only line of a second known death | Same joint assignment: the number of witnessed deaths is maximised before time gaps | Fixed |
| C | P1 | Deaths dated at or before 30 s still possible (order-dependent completeness, an early witness, first sight judged on the confirming frame) | An onset at or before 30 s is a misreading regardless of completeness; a witness at or before 30 s never dates a death; first sight is judged on its first reading | Fixed |
| D | P1 | One stray alive reading ended a misread hold | The hold ends after 3 alive readings in a row (`MISREAD_RELEASE_READS`) | Fixed |
| E | P2 | Deaths still waiting at the end of a recording were lost; settlement at a break could publish a death dated after the clock | `Engine.finish()` decides them, called by `cv_eval.run_engine` and `Pipeline.run` at a genuine end; at a break a death dated after the clock is decided but published when the clock reaches it (`_deferred`) | Fixed |
| F | P2 | A solid overlay on an objective panel still reads as a name | Partly disputed with evidence: blob size and fill ratio of the text mask were measured on every opposing panel of weeks 40 and 52 and overlap between names and blocks, so no reliable occlusion test was found. Taken: a short panel scoring between names and FRIENDLY ("ambiguous", what a partly hidden word gives) is no longer a kill; no real short panel of either week scores there. Residual documented in the reader | Partly fixed, residual documented |
| G | P2 | A duplicated player row passed the roster check | Twelve distinct slots and distinct account IDs required; malformed death records are unusable | Fixed |
| H | P2 | 16 % claim and residual list still wrong | Engine comment and report give 17.0 % (week 52) and 24.7 % (others) from Codex's tally; residuals from the current run; event-level assignment changes on other games noted | Fixed |


## Week-52 work, round 3, the last allowed ([report](../reviews/live-intelligence-week52-r3.md))

Range `4fcb6f9..8d69528`. Verdict "do not sign off". Codex reproduced every aggregate (finals
218 of 219, week 40 169 of 172, week 52 176 of 178 with 1 extra; compact feed scores; 17.0 % /
24.7 %; residuals 867 and 1276). Round-2 B and C resolved; A, D, E, F, G, H partly. Findings below:
three rounds were spent, so the owner decided (2026-12-20): fix all and run a fourth round. Fixed
as D40c with `tests/test_week52_r3.py` (21 tests, 16 fail on 8d69528; the other 5 are controls)
and `tests/test_week52_r3_readers.py` (18). After: week 52 175 of 178, 1 extra (one fewer, see
#1); week 40 169 of 172; finals 218 of 219; compact feed scores identical in all six games.
**The fixes are unreviewed until round 4.**

| # | Severity | Finding | Resolution | Status |
|---|---|---|---|---|
| 1 | P1 | `_assign` drops the capacity unit it chose; `use_line` takes the next unit, so one compact line can witness a revive and an ordinary death (2 kills) depending on whether frame 310 exists or the recording ends at 308 | Units carry identity (`fresh` own line vs duration-inferred) from `_assign` to `use_line`; ordinary deaths are assigned first, revives only on events no ordinary death holds; an event a revive used gives no other unit. Cost: 100521177 at 961 s no longer pairs. First written as "its own line was never read"; Codex r4 B showed that wrong: the tracker merged the 958 line into the 948 event across a pause | Fixed |
| 2 | P1 | Contested assignments committed before a visible competing line confirms (revive 300 / ordinary 305 / lines 302, 306; ordinary 380, 390 / lines 390, 391; revive 300 / line 302 / ordinary 311) | A side's deaths wait while a line that could serve one of them is read but unconfirmed, up to 2 s past the deadline (`PENDING_LINE_GRACE_S`); a revive decides no earlier than its line's start + 12 s + 2 s (`PORTRAIT_CONFIRM_LAG_S`) | Fixed |
| 3 | P1 | `_hold_alive_run` survives unread readings and coverage breaks, so alive 31-32, unread 33-45, alive 46 releases the hold: false kill at 47 | `_hold_alive_run` reset on an unread reading, a debounce break and a coverage break | Fixed |
| 4 | P1 | A line at or before 30 s can still confirm a kill (lines 29 and 31 give 2 deaths, line 31 alone 1) | `feed_units` and `pending_lines` skip lines starting at or before 30 s, so they confirm nothing and enter no reliability history | Fixed |
| 5 | P1 | Deferred deaths are skipped at a confirmed match result; `_postgame()` takes kill totals before settlement | `_postgame` settles both queues up to the final game time (or the last clock) before recording `engine_kills`; settlement events precede `match_end` | Fixed |
| 6 | P2 | `finish()` drains `_deferred` past the last clock; with no watched feed a death dated 36 is published on the tick at 35 | The no-feed path defers a death dated after the clock; `_settle_pending(t)` keeps deferred deaths past `t` at every settlement; the HUD-gone path settles up to the last clock; what is left is published only by the end-of-recording tick, which has no clock | Fixed |
| 7 | P2 | EOF settlement leaves the final evaluation tick, its features and `Pipeline.last_snapshot` stale; `resume()` loses finalization | `Engine.finish_tick()`: phase `finished`, no clock, state and features after settlement; `cv_eval.run_engine` appends it (earlier ticks untouched); `Pipeline.finish` stores, refreshes `last_snapshot` and publishes it, and marks the source finished (`meta`), so `resume` settles again; an interrupted run is not marked | Fixed |
| 8 | P2 | Occlusion: a whole-mask solid rectangle on a short panel still reads as a kill; "no feature separates" is too broad (Codex: 0 of 4,179 accepted real panels are a whole-mask rectangle) | A panel whose whole text mask is one filled block (fill >= 0.95, >= 100 px) reads `solid`, never a kill; 0 of 4,424 real panels rejected (highest fill 0.771); claim narrowed; complete-reader regressions through `read_killfeed_compact`. Residual: 45-65 px of FRIENDLY under a white block still reads as a name | Fixed (residual documented) |
| 9 | P2 | Roster accepts `"2"`, `-5`; `[]` raises an uncaught TypeError; booleans and fractional death times coerced | Slots must be the integers 1-12, account IDs distinct non-bool integers, death times integers (or integral floats), types checked before sets; fixture uses slots 1-12 (all 548 archived payloads do) | Fixed |
| 10 | P2 | The 1276 miss is BRAEDEN (slot 3, hero 77) behind a chat bubble, not the long-name player; five-case grouping and finals dates (1753, 1744) need correcting | Report and backlog corrected from the frames: long names 3 (272, 947, 1681), chat bubble 1 (1276, LOMEIN kills BRAEDEN), kill-streak banner 1 (2278, cause not traced); finals dates 1744 -> 1753 and 1754 -> 1744 | Fixed |
| 11 | P3 | EOF tests do not exercise `cv_eval.run_engine` / `Pipeline.run`; the clock reversal exceeds the 1.6 s tolerance | Integration tests drive `cv_eval.run_engine` from a written scan and `Pipeline.run`; the deferred case asserts the deferral; the misleading r2 test comments fixed | Fixed |

## Week-52 work, round 4, owner-approved extra round ([report](../reviews/live-intelligence-week52-r4.md))

Range `8d69528..97f97c3`. Verdict "do not sign off". Codex reproduced every aggregate (finals 218
of 219, week 40 169 of 172, week 52 175 of 178 with 1 extra; feed scores; panel measurements;
548 rosters). Round-3 #4, #9, #10 resolved; #1, #2, #3, #5, #6, #7, #8, #11 partly. Two items
were corrected at once because they were errors in what this branch had just stated or shipped
(A: a crash; B: a false explanation). The owner then chose (2026-12-20) to fix the findings that
affect live running (D, E, F, H, I, J) without a fifth round, and to measure how much kill
accuracy matters (`docs/reports/kill-sensitivity.md`: v5 moves by at most 0.7 points on the
engine's real kill errors; a 3-kill error moves it at most 1.3 points at p90). Fixed as D40d with
`tests/test_week52_r4.py` (14 tests, all fail on 47eba21); totals unchanged (week 52 175 of 178,
week 40 169 of 172, finals 218 of 219). B (code), C and G stay open: about one kill a game, which
the sensitivity measurement puts well inside the noise. **D40d is unreviewed.**

| # | Severity | Finding | Response | Status |
|---|---|---|---|---|
| A | P1 | `StateBus.PHASES` lacked `finished`: a recording ending with serving on raised `SchemaError` and subscribers kept the old state | `finished` added to the validator; regression runs `Pipeline.run` with the real `StateBus` | Fixed |
| B | P1 | Ordinary-first assignment can drop a revive's only line on a tie (revive 300, ordinary 303, lines 302 and 304); the 961 explanation was wrong: the feed tracker merged the DMB line (958) into the 948 event across a pause; the BRAEDEN line was read and used | Explanation corrected in the report, backlog, decisions and this log after checking crop 7687. Code (tie-break for revive capacity; split replacement compact lines across a pause) | Docs fixed; code open |
| C | P1 | Pending portrait runs are not reserved for (ordinary deaths 300/301, lines 288/300); `PORTRAIT_CONFIRM_LAG_S` is not enforced when readings are missing | Reserve for provisional runs with an explicit debounce bound | Open |
| D | P1 | A short HUD loss (not an unread portrait) still joins alive runs: false kill at 37 | Each slot's alive run counts only readings on consecutive frames (frame counter): a frame without the HUD, a replay, no clock or sides in doubt breaks it | Fixed |
| E | P1 | Result settlement compares the portrait time, but the death is dated by an earlier witness: a death dated 295 is left out of a result at 299 | `Engine._death_date` dates a death once, used by settlement, deferral and emission; a death decided after the result and dated past its final clock is kept with `after_result`, uncertain and not counted, so the result's totals stand | Fixed |
| F | P1 | The finished marker survives continuation, `--fresh` and bounded `--duration` runs | Only a genuine end marks a source finished: `Pipeline.run(ends_recording=False)` for `--duration`; `--fresh` clears the marker; `resume(continuing=True)` (the run script) clears it and leaves the engine unfinalized; a segmented run stores the same deaths as an uninterrupted one | Fixed |
| G | P2 | `take_feed_witness` bypasses the unit rules (no engine caller); an inferred unit stores the portrait time as `feed_witness_game_time_s` | Remove or route the helper; store line start, unit kind and death date separately | Open |
| H | P2 | Published totals and recent events can show a death after the clock (features already exclude it); outgoing settlement rides an incoming match's clocked tick | Published kill totals and recent events leave out deaths dated after the tick's clock, as the features do. Not changed: outgoing settlement at a clock-reset match change still rides the incoming match's first tick (its events keep the outgoing match key and totals) | Partly fixed |
| I | P2 | With sides unresolved but the clock advancing, waiting deaths are never resolved; EOF then shows kills where the last live tick had no features | With sides in doubt, waiting deaths still reach their deadlines on the advancing clock; with no clock for 12 s they are settled up to the last clock; the end tick offers no features when the last tick had none | Fixed |
| J | P2 | `None`/`[]` payloads raise `AttributeError` in the D38 check; an unusable recheck leaves an older "held" evaluation stored | A non-object payload is unusable; an unusable recheck deletes the earlier stored result | Fixed |
| P3 | P3 | Tests: permissive bus, `None` allowed for a feature that is 1.0, no continuation test | Real bus added (A); rest open | Partly |

## Late decisions (D40d-D45), round 1 ([report](../reviews/live-intelligence-late-r1.md))

Range `47eba21..8cbb560`. Verdict "do not sign off": 12 findings (3 P1, 9 P2). Codex reproduced
the souls figures, the Mid Boss claim distribution, week-55 kills and the week-55 tier-3
comparison, and found no API truth in live features. All 12 confirmed and fixed (D45a), each
with a regression test or regenerated report. Kills unchanged in all ten games (finals 218 of
219, week 40 169 of 172, week 52 175 of 178); alive and badge numbers identical on the fixed
engine.

| # | Severity | Finding | Response | Status |
|---|---|---|---|---|
| 1 | P1 | Sticky minimap evidence learned from replay frames before the engine rejected them; 24 finals-map replay frames declared whole bases lost | Reading no longer changes the evidence; `commit()` adds a frame only after `StructureFeed.live` accepts it (pipeline and replay); `test_minimap_round.py` | Fixed |
| 2 | P1 | A kill counted before the clock stepped back survived in `match_end` totals | `_uncount_after(final_t)` at the result: such kills leave the totals, become uncertain (`after_result`) and are stored again; `test_late_r1.py` | Fixed |
| 3 | P1 | Resuming a finished recording to continue cleared its finished mark and settled deaths even when no frame followed | The mark stays until `run` gets a new frame; a continuation with none settles again; `test_week52_r4.py` F | Fixed |
| 4 | P2 | Souls estimate used boxes accepted on an earlier frame of the same game second | Only boxes accepted on the frame itself | Fixed |
| 5 | P2 | First-span souls gain differed from training (zero baseline at 0:00) | Zero baseline within the first span; gain now at all 156 team-snapshots (143) | Fixed |
| 6 | P2 | Clock step back let later souls into the gain (and the wrong span) | Only values at or before the tick | Fixed |
| 7 | P2 | Badge hold limit restarted on a single dead reading or unbadged frame | Limit runs per death episode; only the portrait turning alive ends it | Fixed |
| 8 | P2 | All 20 badge-miss side-seconds were after the API's end | API comparisons stop at `duration_s` (144 side-seconds counted apart); D43's gain against the API is 0; after the end, badged dead portraits read alive 37 -> 16 side-seconds (HUD only) | Fixed |
| 9 | P2 | 0.7-point kill bound held only at snapshots; per-side budget allows opposite errors | Per-second measurement (tier 3 max 2.7, p90 0.3 points); opposite errors measured (+3/-3 recent: 5.0 points p90); target restated as a kill difference within 3 | Fixed |
| 10 | P2 | Simulated old-kill removals made impossible feature combinations | Removals only where those kills exist; eligible counts reported; tables regenerated | Fixed |
| 11 | P2 | Unreadable archive wrapper bypassed the D38 unusable path | Decode and wrapper errors go to the unusable path, which removes the earlier result; tests through `load_match` | Fixed |
| 12 | P2 | Round-map claims exceeded the evidence (shrines "never read wrongly"; tier promotion) | Frame errors and declared losses stated apart; tier promotion 37 of 41 | Fixed |

## Late decisions, round 2 ([report](../reviews/live-intelligence-late-r2.md))

Range `8cbb560..2a5e0bf`. Verdict "do not sign off". Round 1: #1, #4, #5, #6, #7, #12 resolved;
#2, #3, #8, #9, #10, #11 partly. Ten new findings (3 P1, 7 P2), all confirmed and fixed (D45b).
Codex again reproduced the kill totals (218/219, 169/172, 175/178, week 55 47/51) and the alive
figures, and found no API truth in live features.

| # | Severity | Finding | Response | Status |
|---|---|---|---|---|
| r1 #2, #3, #8-#11 | | Partly in r2 | Completed by r2 #2, #3, #5-#9 below | Fixed |
| 1 | P1 | A fresh pipeline resumed from the store lost the minimap geometry evidence; a resume at 9142 in `dzTBAt8Ec7c` declared amber's patron lost | Each observation stores its arc fills (`minimap_fills`); the rebuild commits them, so the evidence matches an uninterrupted run; test in `test_minimap_round.py` | Fixed |
| 2 | P1 | A voided scoreboard result still uncounted kills after its clock | The clock bound applies only when the result is not voided; test through a `void_event` correction | Fixed |
| 3 | P1 | A continuation failing before its first frame (source error, or the frame fails) lost the settled deaths | The rebuild of a finished recording stays uncommitted until the first new frame is processed; failure or an empty continuation rolls back and settles again; both paths tested | Fixed |
| 4 | P2 | An excluded kill was republished as a Rejuvenator revive | `after_result` deaths are left out of published events; the amendment is asserted on the result tick | Fixed |
| 5 | P2 | Corrupt DEFLATE (`zlib.error`) bypassed the D38 unusable path | Caught with the other decode errors; corrupt and truncated fixtures through `load_match` | Fixed |
| 6 | P2 | Tolerance and fight windows read the API past its end; `IndexError` with no eligible second | Every API read bounded to [0, duration_s); unscorable sides reported; real numbers unchanged | Fixed |
| 7 | P2 | After-end badge count presented as verified errors; `hud_only` not a contract value | Labelled `weak`, described as a count of badged portraits read alive (some are alive, as Codex found) | Fixed |
| 8 | P2 | A cumulative-only kill target fails for mixed-age errors (+3 as -3 old / +6 recent: 4.8 points p90) | Mixed-age grid; target on both the kill difference and the 180 s kill difference within 3 (tier 3 at most 2.5 points p90 in any mix) | Fixed |
| 9 | P2 | Old additions accepted at the first snapshot | Excluded; tables regenerated (old ±3 p90 1.30 -> 1.15 points) | Fixed |
| 10 | P2 | Report figures from an older engine or inconsistent across reports; a Brier interval claimed to include 0 | Regenerated on the current branch and reconciled; API labels and video inputs named; the tier-3 ±1 Brier interval excludes 0 (tiny cost) | Fixed |

## Late decisions, round 3, the last allowed ([report](../reviews/live-intelligence-late-r3.md))

Range `2a5e0bf..961a31c`. Verdict "do not sign off". Round 2: #1, #4, #5, #7, #9 resolved; #2, #3,
#6, #8, #10 partly. Round 1's remaining items: #2, #3, #10, #11 resolved; #8, #9 partly. Six new
findings (2 P1, 4 P2), all confirmed and fixed (D45c). Codex reproduced every regenerated figure
(11,116 tier-3 seconds, fight depth 34/42, souls gains 156/156) and found no API truth in live
features. Noted, not a defect: recordings stored before `minimap_fills` existed do not carry the
fills, so their resume guarantee needs reprocessing.

| # | Severity | Finding | Response | Status |
|---|---|---|---|---|
| 1 | P1 | A voided result still settled a waiting witnessed death against its clock and suppressed it (`end_read` with no final clock) | Whether the result is voided is decided first: a voided result settles and bounds nothing; `after_result` needs an accepted result (a winner) | Fixed |
| 2 | P1 | A continuation could still commit an unsettled recording: the source iterator built outside the recovery block; the periodic commit (every 20 frames) committed the first new frame before it finished | Iterator built inside the block; no periodic commit while a continuation is unconfirmed; the flag clears only after the explicit commit; both paths tested with the default interval | Fixed |
| 3 | P2 | An empty continuation no longer published the restored final state | `_restore_finished(publish=True)` on the empty path; test with a fresh `StateBus` | Fixed |
| 4 | P2 | An entirely unscorable scan crashed the alive report (`per_second_cost`, outcome draw) | Both report "unscorable"; end-to-end test with only postgame ticks | Fixed |
| 5 | P2 | The mixed-age grid was one-sided; a two-sided mix within the target gives 2.7 points p90 | Two-sided grid with joint eligibility (80 cases); target bound restated as 2.7 points p90 (steps of 3 tested) | Fixed |
| 6 | P2 | Rounding hid a second Brier interval that excludes 0 | Zero exclusion decided before rounding, three significant figures; both ±1 Brier intervals stated | Fixed |

**Owner decision (2026-12-21):** run three more Codex rounds (4 to 6) on the late decisions after round 3.

## Late decisions, round 4, owner-approved ([report](../reviews/live-intelligence-late-r4.md))

Range `961a31c..ea7693e`. Verdict "do not sign off", on one new P2. Every round-3 finding (1-6)
resolved, and every earlier one still open (r2 #2, #3, #6, #8, #10; r1 #8, #9) resolved. Codex
reproduced every figure in `data/eval/r11/kill_sensitivity.json` and the replay measurements.

| # | Severity | Finding | Response | Status |
|---|---|---|---|---|
| 1 | P2 | The first continuation frame is published before its commit; if the commit fails, the database and engine are restored but the overlay keeps the rolled-back live frame | On any failure before the continuation is confirmed, the restored final state is published again (a publish failure there does not mask the original error); test with a failing first commit (D45d) | Fixed |

## Late decisions, round 5, owner-approved ([report](../reviews/live-intelligence-late-r5.md))

Range `ea7693e..4195725`, broader `47eba21..4195725`. Verdict "do not sign off", on two P1
and four P2. Round-4 #1 is resolved for its reproduction; #3 and #4 below are what remained of
it. Codex again reproduced every figure in `data/eval/r11/kill_sensitivity.json` and the
replay measurements.

| # | Severity | Finding | Response | Status |
|---|---|---|---|---|
| 1 | P1 | A provisional match ID being confirmed changes the match key; `StructureFeed` took that for a new match, made a new tracker, and counted the same structures again (85214988: 2 amber walkers lost against 1, 4 sapphire against 3) | Confirmed. The feed now resets only when the match object changes; on a key change it keeps its tracker, late losses and mismatch state. Tests: a rename keeps one tracker and one loss; another match gets a new tracker (D45e) | Fixed |
| 2 | P1 | After an accepted result, a returning HUD of the same match was still processed as live play: a death at the final second was counted and the overlay went back to live with a probability | Confirmed. Once a result is accepted (not voided), frames of that match are post-game: no events, no features. A new match ID still starts the next game. Tests: returning HUD before, at and after the final clock; a voided result lets play go on; the next match starts (D45e) | Fixed |
| 3 | P2 | A rejected continuation frame reached the bus before its commit, so its probability stayed in `/history` and could replace the debug frame | Confirmed. The first continuation frame's publication and debug image are held until its commit succeeds; a rejected frame is never published. Tests: latest and history unchanged after a failed commit; a held debug image is dropped (D45e) | Fixed |
| 4 | P2 | A second commit failure stopped the recovery before it published; the final commit in `run` could also replace the original error | Confirmed. With nothing published before the commit (#3), recovery has nothing to undo on the bus. In quiet mode a failure of the rebuild or its commit is rolled back and ignored, and `run`'s own commit on the error path no longer raises over the error that stopped it. Tests: 1, 2 and every commit failing (D45e) | Fixed |
| 5 | P2 | A revive already decided and dated after the final clock was not marked `after_result`, so it stayed published | Confirmed. `_uncount_after` amends every non-voided death past the final clock; only counted kills lower the total. Test: Codex's scenario (D45e) | Fixed |
| 6 | P2 | After the clock stepped back, structure counts and tier-3 features still held a loss confirmed at a later second | Confirmed. `_structures_lost_at(faction, t)` leaves out objective events dated after `t` (late-join losses, which have no event, stay); features and published state share it. Test: 199, 200, 199, 200 (D45e) | Fixed |

## Late decisions, round 6, the last owner-approved ([report](../reviews/live-intelligence-late-r6.md))

Range `4195725..4add55f`. Verdict "do not sign off", on two P1 and five P2. Round-5 #1, #3,
#4, #5 and #6 resolved; #2 partly (health still `live`; the guard blocked later games, #1,
#2 and #5 below). Five of the new findings are side effects of the round-5 result guard.
#7 corrects a D45e claim.

| # | Severity | Finding | Response | Status |
|---|---|---|---|---|
| 1 | P1 | An unnamed match's accepted result: a different ID read afterwards was attached to the ended match, and the guard then suppressed that new game | Confirmed. The match stores the ID its scoreboard named; an unnamed match with a result takes only that ID, and any other confirmed ID starts a new match. Tests: another ID starts a game with features; the same ID still names the finished one (D45f) | Fixed |
| 2 | P1 | An ID read on the ended game's returning HUD made a later clock reset look like a rerun of it, so the next unnamed game was held as a replay | Confirmed. A rerun now needs the old ID read after the last returning-HUD frame, on the restarted clock track. Test: Codex's stream, a new unnamed match at 1180 (D45f) | Fixed |
| 3 | P2 | The result's event ID changed when a correction named the match earlier, so a `void_event` stopped applying and the guard blocked play the operator had restored | Confirmed. The result's ID is keyed on the match ID or, for an unnamed match, the ID its scoreboard read: the same either way. Results of unnamed matches get new IDs (no stored correction refers to the old ones). Test: the void holds with and without a `set_match_id` correction (D45f) | Fixed |
| 4 | P2 | After a step back, the clock-filtered structure counts could break lane order (a walker without its guardian) and still feed tier 3 | Confirmed. `_structures_known_at(t)` applies D37's lane-order check to the clock-filtered counts of both sides; features and state share it. Test: walker at 499, guardian at 500, read at 499: withheld (D45f) | Fixed |
| 5 | P2 | A returning HUD after the result was served `live` ("clock reading pending"), then `stale` | Confirmed. `post_game` ticks are `idle` ("result in") in `_health`. Test through the pipeline (D45f) | Fixed |
| 6 | P2 | The round-5 error path rolled back an ordinary batch when its cleanup commit failed, losing frames already published | Confirmed. The cleanup commit's failure is suppressed without a rollback, so the caller's commit keeps the frames; a rejected continuation is still rolled back by `_restore_finished`. Test: 10 of 10 observations kept (D45f) | Fixed |
| 7 | P2 | D45e said replay numbers were unchanged; the tracker fix raised tier-3 eligible seconds 11,116 -> 11,138 | Confirmed: D45e checked kills one-to-one and the tier-3 snapshots, not the per-second population. Regenerated as `data/eval/r12/kill_sensitivity.json`; report and D45e corrected | Fixed |

**Owner decision (2026-12-21):** one more narrow Codex round (7) on the round-6 fixes only, then end the late-decision reviews and run a second unseen broadcast test.

## Late decisions, round 7, the last (owner-approved, narrow) ([report](../reviews/live-intelligence-late-r7.md))

Range `4add55f..55d49a4`. Verdict "do not sign off", on two P1 and one P2, all regressions of
the round-6 fixes. Round-6 #4-#7 resolved; #1-#3 partly (their remainders are the findings
below). Codex reproduced every figure in `data/eval/r12/kill_sensitivity.json` and the saved
replays. Per the owner decision, the late-decision reviews end here: the fixes below (D45g) are
tested but not reviewed by Codex.

| # | Severity | Finding | Response | Status |
|---|---|---|---|---|
| 1 | P1 | The round-6 rerun rule (`_post_result_v`) was advanced by the restarted clock's own pending readings, so a genuine rerun whose ID was readable only on its first frame became live (18 predictions) | Confirmed. `_post_result_v` is removed. A rerun needs the game's ID (or an unnamed game's scoreboard ID) read on the restarted clock track itself, from its first frame (`ClockTracker.candidate_first_v`); an ID read on the old track or on a highlight before the restart does not count. Tests: a rerun named only on its first frame is a replay; Codex's round-6 stream still starts a new game (D45g) | Fixed |
| 2 | P1 | The scoreboard-keyed result ID let a later unnamed segment re-accept a finished game's scoreboard and take over its stored result; an unnamed game's result ID was never marked finished | Confirmed. An unnamed game whose result is in is finished under its scoreboard's ID; a scoreboard of a finished game is never accepted again. Tests: a repeated scoreboard leaves the later game without a result; the first game's ID shown again does not start a game or turn the second into a replay (D45g) | Fixed |
| 3 | P2 | A void stored under an unnamed result's old (video-time) ID stopped applying after the round-6 ID change | Confirmed. A result counts as voided under its ID or its pre-D45f video-time ID, both at settlement and at emission. Test: a void of the old ID holds (D45g) | Fixed |

Replays after D45g: kills one-to-one (562 of 569), tier-3 snapshots and week 55 identical.


**Owner decision (2026-12-21):** a Codex review (late round 8) of everything since round 7
(D45g, the week-57 report, D46) before the live OBS trial or a third unseen broadcast.

## Late decisions, round 8, owner-approved ([report](../reviews/live-intelligence-late-r8.md))

Range `55d49a4..4ec80fa` (D45g, the week-57 report, D46). Do not sign off: four P1, six P2.
Round-7 verdicts: #1 partly, #2 resolved, #3 partly (findings 1 and 3 below). Every finding
was confirmed; each code fix has a regression test that fails before it (D46a).

| # | Sev | Finding | Response | Status |
|---|---|---|---|---|
| 1 | P1 | A HUD gap cleared the only ID read on a rerun's restarted track, so the rerun went live; one old-track read inside a new game held it as a rerun | Confirmed. IDs are recorded per clock candidate, only on frames of that track, and kept across HUD gaps; a rerun needs them all to be the game's own. Tests: Codex's gap stream is a replay; a clock-1800 read inside a new game is not a rerun | Fixed |
| 2 | P1 | An unnamed rerun registered `None` as finished | Confirmed. The finished ID is the one the rerun was recognised by; an unnamed game's scoreboard ID counts only once its result is accepted. Test: 112691800 finished, `None` not, no features afterwards | Fixed |
| 3 | P2 | A repeated scoreboard could undo a legacy void and move the result to another match | Confirmed. A scoreboard whose result was read (voided or not) is never read again, and a legacy void also voids the canonical ID. Test with either void: one voided result, still the first game's | Fixed |
| 4 | P1 | The last-capturer rule ran only when the last capturer was not the majority leader; swapped faction names gave different results; the first holder's icons left the count unknown | Confirmed. Compact capture lines are a session of their own, decided only by its last capture, and the pending icons are dropped. Tests: both orders, and with icons | Fixed |
| 5 | P1 | Too few frames or old votes made or doubled claims, a stray line dated one | Confirmed. A capture session ends 10 s after its last line and is decided before later lines join; the majority vote counts only its own window and needs the leader's own frames (else unknown). Tests: a gap, a stray before the kill, three plus two banners | Fixed |
| 6 | P2 | Urn lines without a readable arrow were read as captures (4 crops) | Confirmed by eye. The grey panel must be 164-180 px (capture 168-169, urn 147-161), each edge measured alone and past the feed box (both needed on week 57: a long name, an occluded edge). The four crops are negative fixtures; cached crops: 0 outside claim windows, all 13 claims kept. An up-chevron check was not added | Fixed |
| 7 | P2 | A line replacing an expired line of the same side was not seen as new | Confirmed. An arrival is a lower bottom line, a bottom line of the other side, or more lines; the claim is dated by the arrival. Test: Codex's stream, amber at 205 | Fixed |
| 8 | P2 | A banner held the icons as capture voting did | Confirmed. Icons wait only for capture lines. Test: a stray banner leaves the D31 claim as it was. The session's 10 s wait still bounds a decision near a recording's end; no end-of-recording settlement was added | Fixed (end of recording: open) |
| 9 | P2 | The week-57 comparison mixed settings (titan cut, minimap) | Confirmed. Both alive rows and both probability rows are given for all three columns; the 14 s run falls in a titan window | Fixed |
| 10 | P2 | The report said both kills were found and that sapphire was wiped; strays miscounted | Confirmed. The first scan read no Mid Boss line; its claims were icon estimates. The wipe is removed (one sapphire player dead in the API). D46 and killfeed.md corrected | Fixed |

Kills one-to-one, tier 3 on the ten games, week 55 and week 57 identical to before; week 57
Mid Boss still 14 of 14, weeks 40/52 13 of 13 claims right.

## Late decisions, round 9, owner-approved ([report](../reviews/live-intelligence-late-r9.md))

Reviewed: a8344e5 (D48) only. Verdict: do not sign off. All eleven confirmed by reading or by a
test; the design was simplified instead of patched (D48a). Findings 1-10 each have a regression test
in `tests/test_digit_guards.py` that fails on a8344e5. The two test weaknesses named in the report
are fixed: the published ID is checked on every frame. **Corrected by round 10:** #1 is only partly fixed and #7 is not; the tests for
both used 14 opening reads where the report used 8 and 10, which hid it.

| # | Sev | Finding | Response | Status |
|---|---|---|---|---|
| 1 | P1 | A completed game followed under a misread could be renamed onto the next game | Confirmed. In-place rename removed; a followed game keeps its ID | Partly (r10 #1, #8) |
| 2 | P1 | After a real cut one digit off, events were confirmed on a wrong clock and never corrected | Confirmed. Held frames are pending, with no clock and no evidence | Fixed |
| 3 | P1 | A pause or unreadable frames during a misread still gave a forward jump | Confirmed. The hold is set when the misread track starts and stays with it | Fixed |
| 4 | P1 | A misread fitting two registered games could pick the wrong one for good | Confirmed. Such a misread counts for neither; tested in both orders | Fixed |
| 5 | P1 | A rename during a rerun broke the rerun evidence and gave a confirmed death | Confirmed. No rename; when the rerun itself names the game, the misreads count as reads of it | Fixed |
| 6 | P2 | Stray readings extended the 75 s hold without limit | Confirmed. One deadline from the first such reading | Fixed |
| 7 | P2 | A manual ID correction merged two games | Confirmed. Resolved by removing the rename | Not fixed (r10 #1) |
| 8 | P2 | Two registered reads could override a genuine unregistered game with other teams | Confirmed. Teams that contradict the registry row stop the inference; a followed game is not switched | Fixed |
| 9 | P2 | Vote pooling depended on which ID led; one registered read was a veto | Confirmed. Pooling ignores who leads, and one read is no veto | Fixed |
| 10 | P2 | A named game stayed unsettled or held when only the misread was read | Confirmed. The misreads that named the game settle it and end a hold | Fixed |
| 11 | P2 | Stored team attribution and the published history diverged on a rename | Confirmed for the rename, which is gone. The older step that names an unnamed game was not examined: backlog | Fixed; older path in backlog |

## Late decisions, round 10, owner-approved ([report](../reviews/live-intelligence-late-r10.md))

Reviewed: D48 and D48a together (1bed54f). Verdict: do not sign off; 7 P1 and 6 P2 (one of them older
behaviour the guards expose). The seven P1 were reproduced here on 1bed54f, and none occurs on the
code before D48 (17afb11): a next game merged or left blank (#1, #5), a highlight inside a broadcast
cut ending the game or giving a false confirmed death (#2, #3), a false death on a rerun (#4), the
wrong registered game (#6, #7). The P2 were not reproduced here. **Owner decision
(2026-12-21): remove the guards** (D48b), which closes rounds 9 and 10. The seven sequences are kept
in `tests/test_misread_guard_traps.py`; the round 9 tests went with the guards. P2 #13 is older and
stays in the backlog. The guards changed no frame of any 1080p scan; their only
measured benefit was at 720p, which is not supported.

## No-kill-count model, resume and saved state (D49-D51), Claude round 1 ([report](../reviews/live-intelligence-claude-r1.md))

Reviewed: ead0246, ba0f70a, 6f36731, by an independent Claude reviewer (owner's choice, 2026-12-21),
not by Codex. Each fix has a regression test that fails on 6f36731.

| # | Sev | Finding | Response | Status |
|---|---|---|---|---|
| 1 | P1 | A stream resumed quickly stores seconds again; the rest of the game becomes a replay, or the resume is refused | Confirmed with the reviewer's script on the real process. A first fix by clocks failed there; frames are placed by the game clock on screen | Fixed: 5 of 5 restarts |
| 2 | P2 | A frame interrupted while written keeps its observation without its events | Confirmed. One savepoint per frame | Fixed |
| 3 | P2 | Saved state used after a minimap data file changed | Confirmed. Data files and `db/store.py` are in the key | Fixed |
| - | <P2 | A consumer slower than the feed never leaves the start-up backlog | Confirmed. The backlog ends after twice its first length | Fixed |
| - | <P2 | The key is made outside the guard, so an unreadable file could stop a live run | Confirmed. Inside it | Fixed |
| - | <P2 | `model.md` says v6 is not yet current | Corrected | Fixed |

## Fixes of Claude round 1 and `dlns_live.live` (D52, D53), Claude round 2 ([report](../reviews/live-intelligence-claude-r2.md))

Reviewed: f53a7b2. Round 1's #2, #3 and the notes: resolved. #1: partial (A, B). Each fix has a
regression test; A, C and D were also repeated with the reviewer's scripts.

| # | Sev | Finding | Response | Status |
|---|---|---|---|---|
| A | P2 | A misread clock or a highlight at the restart can still turn the rest of the game into a replay (24 of 45,710 trials) | Confirmed. A reading counts only with most of the recent ones; far ones are not believed at first | Fixed: 0 of the same trials |
| B | P2 | A stream session that had ended can overwrite its stored frames | Confirmed. Placed like any other; it stays ended if nothing new comes | Fixed |
| C | P2 | The launcher restarts for ever on a playlist that has ended but stays up | Confirmed. The end marker is read, and one deadline holds across short runs | Fixed |
| D | P2 | Closing the terminal, or a killed launcher, leaves the analyzer running | Confirmed. SIGHUP is handled, and the analyzer stops when its launcher is gone | Fixed |
| E | P2 | A session named after `--` is never resumed | Confirmed. `live --source-id`; options the launcher sets are refused after `--` | Fixed |
| - | <P2 | Left-out frames publish nothing, so the launcher could take the analyzer for hung | Confirmed. An `idle` state is published | Fixed |
| - | <P2 | A second Ctrl-C skips the clean-up | Confirmed by reading | Fixed |

## Fixes of Claude round 2, Claude round 3 ([report](../reviews/live-intelligence-claude-r3.md))

Reviewed: 2a490a4. A, B, E and the notes resolved; C and D partial. No P1. This was the last of three
rounds: the fixes below have regression tests but were not reviewed again.

| # | Sev | Finding | Response | Status |
|---|---|---|---|---|
| C | P2 | A playlist that is no longer written to, without an end marker, is still restarted for ever | Confirmed. The 5-minute deadline also counts stalls of a stream | Fixed |
| 1 | P2 | The analyzer stays when its output went with the launcher | Confirmed. The signal is sent first | Fixed |
| 2 | P2 | A cut-off playlist reply ends the launcher | Confirmed. Any failure to read it means "not over" | Fixed |
| - | <P2 | `nohup` no longer protects the launcher; `Rejoin` counts frames instead of seconds; a flaky test | Confirmed | Fixed |

## Clock skips, freeze limit and the OBS-test fixes (D54), Claude round 4 ([report](../reviews/live-intelligence-claude-r4.md))

Reviewed: 587f9c6..6d940a3 (owner's choice, 2026-12-22), by an independent Claude reviewer, not by
Codex. No P0 or P1. The fixes have regression tests and were repeated with the reviewer's scripts;
they were not reviewed again.

| # | Sev | Finding | Response | Status |
|---|---|---|---|---|
| 1 | P2 | A death at a short skip loses its kill line and is left out while the count still says complete; two skips close together hide a whole death | Confirmed with the reviewer's script. An unwitnessed death within 5 s of a skip marks the count incomplete, and a second skip within 12 s is a full break | Fixed |
| 2 | P2 | With 4 s a healthy analyzer is taken for hung while it reads the first draft panel (4.36 s) | Confirmed on the recorded publish times. 5 s | Fixed: 0 of 10 watches (4 to 6 of 10 at 4 s) |
| - | older | A feed that stops for 8 s has the same hole as #1 | Confirmed; predates the change | Backlog |

## Windows port and portable text reader (D55), Claude round 5 ([report](../reviews/live-intelligence-claude-r5.md))

Reviewed: 2960ba4..49f4b60 (owner's choice, 2026-12-22), by an independent Claude reviewer, not by
Codex. No P0 or P1. Signed off for macOS; for a Windows broadcast only after #1 is fixed or the
test on a PC shows no false restart. The fixes were not reviewed again.

| # | Sev | Finding | Response | Status |
|---|---|---|---|---|
| 1 | P2 | The 5 s limit for a hanging analyzer has a 15% margin over the first draft read on this Mac: a slower PC restarts a healthy one | Confirmed by reading. The analyzer reports that it reads a frame without a game; while it answers so, it has 30 s. In a game, or when it does not answer, 5 s as before. The PC test now covers a draft and a scoreboard | Fixed |
| 2 | P3 | `--check` calls the portable reader ready before a model is loaded, and always checks the default reader | Confirmed. Both models are used once when the reader is made; the check takes the reader given after `--` | Fixed |
| 3 | P3 | A closed console window may end the analyzer without its 4 s | Accepted; every frame is stored already. Comment corrected, no second interrupt during the clean-up, step 9 in the PC test | Fixed as far as possible without a PC |
| 4 | P3 | The wait in steps was not where the main thread waits | Confirmed. `_latest_only` and `wait_first` | Fixed |
| 5 | P3 | `--cameras` can list a microphone | Confirmed in the pattern. The device path decides | Fixed |
| 6 | P3 | The guide does not name the Visual C++ runtime | Added | Fixed |

## Background team strength (D57) and the round 5 fixes, Claude round 6 ([report](../reviews/live-intelligence-claude-r6.md))

Reviewed: 97cc13b..b2ebab9 and 49f4b60..529ff21 (owner's request, 2026-12-22), by an independent Claude
reviewer, not by Codex. No P0 or P1. Fit for a supervised private rehearsal; for a public broadcast on this
Mac after #3 is fixed and one clean rehearsal. The fixes were not reviewed again.

| # | Sev | Finding | Response | Status |
|---|---|---|---|---|
| 1 | P2 | The scorer takes only the last look reached and can change an earlier one | Confirmed. Looks are taken in turn, written once to `docs/reports/team-strength-looks.json`, and end at a final verdict; a match archived late counts at the next look; changed data is reported | Fixed |
| 2 | P2 | By default the registry is this branch's old copy: ratings miss 34 archived matches and nothing says so | Confirmed. The start names the number of results, the newest date and what is missing; the guide shows how to take the current registry; the scorer compares recorded with recomputed probabilities | Fixed |
| 3 | P2 | A slow read that ends between two requests of the launcher looks like a hang | Confirmed. Both values come from one answer, and the flag is cleared after the new state is out | Fixed |
| 4 | P3 | One cut-off archive file turns the background model off | Confirmed. That file is skipped and named | Fixed |
| 5 | P3 | The live model's calibration is not covered by the check | Confirmed. Model version and calibration are compared; `base_calibration` was added to the frozen file, nothing else in it changed and no match had been scored | Fixed |
| 6 | P3 | An unarchived evening shown twice rates game 1 with the later games | Confirmed. The earliest kickoff known for a match counts; a separate database for rehearsals is in the guide | Fixed |
| 7 | P3 | A full disk during the background write ends the frame's transaction, and the frame goes on | Confirmed. That error is the frame's own | Fixed |
| 8 | P3 | The stall message names the limit, not the time | Confirmed | Fixed |
| 9 | P3 | `--check` accepts a reader that does not exist | Confirmed | Fixed |

## Round 6 fixes, Windows package and documents, Claude round 7 ([report](../reviews/live-intelligence-claude-r7.md))

Reviewed: b2ebab9..74d84a2 (owner's request, 2026-12-22), by an independent Claude reviewer, not by Codex. No P0 or
P1. Fit for the supervised test on the PC; #1 to #4 before the first show. All nine round 6 findings resolved, #3 with
a gap (#5 here). The fixes were reviewed in round 8.

| # | Sev | Finding | Response | Status |
|---|---|---|---|---|
| 1 | P2 | The checklist sends the operator to restart a working camera at *Signal lost*, and has no row for a camera that is off | Confirmed in `_health`. Both rows rewritten, `obs.md` too | Fixed |
| 2 | P2 | A path with an accent probably crashes the analyzer at the first game frame on Windows | Confirmed in the code. Images are read without OpenCV opening the file (`vision/images.py`), and at the start; the Windows job runs in such a folder | Fixed |
| 3 | P2 | The draft reader is missing from the package | Confirmed. Left out on purpose, without the message, and documented (D61) | Fixed |
| 4 | P2 | READY and the Windows job do not show that the program can start | Confirmed. Setup runs `--self-test` (model and every reader) before it says READY; the job does the same with a stand-in model and uv's own Python. A PC without the Visual C++ runtime stays untested | Fixed as far as possible without a PC |
| 5 | P3 | One late answer during a slow read ends a healthy analyzer | Confirmed. Two in a row are needed | Fixed |
| 6 | P3 | `-Resume` after a practice run looks in the wrong database | Confirmed. In the checklist | Fixed |
| 7 | P3 | Clicked inside the ZIP, the window closes without a word | Confirmed by reading. The two starters say to unpack; the checklist no longer needs a fixed folder | Fixed |
| 8 | P3 | Six small contradictions between documents and code | Confirmed. Corrected, new overlay picture | Fixed |

## Round 7 fixes, Claude round 8 ([report](../reviews/live-intelligence-claude-r8.md))

Reviewed: 74d84a2..6b0712c (owner's request, 2026-12-22), by an independent Claude reviewer, not by Codex. No P0, P1 or
P2. **Fit for the test on the real PC.** All eight round 7 findings resolved. The three fixes below were not reviewed again.

| # | Sev | Finding | Response | Status |
|---|---|---|---|---|
| 1 | P3 | From the second game on, the countdown says *Signal lost* | Confirmed. Both guides say so; the engine stays as it is before the PC test | Fixed in the documents |
| 2 | P3 | The new check refuses a start because of a reader that is switched off | Confirmed. `--skip` and `--no-extras` count in the check | Fixed |
| 3 | P3 | Setup from the web probably stops at Windows' default script policy | Accepted by reading. The script runs in its own process, as in `1-setup.cmd` | Fixed, not tried under that policy |
