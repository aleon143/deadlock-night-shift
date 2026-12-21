# Week 57 NA Challenger: a second broadcast used for no fit (2026-12-21)

Night Shift #57 NA Challenger VOD (`mALd-gdHnHQ`, 54 min), one game: match 107374334, Melee
Creeps vs Pulsar Esports. This broadcast was never scanned before, and nothing in the readers,
the engine or the model was changed for it. Truth is `label_source = api`. DLNS match data
originates from the dlns-stats community project.

**Unlike week 55, this match is in the DLNS test split** (start 2026-09-23, after the test cut
2026-09-17): it was used for no fit, no setting and no calibration, so its outcome scores are
held out as well as its readings. **One game is still a small sample.**

How it was run: `tools.scan` at 1 fps with strips and the portrait, kill-feed and scene
extras, then `tools.enrich` with no flags, as for weeks 52 and 55, on the code at `ab9941f`
(D45g). Then every measurement script with `--games mALd-gdHnHQ:107374334`. Outputs:
`data/eval/w57/`.

## Results

| Measure | Week 57 (unseen, test split) | Week 55 (unseen) | Ten scanned games |
|---|---|---|---|
| Kills one to one | **54 of 54**, 0 extra, 0 missed | 47 of 51, 1 extra | 562 of 569, 1 extra |
| Alive: exact / within ±1 | 91.7 % / 99.3 % | 93.4 % / 99.5 % | 93.3 % / 99.6 % |
| Alive, titan-loss window left out | 92.1 % / 99.7 % | 94.1 % / 99.7 % | 93.7 % / 99.8 % |
| Alive: runs of 2+ off, longest | 10 runs, **14 s** | 7 runs, 7 s | 60 runs, 23 s |
| Same, titan-loss window left out | 9 runs, 3 s | 6 runs, 4 s | 50 runs, 4 s |
| Multi-death fights, depth exact | 4 of 4 | 3 of 3 | 34 of 42 |
| Badge misses (before the API's end) | 0 | 0 | 0 |
| Souls difference: median / max | **495 / 803** | 227 / 770 | 301 / 4,382 |
| Structures (guardians, walkers, base) equal to API | 42 of 42 side-snapshots | 54 of 54 | |
| Mid Boss equal to API | **10 of 14** (14 of 14 after D46) | 17 of 18 | |
| Tier on video | 3 on 7 of 7 | 3 on 9 of 9 | |
| Win probability, video vs API, with the minimap: median / max | 1.4 / 4.1 points | 0.64 / 2.2 points | 1.1 / 21.6 points |
| Same, without the minimap | 2.2 / 7.8 points | 1.57 / 5.6 points | 1.6 / 24.4 points |

Log loss at the 7 API snapshots: API inputs 0.954, video inputs 1.006 (0.986 at tier 2). Both
are above 0.693: on this game the model leaned towards the team that lost, from the API's own
values as much as from the video's. That is a statement about the model on one game, not about
the readers.

- **Kills.** Every API death matched one to one, the first unseen broadcast with none missed.
- **Structures.** The round-map geometry (D45, fitted on week 52 only) read every guardian,
  walker and base count equal to the API at all 7 snapshots, so tier 3 held throughout.
- **Alive.** About as on the other games. The one 14 s run falls in a titan-loss window: with
  those windows left out, as for the other columns' second row, the longest run is 3 s.
- **Souls.** The difference between teams is further off than on week 55 or the ten games
  (median 495, the video side lower by 305 on average). Not yet explained.
- **Mid Boss.** 4 of 14 side-snapshots differ from the API by one (a claim counted for the
  wrong side, or early or late). Not yet looked at by eye.

## The two weak spots, checked by eye (2026-12-21)

**Mid Boss (10 of 14): one stolen Rejuvenator, read for the side that lost it.** Kinds of
evidence are kept apart here (corrected after Codex late r8 #10). The first scan read no Mid
Boss line from the feed at all: both of its claims came from the Rejuvenator credit icons
alone, dated at game seconds 1039 and 1471 and published 10 s later (1049, 1481); the API's
times are 1029 and 1459. By eye, the first was contested: sapphire killed it (the kill line
"STRYDE -> TEMPLE GUARDIAN" is in sapphire's colour; the API's `team_killed` is sapphire),
sapphire's Stryde and Konr captured the Rejuvenator, and its icons showed on sapphire's side
for 8 s (1037-1044). Amber's Birdee then captured it, from game second 1039 in the feed; the
API's `team_claimed` is amber. (A wipe before that capture, written here at first, is not in
the API: one sapphire player was dead at 1039.) The engine claims for a side 10 s after its
icons appear (`CREDIT_HOLD_S`), so it committed sapphire. The three "CAPTURED REJUVENATOR"
lines that show the handover were not read: in this compact feed style they carry no arrow
graphic, and the compact reader then found lines only by their arrow
(`vision/killfeed_compact.py`). One wrong side makes all 4 off
side-snapshots. The API is right here; the reader is wrong.

In the archive, 188 of 1,111 Mid Boss entries have a different killer and claimer. The only
other one in a scanned game (finals 112691800 at 974, full-style feed) was read right: there
the feed's claim lines were read. Icon runs are no safe signal alone: a held Rejuvenator shows
icons for 120-240 s, but runs of 8-30 s also occur on the other games.

**Souls difference (median 495): the HUD's resolution, not a misreading.** Past the first
minutes the HUD shows team souls in thousands ("56", "61k"), so each total is known to about
±500 and the difference to about ±1,000. Errors stay inside that (max 803). The bias of -305
"as live" is the HUD's 1-3 s delay: read 3 s later (`engine_aligned`), the bias is +17 and the
median difference error 373 (97 in the first 10 minutes, while totals are small and shown in
full). What it costs: the souls error alone moves the tier-3 probability by 1.4 points median,
4.0 at most, against 0.71 median and 8.0 at most on the ten games (`souls.md`): about twice
the usual median on this one game, with a smaller maximum. No reading fix is possible from
this HUD; reading the souls 3 s later would remove the bias but delay everything shown.

## Follow-up: the capture-line reader (D46, 2026-12-21)

The compact reader now reads the capture lines (yellow square, then a grey panel, no arrow),
and a claim goes to the last capturer. Week 57 rescanned with it
(`data/scans/mALd-gdHnHQ_d46`): both claims on the right side, Mid Boss **14 of 14**
side-snapshots, tier-3 median gap 1.4 points, max 4.1 -> 4.0, video log loss 1.006 -> 0.998,
kills 54 of 54. The reader was written after this miss (on week-40/52 crops), so week 57 is no
longer a clean test of Mid Boss attribution. The other numbers above are from the first scan
and still stand.

After Codex late r8 (D46a): capture lines form a session decided by its last capture alone,
the reader checks the grey panel's width (so urn lines are no captures), and week-57 frames
added two width rules (panel measured past the feed box, each edge alone). On the same
scan the engine still gives 14 of 14, both claims right, now decided 28 and 29 s after the
API times (23 and 25 s before: a session waits 10 s without lines). The stored scan holds the
D46 reader's lines; regrabbed from the video, the D46a reader reads the same lines on 33 of
34 capture frames (one amber line fewer at video 2546, the same side), so the replay was not
rerun.

## Conclusion

On a second broadcast never tuned on, and this time held out from the model as well, the
readers carry over: kills were perfect, structures complete and the video side reached tier 3
at every snapshot, within 1.4 points (median) of the probability the API's own values give.
The new weak spots are Mid Boss attribution (10 of 14), the souls difference (median 495) and
one 14 s alive run; they are the follow-ups. The model itself scored poorly on this game
(log loss 0.95 from API inputs), which one game cannot judge.

Reproduce (after `tools.scan` and `tools.enrich` as above):

    uv run python scripts/kills_one_to_one.py data/scans/mALd-gdHnHQ 107374334
    uv run python scripts/alive_accuracy.py --games mALd-gdHnHQ:107374334
    uv run python scripts/souls_accuracy.py --games mALd-gdHnHQ:107374334
    uv run python scripts/badge_misses.py --games mALd-gdHnHQ:107374334
    uv run python scripts/tier3_on_video.py --only-extra --extra mALd-gdHnHQ:107374334
