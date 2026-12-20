# Week 52: the missed and extra kills, checked by eye

Broadcast `N1SiFHm7XiA` (DLNS week 52), games 100502891, 100512229 and 100521177, after D39:
160 of 178 API deaths paired one-to-one (±4 s, same side), 18 missed, 6 extra
(`scripts/kills_one_to_one.py`, `label_source = api`). Each miss and extra was located in the
VOD at its game time and looked at frame by frame (portrait strip and kill feed), with the
engine's evidence for the deaths nearby. The causes below are what the frames show. The
"would fix" counts are estimates for the week-52 numbers only, not measured results.

## Causes

| Cause | Missed | Extra | Seen at (game s) |
|---|---|---|---|
| A. One portrait read as dead all game | 8 | 0 | 100502891: 873, 944, 1069, 1188, 1533, 1646, 1757, 1779 |
| B. Long player name read as an objective line | 5 | 0 | 100512229: 272; 100521177: 947, 1276, 1681, 2278 |
| C. Portrait time kept where the feed time was right | 3 | 3 | 100512229: 1310; 100521177: 1279, 2254 |
| D. A death paired with the previous kill line | 1 | 1 | 100521177: 809 (line of 802 taken) |
| E. Portrait death recorded 10 s late | 1 | 1 | 100512229: 867 (dated 877, which pushed 877's death to 880) |
| F. Unexplained | 0 | 1 | 100512229: 1584 (portrait and feed both 5 s after the API's 1579) |

### A. One portrait read as dead all game (8 misses)

In 100502891 the dead-portrait classifier rates sapphire's first portrait dead on 97.9 % of
frames, while a respawn countdown shows on that portrait on 10.7 % of them. The hero has pale,
grey art (seen alive and full colour at 14:20-14:46 while rated 0.998 dead). Because the slot
never leaves "dead", no new death starts there. Each of the 8 misses has a countdown on that
portrait within 8 s, and the feed read most of their kill lines (amber kills sapphire at
1962, 2086, 2550 s video time). Those lines had no portrait death to pair with, so none counted.
In this first count (classifier output over every frame) no other slot of the three games is rated dead more than 16 % of the time; the engine's own per-second tally puts 100521177 right 3 at 17.0 %, and one finals slot reaches 24.7 % (Codex week-52 r1 #11, r2 H).

Would fix: a slot whose dead rate is far above its countdown rate is treated as unreadable by
the classifier, and its deaths come from the countdown alone (start and end). The countdown
rule today can only add "dead", never clear it. Up to 8.

### B. Long player name read as an objective line (5 misses)

The compact feed reader (fitted on week 40) counts a line as a kill when the victim's panel is
in the other side's colour and at most 140 px wide (`KILL_MAX_W`). One week-52 player, FEAKY MLC
GOOBER, has a panel 162-176 px wide. Every kill of that player is reported as kind "other",
the portrait death finds no kill line, and it is held as uncertain (not counted). Seen clearly
at 4:32 of 100512229 (LEFAA kills FEAKY MLC GOOBER, read "other" on all 8 frames).

Width alone cannot separate them. Objective panels in the victim side's colour (FRIENDLY
SHRINE, WALKER, PATRON, GUARDIAN, BASE GUARDIAN) measure 152-204 px on the same broadcast
(157 panels measured, sheet in `data/eval/w52_eye/panels_w52.jpg`). Every one of those reads
"FRIENDLY ..." at the panel's start.

Would fix: a wide panel in the other side's colour counts as a kill unless the word FRIENDLY
is found at its start, matched as a fixed graphic like the arrow (portable, no OCR). At 947 the
death was also flagged a Rejuvenator revive (2 s countdown, the side held a credit). A kill line
should override that flag, because the API lists this death. Up to 5.

### C. Portrait time kept where the feed time was right (3 misses, 3 extras)

The portrait went dead 3-5 s after the API death. The paired kill line was 1-2 s after it.
The engine uses the feed time only when the portrait is more than `WITNESS_LATE_S` = 4 s
later. At 3 and 4 s gaps it kept the portrait time and fell outside the ±4 s pairing.

| API | Feed line | Portrait (used) |
|---|---|---|
| 1310 | 1312 | 1315 |
| 1279 | 1281 | 1284 |
| 2254 | 2255 | 2259 |

Would fix: prefer the feed time whenever a line confirms the death. This only moves times; the
count over 180 s barely changes. It needs checking on the finals and week 40 before adopting.

### D, E, F (3 misses, 3 extras)

- **D:** the death at 809 (portrait) took the kill line at 803, which belonged to the API
  death at 802. Its time was then replaced with 803. The witness window (-12 to +10 s) lets a
  death take an earlier line already explained by another death.
- **E:** amber's third portrait shows a countdown from 868 (25, 23, 21, ...), but the
  classifier stayed below 0.5 and the countdown rule did not take it until 877. Why the
  countdown was not accepted is not traced yet.
- **F:** feed and portrait agree on 1584; the API says 1579.

## Not seen

No miss came from a broadcast cut, a kill replay or a coverage break (after D39). Every miss
happened in live play with the HUD on screen.

## Files

- Frames and sheets: `data/eval/w52_eye/` (git-ignored).
- Lists: `data/eval/w52_misses.json`, `data/eval/w52_deaths.json` (git-ignored).

## After D40 (2026-12-20)

Fixes 1, 2 (with the revive part, limited to a kill line within 3 s) and 3 are in. The week-52
feed was re-read from crops (`tools.eval_killfeed dump`, then `tools.enrich --portraits
--killfeed`), and so was week 40's.

| | Before | After |
|---|---|---|
| Week 52, one-to-one (of 178) | 160 | **175** |
| Week 52, extra / net kill error | 6 / 14 | 3 / 0 |
| Week 40, one-to-one (of 172) | 167 | 169 |
| Finals, one-to-one (of 219) | 218 | 218 |

Left on week 52: 100512229 one missed and one extra, 100521177 two and two. The win model
on video does not move measurably (D40). These numbers are fitted on week 52.

## After Codex week-52 r1 (2026-12-20)

Codex found 12 problems in D38-D40 (review log); all fixed. One of them was a real false kill
in this footage: one compact line confirmed two revives at 948 and 951 s of 100521177. After
the fixes, 176 of 178 deaths pair one-to-one, 1 extra, net kill error 1. After round 2
(joint line assignment, D40b) the totals are the same; left: 867 s of 100512229 (portrait
10 s late, its extra at 880) and 1276 s of 100521177 (an amber death no kill line confirmed;
the line is the long-name case and is not read as a kill). The 809 s death now pairs.
Week 40 and the finals keep their totals, but Codex (round 2) found individual witness
assignments there changed between ec4c12a and 4fcb6f9 (on 109111762 two deaths of right
slots 5 and 1 swapped dates 1744 and 1754): the totals do not show event-level changes.

