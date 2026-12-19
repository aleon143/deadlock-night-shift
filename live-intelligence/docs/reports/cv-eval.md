# Computer vision and engine: evaluation on real footage

Every number here comes from broadcast video of the league, scored against the Deadlock API
payload of the match named by the on-screen match ID (`label_source = api`). Nothing in this
file is synthetic. Synthetic tests exist (the unit tests) and say nothing about accuracy.

Reproduce: `uv run python -m dlns_live.tools.scan <video> --fps 1 --strips`, then
`tools.enrich <scan>` and `eval.cv_eval <scan> --match <id>`. Scans are sampled at 1 frame per
second with the Apple Vision reader. State after commit "Codex r2 fixes".

## What was scored

| Scan | Broadcast | Match | Role |
|---|---|---|---|
| A1 | Shift #59 NA finals (`kSoLtekXbKk`), game 1 | 112691800 | classifier trained on it |
| A2 | same VOD, game 2, from clock 1:31 | 112714806 | classifier trained on it |
| A3 | same VOD, game 2 aired a second time | 112714806 | same match as A2, other frames |
| B1 | Shift #58 EU finals (`qp0mpcj7qYs`), game 1 | 109111762 | **held out** |
| B2 | same VOD, game 2 | 109130915 | **held out** |

The dead-portrait classifier was fitted on A1 and A2. B1 and B2 are a different broadcast,
different teams and heroes, never used for fitting or for choosing a threshold. The engine's
rules were developed while looking at A1 to A3; B1 and B2 were scored once, after the fixes.

## Deaths (kills)

A detected death counts as correct when the API has the same player dying within 4 s and the
victim's side and the credited side are both right.

| Scan | API deaths | Detected | Correct | Missed | Extra | Sides wrong | Timing p90 |
|---|---|---|---|---|---|---|---|
| A1 | 47 | 50 | 47 | 0 | 3 | 0 | 1.0 s |
| A2 | 53 | 55 | 53 | 0 | 2 | 0 | 1.0 s |
| A3 | 53 | 55 | 53 | 0 | 2 | 0 | 1.0 s |
| **B1** | 65 | 71 | 63 | 2 | 8 | 0 | 1.0 s |
| **B2** | 54 | 57 | 54 | 0 | 3 | 0 | 1.0 s |

Held out (B1 + B2): 117 of 119 API deaths found (98.3%), every one on the right side.

About the "extra" detections. The API's `death_details` leaves out deaths that end in a
Rejuvenator revive and deaths in the last seconds of a game; the HUD shows both.

- A1: all 3 looked at by eye. Each is a real death followed by a Rejuvenator revive.
- A2: 2. One (clock 1709) looked at: a real death at the end of the game. The other (1181)
  was a Rejuvenator revive in an earlier check.
- B1 and B2: 11 extras, **not looked at**. Five fall in the last 20 s of their game. The two
  missed deaths in B1 (clock 1742 and 1746) sit next to extras on the same side at 1747 to
  1757, so a wrong player-to-slot pairing in the scoring is as likely as a real miss. Until
  someone looks, count them as 2 misses and 11 unexplained detections.

Total kills per side therefore run above the API's by the number of extras (B1: 54 and 17
against 52 and 13).

## Clock, souls, identity

| Scan | Frames with trusted clock | Team souls equal to API floored to 1k | Largest error | Match ID | Sides |
|---|---|---|---|---|---|
| A1 | 98.4% | 11 of 14 | 1,233 | right | right |
| A2 | 88.7% | 13 of 14 | 1,356 | right | right |
| A3 | 85.3% | 11 of 14 | 1,722 | right | right |
| B1 | 91.9% | 14 of 14 | 986 | right | right |
| B2 | 81.0% | 9 of 14 | 2,183 | right | right |

- Clock: the remaining frames are replays, highlight reels and the frames around cuts, which
  the tracker is meant to refuse. Where the API gives a time, a detected death is within a
  second of it at the median.
- Souls are compared at the API's snapshot times only (every 3 minutes), so n is small.
- Match ID: read wrongly on 76 of 482 reads in A1 to A3 (digits dropped or swapped). The vote
  never settled on a wrong ID.
- Sides: faction from bar colour, team from the name drawn next to it. "right" means equal to
  the API's team 0 = amber and to the registry row.

## One video with a rerun

A1, A2 and A3 fed through one engine in video order (the real VOD order): two matches, one
`match_start` each, 50 and 54 deaths, and the second airing of game 2 (1,917 frames) marked
as replay with no state change. Before the round-2 fix this case overwrote game 2's rows.
Nine frames at the start of the second airing were still taken as live (a frozen clock equal
to the last live value); they produced no events.

## Post-game scoreboard

Read on one frame of A1: winner, final game time (1704) and kills (15 and 32) all equal to the
API. One frame is not a measurement of reliability.

## Not measured

- Any broadcast layout other than the 2026 one; any resolution other than 1080p source.
- The glyph reader inside this evaluation (it has its own report, `docs/glyph-reader.md`).
- Minimap objectives inside the live pipeline (the reader's own numbers: `docs/minimap.md`).
- Live capture. Everything above is recorded video.
- Player identity: slots are paired with API players after the fact, for scoring only.
