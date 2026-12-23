# Computer vision and engine: evaluation on real footage

Every number here comes from broadcast video of the league, scored against the Deadlock API
payload of the match named by the on-screen match ID (`label_source = api`). Nothing in this
file is synthetic. Synthetic tests exist (the unit tests) and say nothing about accuracy.

Reproduce: `uv run python -m dlns_live.tools.scan <video> --fps 1 --strips`, then
`tools.enrich <scan>` and `eval.cv_eval <scan> --match <id>`. Scans are sampled at 1 frame per
second with the Apple Vision reader. All five rows were re-run after the round-3 fixes (commit
"Codex round 3"); the death counts did not change.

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

Extra detections and the kill-count error are different numbers. Over A1, A2, B1 and B2
(A3 is the same match as A2) there are 3 + 2 + 8 + 3 = 16 extra detections; 10 of them are
now recorded `uncertain` as Rejuvenator revives and not counted as kills (3, 1, 3, 3, after
Codex extras r3; `docs/reports/readers-on-footage.md`). The net team-count error, |engine −
API| summed over both sides, is smaller because misses offset extras: 0, 1, 3 and 0 now (B1:
engine 54 and 14 against the API's 52 and 13; 8 extras, 3 of them revives, minus 2 misses), 14
in total before the revive rule (published figures, not re-run) and 4 now. Re-run with `eval.cv_eval` on 2026-12-19; the table above
reproduced.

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
- Match ID: in A1 to A3 the ID strip was looked at 550 times and gave a number 496 times.
  74 of those were wrong (digits dropped or swapped) and 2 were the true ID of an earlier
  game shown in a highlight. No wrong ID became a match in these five runs. On the whole B
  recording an earlier version did start a match from the misread `10913095` (Codex r3 #2);
  the misread rule (D22) was then widened using reads from all five scans, B included, so B
  is not held out for that rule.
- Match ID "right" means the ID the engine settled on is the one the scan was cut for. The
  API payload of that ID then matches the deaths below; nothing else verifies it.
- Sides: faction from bar colour, team from the name drawn next to it. The evaluation
  command runs without the registry (its output says `side_status: unverified`). "right"
  rests on two things: the paired players, souls and deaths agree with the API's team 0 =
  amber (pairing is done inside the faction the engine chose, so this is a consistency
  check, not an independent one), and the names read (NEW LEGACY and MELEE CREEPS; LEVIATHAN
  and BUFF ENJOYERS) were compared by hand with the registry rows of the four matches on
  2026-12-19, through the alias Melee Creeps = cloud9. All four agree.
- Frames with a trusted clock also exclude frames where the clock was not read at all.

## Whole recordings through one engine

These are the cases where a per-game scan is too kind: highlights, breaks and reruns between
games. Both run as tests (`tests/test_footage_replay.py`, skipped without the scans).

- NA finals, A1 + A2 + A3 in video order: two matches, one `match_start` each. Nothing from
  the second airing of game 2 is applied: no events, no features, the stored match ends
  before it. Round 2 still let 9 frames through as live and round 3 found predictions
  published after HUD gaps inside the rerun (Codex r3 #1); both are fixed and asserted.
- EU finals, the full 2 h 47 min scan: exactly the two matches 109111762 and 109130915, one
  start each, and nothing applied after the second game's last live frame (the recording
  ends with a long highlight block). Before the round-3 fixes a misread ID started a third
  match with 4 confirmed deaths.

The round-3 fixes were not reviewed by Codex: round 3 was the last round allowed.

## The same held-out broadcast with the hybrid reader

The default live reader (glyph reader for numbers, Apple Vision for match ID and names) was
run over the whole B recording and scored the same way. The scan used the glyph model from
before its review fixes (retrained since, default confidence threshold raised to 0.9); it was
not repeated with the new model.

| Scan | API deaths | Detected | Matched | Missed | Trusted clock, share of game seconds | Team souls equal to API floored to 1k | Largest error |
|---|---|---|---|---|---|---|---|
| B1 hybrid | 65 | 71 | 63 | 2 | 98.0% | 12 of 14 | 1,940 |
| B2 hybrid | 54 | 57 | 54 | 0 | 98.3% | 7 of 14 | 2,183 |

Deaths are the same as with Apple Vision alone (same two misses). More of the game clock is
read (93% and 94% of game seconds with Apple Vision). Team totals at the API's snapshot times
agree less often (19 of 28 against 23 of 28); with 14 comparisons per game this is a weak
signal, and it was not investigated.

## Post-game scoreboard

Read on one frame of A1: winner, final game time (1704) and kills (15 and 32) all equal to the
API. One frame is not a measurement of reliability.

## Not measured

- Any broadcast layout other than the 2026 one; any resolution other than 1080p source.
- The glyph reader inside this evaluation (it has its own report, `docs/readers/glyph-reader.md`).
- Minimap objectives inside the live pipeline (the reader's own numbers: `docs/readers/minimap.md`).
- Live capture. Everything above is recorded video.
- Player identity: slots are paired with API players after the fact, for scoring only.
