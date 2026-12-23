# Restarting the analyzer mid-game (2026-12-21)

What a crash or restart during a game costs, measured on week 57 (match 107374334). Nothing was
changed in the code. One game: read the sizes as rough.

**Two tests.** (1) *Replay:* the stored frames of the full OBS run (`obs_full.db`) were put through
the pipeline again with a restart at five game times and 5-60 s of missing frames, either as a new
session or resumed from the stored frames. The error is the difference from the uninterrupted
run's probability, not from the truth. (2) *Real process:* `dlns_live.run --realtime --serve` on the
VOD, killed with SIGKILL at video 2156 (about game second 1080) and started again.

## Today: a live source starts over

Every camera or stream session gets a new ID (D13 and `source_id_for`), so a restart remembers
nothing. Only a video file resumes.

| Restart at game second (10 s lost) | Kills counted by the end (uninterrupted 28-25) | Model after it | Error, median / p95 / max (points) |
|---|---|---|---|
| 10 | 28-25 | tier 3 | 0 / 0 / 0 |
| 300 | 27-21 | tier 1 | 2.8 / 10.6 / 30.9 |
| 900 | 19-9 | tier 1 | 4.1 / 13.4 / 26.3 |
| 1200 | 11-4 | tier 1, first Mid Boss claim forgotten | 2.2 / 10.6 / 19.9 |
| 1500 | 8-1 | tier 1, both Mid Boss claims forgotten | 1.7 / 6.4 / 41.6 |

The match, the sides and the winner were right in every case. The kill count is marked incomplete,
so the model does not use it; the overlay's event list and graph start empty.

## Resuming from the stored frames

| Feed lost | Result |
|---|---|
| 5 s | tier 3 kept at all five points; error at most 2.2 points |
| 10 s | tier 3 kept at four of five; tier 1 at 1200 |
| 15 s or more | tier 1 for the rest of the game, unless the restart is over by about 0:30 |

The limit is `GAP_BREAKS_KILLS_S` (12 s between trusted frames): a longer gap can hide a death. In the
resumed runs the final kill count was nevertheless 0 to 3 short, with 15-60 s lost, so most of the
loss comes from discarding a nearly right count. Once on tier 1 the error is about the same as for a
new session (medians 1.6-4.2 points), but kills, events and Mid Boss claims before the gap are kept.

## The real process

| Measure | Result |
|---|---|
| Database after SIGKILL | intact; the last 16 s of frames were lost (written every 20 frames) |
| New session: launch to first state / probability | 12 s / 13 s |
| Resume at about game second 1080: launch to first state | 19-21 s |
| Resume with no feed lost (a file) | tier 3, kills complete |
| Resume with 25 s of feed lost | tier 1, kills kept but incomplete |

The rebuild costs about 11 ms a stored frame, 25 s at the end of a game. So resuming a live source
by itself would **not** keep the full model: 19-21 s plus the unwritten frames is over the 12 s limit.

## What would help

1. **Resume a live session** (an explicit option, same camera): keeps kills, events, the graph and
   Mid Boss claims. Write every frame at once, so a crash loses at most one.
2. **Use a nearly complete kill count** after a short gap instead of dropping it for the rest of the
   game. This is where the accuracy is lost. It needs validating on the training matches: remove the
   kills of a random 15-60 s and compare tier 3 on the short count with tier 1. Joining late is the
   same problem with a longer gap.
3. Capture frames while rebuilding, so only the start-up time is lost.

## Not tested

A real camera restart, restarting OBS itself or the virtual camera, a restart during a pause or a
break, and the overlay page in OBS across the restart (its reconnect was tested in Chromium).
Scripts and raw output: `data/eval/restart/` (git-ignored).
