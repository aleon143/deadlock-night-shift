> Kept as a record; parts are out of date. For the current state see [../project/status.md](../project/status.md).

# Progress and morning handoff: live intelligence (research)

Branch `research/live-intelligence`, worktree `.claude/worktrees/live-intelligence/`, project
directory `live-intelligence/`, draft PR 20. Nothing outside that directory is modified. Never
merged, never deployed; integration is the owner's decision.

Last updated 2026-12-19, after the second iteration (section 0). Sections 1 to 14 describe
the first, overnight run; where the second iteration changed a statement, section 0 says so.

Words used below: **implemented** = code exists and has unit tests on synthetic input;
**validated** = measured on real league footage against the Deadlock API; **simulated** =
exercised only with fakes; **planned** = not built.

## 0. Second iteration (2026-12-19): new model inputs and readers

Asked after the first model review: add team strength, draft, side prior, soul distribution,
dead time, Rejuvenator and a non-linear model to the model; read the kill feed, Mid Boss,
Rejuvenator, respawn countdowns, hero icons, the draft screen and the scene, and support older
broadcasts. Player skill was left out (personal data; owner decision). Four agents built the
readers and the model work on their own branches; all four are merged here.

| Item | State | Measured result |
|---|---|---|
| Team strength (Elo) | **removed** (D32): `models/current = v5`, no context | tuned per fold, then tested against a rule set beforehand (95% interval below 0 at tiers 1 and 2): tier 1 -0.015 [-0.045, +0.018], tier 2 -0.015 [-0.045, +0.017], not significant. Exploratory test -0.022 [-0.054, +0.013] |
| Side prior | rejected | worse: +0.013, interval excludes 0 |
| Draft, soul distribution, dead time, Rejuvenator, LightGBM | measured, not used (D28) | each within ±0.002 log loss |
| Mid Boss | validated | 8 of 8 claims, right side, 0 extra, across four games (steal at 974 s included); evidence 8 to 14 s after the kill, decided 18 to 24 s after (10 s hold, D31); credit icons and kill feed agree |
| Rejuvenator active | validated | credit icons against manual labels: precision 1.0, recall 0.975-0.993 at coverage 0.96-0.99. Snapshot check 56 of 56, but only 5 of those are non-trivial and manually labelled (5 of 5) |
| Revives | validated | a countdown of 4 s or less while the side holds (or just spent) the Rejuvenator is a revive, not a kill: net kill-count error over four games 14 -> 4; 10 of 16 extra detections are revives |
| Respawn countdown, dead time | validated | ±1 s on 0.966 / 0.975 of held-out readings; dead time at 52 of 56 snapshots, largest error 37 s |
| Hero icons on portraits | implemented, partial | 18 of 44 heroes learnable from the footage; held-out slots 17 of 19 right, 0 wrong (the rest abstain) |
| Kill feed | validated, held out | kills precision 0.93 / 0.89, recall 0.86 / 0.91, sides all right; victim hero (known heroes, unambiguous pairs) 18 of 28 and 23 of 25; objective lines 8 of 8 and 9 of 9 (corrected classifier, objective 8 relabelled) |
| Draft screen | validated, held out (clean run 27 of 32 heroes) | the fix for mirrored panels was made after seeing held-out errors: 32 of 32 then, not a clean test. Fails on 2025 hero art and on week-20 bans |
| Scene | validated, held out | 0.948 on 287 frames labelled by eye; misses a second replay-banner style. Used only through the banner rule (D27), which changed nothing on the scanned games |
| Older layouts | validated, partial | two older HUDs (Aug 2025, Jan 2026), detected on about half the frames, never as the wrong layout; clock accepted on 0.98 to 0.99 of live frames (partial scans) |
| Model on video inputs | validated | 28 snapshots, v4: median difference from API-fed probability 0.005 to 0.023, largest 0.073 |
| Soul total offset (D25) | in the engine | median soul error 602 -> 227 |
| Kills one-to-one with the API (D33, D35, D36) | validated; week 40 fitted | a portrait death counts only once a kill-feed line confirms it; a countdown ticking with the clock also marks a portrait dead (D36). Four finals games: 218 of 219 deaths one-to-one, net kill error 1 (unchanged). Week 40 (three matches, fitted there): 167 of 172 one-to-one, 1 extra, 5 missed, net error 4 (was 20 with portraits alone). Win probability barely moves: two week-40 matches are joined late and run without kills; report `docs/reports/week40-before-after.md` |
| Kill feed, compact style (week 40, D35) | validated; 2 of 3 games near-held-out | kill lines precision 1.00, recall 0.98 in each of the three games, sides all right; objectives and Mid Boss are not read from this style |
| Clean test: week 52, used for no fit | measured | kills one-to-one 159 of 178 (0.89), 5 extra, 19 missed, net error 16; the model runs at tier 1 all game (late join or an early false dead portrait; old minimap switched off by D37). `docs/reports/week52-clean-test.md` |
| No death before 30 s (D38, owner decision) | in the engine, checked against the API | relied on in 4 of 10 scanned games, held in all 4; kills one-to-one unchanged; 109130915 tier 1 -> 2-3 on 6 of 7 snapshots, 100502891 tier 1 -> 2 on 6 of 7. Two week-52 games still lose kills to false coverage breaks (backlog 1b) |
| Match-ID misreads hold nothing (D39) | in the engine | the two week-52 games that lost kills now run at tier 2 on 7 of 8 and 8 of 9 snapshots; other games unchanged |
| Week-52 misses fixed (D40) | engine and compact feed reader | week 52 kills one-to-one 160 -> 175 of 178 (net error 0), week 40 167 -> 169 of 172, finals unchanged; win model on video unchanged within noise; fitted on week 52 |
| Codex week-52 r1 fixed (D40a) | engine, compact reader, D38 check | 12 findings fixed with regression tests; week 52 176 of 178 (1 extra), others unchanged |
| Codex week-52 r2 fixed (D40b) | joint kill-line assignment, D38 boundaries, end of recording | 8 findings (one partly, residual documented); totals unchanged |
| Codex week-52 r3 fixed (D40c), round 4 asked for | witness units, bounded waits, settlement at the result and end of recording, solid-block panels, roster domain | 11 findings fixed (one residual documented); week 52 175 of 178 (one fewer: a tracker merge of two lines across a pause, Codex r4 B), others unchanged; feed scores identical; fixes unreviewed until round 4 |
| Codex week-52 r4 (D40d) and kill sensitivity | live-running fixes; how much kill accuracy matters | r4 do not sign off; bus crash and 961 explanation fixed at once; D, E, F, H (partly), I, J fixed with 14 tests; totals unchanged. Sensitivity on v5 (548 DLNS matches, API, simulated errors): real engine kill errors move p at most 0.7 points; 3 kills at most 1.3 points at p90 (tier 3); a 1,000-soul error moves p more than 8 kills. B (code), C, G open; unreviewed **Revised by D45a (Codex late r1).** |
| Alive-count accuracy and Mid Boss (D41) | how good the alive reader is; whether the Mid Boss should count more late | Alive (ten games, 17,990 s, API truth): exact 93.2 % of side-seconds, within ±1 99.6 %, deaths shown a median 2 s late and respawns 3 s late; all 3 team wipes reached 0 (2-5 s late); 3 long late errors of 4-5 players (cost by simulation 12-24 points at p90 late). Mid Boss: no variant improves DLNS held-out log loss; v5 kept (`docs/reports/alive-accuracy.md`, `mid-boss.md`) **Revised by D45a (Codex late r1).** |
| Late alive errors by eye (D42) | why the alive reader was 4-5 players off for 14-23 s late in three games | Mostly the API truth: a titan loss cuts the dead side's respawn timers on screen and `death_duration_s` ignores it (14 of 525 deaths, 9-20 s). With those seconds left out: exact 93.6 %, within ±1 99.8 %, longest run of 2+ off 4 s. One real engine error: a status badge hid two dead portraits for about 5 s in 109111762. Follow-ups: badge frequency; titan cut in training features **Revised by D45a (Codex late r1).** |
| Status badge misses | how often the yellow badge over a portrait hides a death | Badge shows in 8 of 10 games (162 portrait-seconds). It hides deaths in 5 runs, 20 of 35,828 side-seconds, all after 28 min, 2-6 s each, all confirmed by eye; 9.5 % of the over-count seconds left after lag and the titan window (`scripts/badge_misses.py`, `docs/reports/alive-accuracy.md`) |
| Status badge fix (D43) | keep a dead portrait dead under the badge | Badge misses 20 → 0 side-seconds; over-counts 211 → 191; kills one-to-one unchanged; one-too-low +3 side-seconds. Scans updated with `tools.enrich --badges-only` **Revised by D45a (Codex late r1).** |
| Souls accuracy and fixes (D44) | how well souls are read; read them more finely | Reader at the rounding limit once the HUD's ~3 s delay is allowed for. Player boxes now narrow the total early (difference error 0-10 min median 319 -> 148); the 180 s souls gain now spans 300 s after 15 min like the training snapshots (late difference error median 3,296 -> 320; v5 does not weight it). End to end 0-10 min median gap 2.1 -> 1.4 points, later unchanged; kills unchanged (`docs/reports/souls.md`) |
| Unseen broadcast: week 55 NA Challenger | do the readers carry over to a broadcast never tuned on (one game, 104761941) | Kills 47/51 matched (1 extra); alive 93.4 % exact, 99.5 % within ±1; souls difference median 227; badge misses 0; win probability vs API median 1.6, max 5.6 points (tier 2 throughout). Minimap gave no structure counts, so no tier 3 (`docs/reports/week55-clean-test.md`) |
| Round minimap (D45) | read structures on the regular-season round map (weeks 40, 52, 55) | Own geometry measured on week 52; geometry choice sticky over the broadcast. Losses declared after the API time 108 of 109 (patron excluded), none invented; week 55 (unseen) 16 of 16. Round-map games reach tier 3; week 55 median gap to the API-input probability 1.57 -> 0.64 points; finals unchanged (`docs/readers/minimap.md`) |
| Codex review of D40d-D45, round 1 | independent check of the late decisions | Do not sign off: 12 findings (3 P1), all confirmed and fixed (D45a). Replay frames no longer steer the minimap geometry; late kills leave the result; a no-op continuation keeps settled deaths; souls gain matches training at the first snapshot. Corrected claims: D43 has no measured gain within the API timeline (its misses were all postgame); kill errors move v5 up to 2.7 points at a given second, not 0.7. Kills unchanged (`docs/project/review-log.md`) |
| Codex review of D40d-D45, round 2 | check of the round-1 fixes | Do not sign off: 6 of 12 resolved, 6 partly; 10 new (3 P1), all confirmed and fixed (D45b). A resumed pipeline keeps the minimap geometry; a voided result bounds no kills; a failed continuation keeps the settled recording. Kill target refined to both the kill difference and the 180 s kill difference within 3 (tier 3 at most 2.5 points p90). Kills and alive unchanged (`docs/project/review-log.md`) |
| Codex review of D40d-D45, round 3 (last allowed) | check of the round-2 fixes | Do not sign off: 5 of 10 resolved, 5 partly; 6 new (2 P1), all confirmed and fixed (D45c): a voided result bounds no waiting death; a continuation never commits before its first new frame; kill target bound 2.7 points p90 with both sides off. A fourth round needs the owner (`docs/project/review-log.md`) |
| Codex review of D40d-D45, round 4 (owner-approved) | check of the round-3 fixes | Do not sign off on one P2: all 18 earlier open items resolved; the overlay could keep a rolled-back frame after a failed commit, fixed (D45d) |
| Codex review of D40d-D45, round 5 (owner-approved) | check of D45d and the wider late range | Do not sign off on two P1 and four P2: structures counted twice when a provisional ID was confirmed, live play after an accepted result, a rejected continuation frame on the bus, recovery after a second commit failure, a revive past the final clock, structure counts ahead of a stepped-back clock; all fixed with tests (D45e); kills and tier-3 snapshots unchanged, tier-3 per-second population 11,116 -> 11,138 (r6 #7) |
| Codex review of D40d-D45, round 6 (the last owner-approved) | check of D45e | Do not sign off on two P1 and five P2, mostly side effects of the round-5 result guard (a later game suppressed, the next unnamed game held as a rerun, a void lost after a correction, lane order after a step back, post-game health, a cleanup rollback) and one D45e claim; all fixed with tests (D45f), unreviewed by Codex |
| Codex review of D40d-D45, round 7 (narrow, the last) | check of D45f | Do not sign off on two P1 and one P2, all regressions of D45f (a rerun named only on its first frame went live, a finished game's scoreboard could be re-accepted, an old void stopped applying); fixed with tests (D45g), replays unchanged; reviews end here per the owner, D45g unreviewed |
| Second unseen broadcast: week 57 NA Challenger (`mALd-gdHnHQ`, match 107374334, DLNS test split) | readers and model on a broadcast used for no fit and held out from the model | Kills 54 of 54; structures 42 of 42 and tier 3 at 7 of 7 snapshots, 1.4 points (median) from the API-input probability; alive 91.7 % exact; weak spots: Mid Boss 10 of 14, souls difference median 495, one 14 s alive run. Model log loss 0.95 on this game ([report](../reports/week57-clean-test.md)) |
| Capture-line reader (D46) | Mid Boss handovers on the compact feed | Week 57 Mid Boss 10 -> 14 of 14 side-snapshots (both claims right); weeks 40/52 Mid Boss and every kill and tier-3 baseline unchanged. Written after the week-57 miss, so week 57 no longer tests Mid Boss cleanly ([D46](../project/decisions.md)) |
| Codex late round 8 (D46a) | review of D45g, week 57 and D46 | Do not sign off: 4 P1, 6 P2, all confirmed and fixed with regression tests; capture sessions decided by the last capture, urn lines rejected by panel width, rerun evidence per clock track, voided scoreboards never reread; all baselines unchanged ([review log](../project/review-log.md)) |
| Live trial, part 1: real time from a file (D47) | the full chain paced like a live feed, overlay served | Keeps up (57 ms a frame, at most 0.65 s behind), tier 3 on 97 %, result and both Mid Boss claims right; found 2 fps double-counting deaths (default now 1 fps) and a flickering card (2 s hold). OBS part waits for the owner ([report](../reports/live-trial-file.md)) |
| 720p input measured | three games re-encoded at 720p (3 Mbit/s) against the same segments at 1080p | Not safe as it is: the match ID (an 8 read as a 9) and the clock (a 5 as a 6) are misread at full confidence, losing one game entirely and another's kill count for 20 min; souls, structures and Mid Boss carry over; kills 7-10 fewer per game, alive about 2 points lower ([report](../reports/res720.md)) |
| Live trial, part 2: OBS in the loop | week-57 VOD played in OBS 33.0.3, Virtual Camera into the analyzer, overlay as a Browser Source | Works end to end: overlay clock equal to the OBS picture or 1 s behind (734 samples), no state gap over 2 s, tier 3 on 89 % of in-game states, result and both Mid Boss claims right, 53 of 54 deaths with no extra; joining after 0:30 keeps the weakest model all game (D38) ([report](../reports/live-trial-obs.md)) |
| Digit-misread guards (D48) | a clock jump or match ID one digit off is treated as a misread | 720p week 57 on tier 3 at 6 of 7 snapshots (was 1 of 6), 720p finals named correctly with the registry; every 1080p scan identical tick for tick; kills missed at 720p unchanged ([report](../reports/res720.md)) |
| Codex late round 9 on the guards (D48a) | 11 findings (5 P1), all confirmed | Guards simplified: held clock frames carry no clock, a followed game is never renamed; same 720p gains, every 1080p scan identical tick for tick; not re-reviewed ([report](../reviews/live-intelligence-late-r9.md)) |
| Codex late round 10 on D48a | 13 findings (7 P1, all reproduced) | Not signed off: the guards cause failures the code before them does not have; removed, see the next row ([report](../reviews/live-intelligence-late-r10.md)) |
| Guards removed (D48b) | owner decision; engine back at the OBS-trial version | 1080p unaffected; 720p stays unsupported, its two failures are back; the seven failing sequences kept as tests ([D48b](../project/decisions.md)) |
| Analyzer restart mid-game, measured | five restart points, 5-60 s lost, and a real SIGKILL | A live restart forgets everything: weakest model for the rest of the game (medians 2-4 points off, up to 42); resuming alone does not save the full model, since it takes 19-21 s and 12 s is the limit ([report](../reports/restart-test.md)) |
| Incomplete kill count: models without it (D49, model v6) | simulated on DLNS validation; replayed on week 57 | After a gap or late start the probability stays near the uninterrupted one: median / p95 distance 2.1 / 16.3 -> 0.4 / 2.0 points; restart replay medians 1.6-4.2 -> 0.0-0.4. Better accuracy on outcomes is not established (intervals include 0). Needs a readable minimap; a new late session takes 75-90 s to get there. The kill count itself stays incomplete ([report](../reports/kill-gap.md)) |
| Resume a live game after a restart (`--resume`, D50) | real process killed and restarted on a simulated week 57 feed, and with OBS ([report](../reports/obs-restart.md)) | Kills, events, graph and Mid Boss claims kept; no stored frame lost. Restarted at once: 3 s gap, full model kept. After 20 s: count incomplete, D49 models. From a saved state (D51) the first new frame is stored about 3 s after launch even on a 10.5 h session ([report](../reports/live-resume.md)) |
| One command for a broadcast (`dlns_live.live`, D53) | real process on a replayed stream: killed, frozen, feed lost; with OBS: also camera off and OBS restarted ([report](../reports/obs-restart.md)); not a real live game | Checks the set-up, restarts the analyzer by itself on the same session: next frame 4-6 s after a kill ([how](../use/obs.md)) |
| Small clock jumps keep the kill count (D54) | seven scans, seven live sessions, dense read of the live digit reader | A broadcast skip of a few seconds or one low clock reading no longer costs the kill count; no kill gained or lost; Claude round 4: two P2, fixed ([report](../reports/clock-skips.md)) |
| Runs on Windows (D55) | 1,123 tests on a GitHub Windows machine, with the real launcher on a live stream; six games read with the portable reader on the Mac | Same matches, winners and event counts as with Apple's reader; never tried on a Windows PC or with OBS there; Claude round 5: one P2 and five P3, fixed ([guide](../use/windows.md), [report](../reports/text-readers.md)) |
| Team strength tested again (D56) | 474 held-out matches walk-forward, rule set in advance, independent check | Real signal, mostly before minute 10; not established under live conditions, so not shipped ([report](../reports/team-strength.md)) |
| Team strength in the background (D57) | Settings frozen 2026-12-22, rule set in advance; replay of a stored broadcast with and without it | Shown output identical; first look after 70 new matches (about two months) |
| Tier 3 on video with the minimap (D37) | validated on 4 finals games; guarded on week 40 | finals at tier 2 reach tier 3 on 14 of 14 snapshots, median distance to the API probability 0.014 -> 0.011 and 0.005 -> 0.002; minimap counts equal the API on 56 side-snapshots: guardians 51, walkers 53, base 56; every miss one structure late. Week 40's older map read base_lost 5 against 0; the guard switches structure state off there |
| Respawn countdown on week 40 (D34) | fixed, fitted there | digits sit 7 px higher on that broadcast; read rate 0 -> 0.77 of API-dead portraits (finals 0.966), revives found 0 -> 7 |

Reports: `docs/reports/readers-on-footage.md`, `model-on-video.md`, `model-eval-ablation.md`;
reader docs `docs/readers/portraits.md`, `killfeed.md`, `draft.md`, `scene.md`, `layouts.md`.
Decisions D25 to D29. Codex reviewed the engine use of the readers twice: round 1 (15
findings) and round 2 (20 findings, 9 of them P0), fixed with tests except two open items; see section 11.

Still weak: hero identity covers fewer than half the heroes; drafts on older broadcasts;
the second replay-banner style; latency numbers were taken on a heavily loaded machine (draft
read 2 to 3 s per frame, run once per 5 s and only off game).

## 1. What was built

Video in, win probability out, in one runnable project:

| Stage | Where | State |
|---|---|---|
| Video capture: files, stream URLs, capture devices | `video/source.py` | files validated; URLs implemented; devices simulated |
| HUD reading: clock, team and player souls, match ID, team names | `vision/hud.py`, `vision/glyph.py` | validated |
| Dead portraits (deaths) | `vision/` + classifier in `models/` | validated, held out |
| Minimap objectives (guardians, walkers, base) | `vision/minimap.py` | validated, held out |
| Post-game scoreboard (winner) | `vision/hud.py` | read correctly on one frame; not a measurement |
| Match-state engine: clock, identity, sides, deaths, replays and reruns | `engine/` | validated on two whole recordings |
| Database (SQLite), resume, corrections | `db/`, `pipeline.py` | implemented |
| High-rank data acquisition | `acquire/` | run for real: 20,003 Eternus matches |
| Win-probability model, training, evaluation | `ml/` | validated on a DLNS hold-out, with API inputs |
| Service, overlay, debug view, OBS client | `serve/`, `overlay/` | overlay rendered in headless Chromium; OBS itself simulated |

Mid Boss, Rejuvenator, kill feed, respawn countdowns, hero icons, draft and scene were added
in the second iteration (section 0). Player identity is still not read.

## 2. What works end to end

`uv run python -m dlns_live.run --source <video> --start 928 --duration 1900` on the NA
finals recording (game 1, 112691800), default hybrid reader, minimap and model v2, at 2
frames per second: 3,800 frames in 359 s (about 10.6 frames per second processed). Stored: 1
match with the right ID and team names, 51 deaths, 15 objective events, 3,240 predictions (328
at tier 1, 2,909 at tier 2, 3 at tier 0). The probability for amber, the side that lost, was
0.34 at 5:00, 0.09 at 10:00, 0.29 at 20:00 and 0.004 at 28:00; the API says sapphire won. No
match end was stored in this run: no scoreboard was read inside the window.

With `--realtime --serve` the same run drives the overlay at
`http://127.0.0.1:8765/overlay/` (checked earlier in the night in headless Chromium with a
screenshot, not inside OBS).

## 3. Tested on real DLNS footage

Two broadcasts, five game airings, 1 frame per second, Apple Vision reader, deaths scored
against the API payload of the on-screen match ID. Re-run after the last engine change.

| Scan | Match | Role | API deaths | Detected | Matched | Missed | Extra |
|---|---|---|---|---|---|---|---|
| A1 | 112691800 | classifier trained on it | 47 | 50 | 47 | 0 | 3 |
| A2 | 112714806 | classifier trained on it | 53 | 55 | 53 | 0 | 2 |
| A3 | 112714806, aired again | same match as A2 | 53 | 55 | 53 | 0 | 2 |
| B1 | 109111762 | **held out** | 65 | 71 | 63 | 2 | 8 |
| B2 | 109130915 | **held out** | 54 | 57 | 54 | 0 | 3 |

Held out: 117 of 119 deaths found (98.3%), every matched death on the right team, timing
within 1 s at the 90th percentile. The 11 extra and 2 missed detections on the held-out
broadcast were **not** looked at by eye. On A1 and A2 the extras checked by eye were
Rejuvenator revives and end-of-game deaths the API does not list. The match-ID misread rule
(D22) was tuned on reads from all five scans, so B is not held out for that rule.

With the default hybrid reader the held-out broadcast gives the same deaths (63 of 65 and
54 of 54) and reads more of the clock, but team totals agree with the API less often (19 of
28 snapshots against 23 of 28); that scan used the glyph model from before its last retrain.

Both whole recordings also run through one engine as tests (`tests/test_footage_replay.py`):
exactly two matches each, nothing applied from the second airing of game 2 or from highlight
blocks. Details and caveats: [docs/reports/cv-eval.md](../reports/cv-eval.md).

## 4. Computer-vision techniques and why

- **Fixed regions for the 2026 broadcast layout**, not detection: the HUD does not move, and
  a fixed crop costs nothing. Cost: another layout needs its own profile.
- **Numbers: a small glyph classifier** (segment digits, classify each with an MLP), about
  5 ms per frame, portable. **Match ID and team names: Apple Vision OCR**, about 135 ms,
  macOS only, called only when needed. The default "hybrid" reader combines them.
- **Faction by bar colour**, team by the name drawn next to it, never by screen side.
- **Deaths: a gradient-boosted classifier on 16 colour features per portrait**, debounced
  over frames. Chosen over a neural network because two games of labels were enough.
- **Objectives: colour masks at 24 known minimap positions**, debounced by elapsed time.
- Everything temporal (clock continuity, replays, pauses, reruns, misread IDs) is rules in
  the engine, because each rule can be stated, tested and traced to a frame.

## 5. The model and why

A logistic model in three tiers, each used only when its inputs are present: tier 1 soul
difference and game time, tier 2 adds kills and players alive, tier 3 adds objectives and Mid
Boss. Fitted on 13,664 ranked matches whose lobby average is Eternus, then a Platt slope per
tier from 341 DLNS matches. Chosen because the live inputs are few and often partly missing,
because it is monotone by construction (a bigger lead never lowers the probability), and
because on the DLNS hold-out the larger models did not beat it. The engine now supplies Mid
Boss and the minimap tracker the structure counts, so **tier 3 is reached on video**: on the
two finals games that run at tier 2, all 14 snapshots move to tier 3 with the minimap
replayed (D37, `docs/reports/model-on-video.md`).

## 6. Measured accuracy, calibration, latency

Model v2, DLNS hold-out of 102 matches (817 rows), labels from the API:

| Model | Log loss [95% CI] | Brier | ECE | AUC |
|---|---|---|---|---|
| Tier 1 | 0.493 [0.443, 0.551] | 0.165 | 0.042 | 0.838 |
| Tier 2 | 0.495 [0.444, 0.553] | 0.166 | 0.041 | 0.836 |
| Tier 3 | 0.494 [0.439, 0.556] | 0.165 | 0.035 | 0.839 |
| Baseline (time, soul difference) | 0.509 [0.469, 0.554] | 0.172 | 0.078 | 0.832 |

The intervals overlap: the model is better calibrated than the baseline, not shown to be more
accurate. The test set was looked at before the selection rule was last changed, so these are
exploratory, not a clean hold-out. These are fed with API values; the model has **not** been
scored on values read from video. On the Eternus hold-out (2,929 matches) the shipped recipe
gives log loss 0.596.

Minimap, held-out broadcast: 26 of 26 destructions found, 0 false; declared a median of 21 s
after the API time (p90 40 s). Glyph reader on the held-out broadcast: agrees with the Apple
Vision reader on 3,011 of 3,014 clocks, 6,000 of 6,000 team totals, 20,188 of 20,381 player
values; of 17 disagreements inspected, the glyph reader was right in 12.

Latency per frame on this Mac (120 real frames, before the glyph reader's last retrain):
hybrid median 10.5 ms, p95 129 ms (the frames that call Apple Vision); glyph only 9.3 ms and
11.1 ms; Apple Vision only 137 ms and 247 ms. Measured while other jobs were running.

## 7. Training data

- Win model: 20,003 Eternus matches downloaded from the Deadlock API (19,521 after dropping
  games with leavers; 13,664 in the training split of the shipped recipe), plus the league's
  own 548 archived matches, read only, for calibration and testing. Highest rank only, as
  instructed. Player identifiers are not stored.
- Dead-portrait classifier: games 1 and 2 of the NA finals recording, labels from the API.
- Glyph reader: digits from the NA finals recording, labelled by the Apple Vision reader
  (weak labels) and checked against the API where the API has the value.
- All of it is git-ignored under `data/` and `models/`.

## 8. Launch

```sh
cd .claude/worktrees/live-intelligence/live-intelligence
uv sync
uv run ruff check && uv run pytest        # 438 tests
uv run python -m dlns_live.run --source data/footage/vod/kSoLtekXbKk.mp4 \
    --start 928 --realtime --serve --fresh
# overlay http://127.0.0.1:8765/overlay/    developer view http://127.0.0.1:8765/debug/
```

The footage, scans and models exist on this machine only. On another machine see
[README.md](../../README.md) for downloading a recording and retraining.

## 9. OBS

[docs/use/obs.md](../use/obs.md): add a Browser Source pointing at the overlay URL; use the OBS
Virtual Camera as `--source device:<n>` to read the programme output. **None of this was run
inside OBS** (it is not installed here, blocker B1), and no existing OBS configuration was
touched.

## 10. Incomplete or unverified

- Nothing ran against a live stream or a capture device; only recorded files.
- Nothing ran inside OBS.
- 1080p only. The current layout on two recordings, four distinct matches; two older layouts
  on partial scans of two more (section 0).
- Week 40 (dzTBAt8Ec7c), the one other broadcast scanned in full, was used to fit the
  countdown gate (D34) and the compact feed reader (D35, one game tuned, two near-held-out).
  No broadcast is left that was used for neither fit. Objectives and Mid Boss lines are not
  read from the compact feed.
- Player identity is not read.
- Team soul totals match the API (floored to 1k) on 58 of 70 snapshot comparisons; largest
  error 2,183.
- Objective timing is 20 to 40 s late by design of the debounce.
- A game aired a second time gets no live state (decision D20).
- Windows and Linux have no reader for match ID, team names or the scoreboard.

## 11. Codex findings outstanding

Four reviews were run (reports in `docs/reviews/`, every finding in
[docs/project/review-log.md](../project/review-log.md)).

- Vision and engine: three rounds, the maximum. Round 3 said **do not sign off** (7 P1,
  12 P2). Sixteen were fixed afterwards and **those fixes are unreviewed**. Open: r3 #12,
  #14, #15 (all P2).
- Model, minimap, glyph reader and service: one round (4 P1, 14 P2), all fixed, **fixes
  unreviewed**.
- Second iteration (engine use of the new readers): three rounds, the maximum. Round 3 said
  **do not sign off** (13 of 20 round-2 fixes verified, 9 new findings). Everything was then
  fixed with tests except the delay part of r2 #1 (other results ending during a long
  broadcast delay can enter a live rating), which no longer matters while the shipped model
  uses no team rating. r2 #3 was resolved by tuning Elo per fold; Elo was then not
  significant and was removed (D32). **The round-3
  fixes are unreviewed.** 
- Week-40 work (D33-D36, pro adaptation): one round, 16 findings (7 P0, 6 P1, 3 P2), all
  confirmed and fixed with tests; kill and feed scores unchanged. **Fixes unreviewed.**

## 12. Next steps

[docs/history/backlog.md](backlog.md), in order: a fresh review of the unreviewed fixes; look at
the held-out extras and misses by eye; try it in OBS; more broadcasts; Mid Boss and
Rejuvenator.

## 13. Where things are

- Branch `research/live-intelligence` (pushed), draft PR 20, not set to merge.
- Worktree `.claude/worktrees/live-intelligence/`; agent worktrees `li-ml`, `li-serve`,
  `li-glyph`, `li-minimap`, `li-features`, `li-portraits`, `li-killfeed`, `li-draft` (branches `research/li-*`, local only, all merged into the
  research branch; safe to remove).
- Decisions `docs/project/decisions.md`, blockers `docs/history/blockers.md`, architecture
  `docs/how-it-works/architecture.md`, bibliography `docs/research/`.

## 14. Dashboard and main

`main` is at `3bb5a08`, unchanged. The branch differs from `main` only under
`live-intelligence/` (checked with `git diff --name-only main...HEAD -- . ':!live-intelligence'`:
no files). The dashboard's own Python checks pass from this worktree (1,097 passed, 1
skipped). The site's npm checks were not run, since no site file changed. The registry and
archive were only read; the `match-archive` release was not touched; nothing was deployed.
