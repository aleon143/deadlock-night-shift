# Live trial, part 1: the full chain in real time, from a file (2026-12-21)

The live system (`dlns_live.run --realtime --serve`) was run on the week-57 broadcast
(`mALd-gdHnHQ`, match 107374334, video 1000-3200 s, the whole game and its result), paced like a
live feed and serving the overlay. A logger subscribed to `/events` recorded every published
state with its arrival time. OBS was not involved: part 2 (the OBS Virtual Camera as input, the
overlay as a Browser Source) needs OBS set up by the owner. Truth is `label_source = api`.
Week 57 is not a clean test of Mid Boss attribution any more (D46).

## Real-time behaviour (2 fps, as first run)

| Measure | Result |
|---|---|
| Frames processed | 4,385 of 4,400 (2 fps over 2,200 s) |
| Processing per frame, median / p95 / max | 57 / 64 / 66 ms |
| Published state behind the video clock, median / max | 0.0 / 0.65 s |
| Gap between published states, median / max | 0.5 / 1.3 s |
| Served status | live 3,634, idle 683, unreliable 24 (the first 12 s of the game, clock not confirmed), stale 5 (one 2.5 s stretch at 1815 s) |
| Tier of the in-game predictions | 3 on 3,366 of 3,465, from game second 9 |
| Result | amber, read at video 2987.5 s (API: amber) |
| Mid Boss | amber at 1039 and 1474 (API: amber at 1029 and 1459), the handover included |

Paced and unpaced runs gave identical events: pacing dropped no frame at 2 fps.

## Two problems found

**1. At 2 fps one death is counted up to three times.** All 54 API deaths were matched, but 10
more were confirmed (and 4 recorded uncertain, not counted): the final kills read 32-30 against
28-26 in the API. Portrait `left:2` was counted dead at game seconds 495, 500 and 505, which no
respawn allows. The same footage at 1 fps gives 54 of 54 with 2 extra confirmed (1055 and 1057,
sapphire). Every engine evaluation so far (the ten games, weeks 55 and 57) ran at 1 fps, while
the live runner defaulted to 2 fps: the default was a setting never tested end to end. Likely
cause, not yet confirmed: filters that count frames where they mean seconds. **Fix now:** the live
default is 1 fps (D47); 1 fps keeps up with ease (57 ms of work per frame) and gives tier 3 on
1,690 of 1,736 predictions. **Backlog:** make the engine's frame-counted filters time-based and
re-evaluate at 2 fps.

**2. The card flickered.** 124 live frames had no game clock read ("clock reading pending"),
mostly single frames during fights; each one blanked the probability, so the card greyed out to
"Calculating" about 60 times in the game. **Fix:** the overlay keeps the last probability and
clock of the same match for at most 2 s on such frames (`overlay/overlay.js`, `docs/use/obs.md`),
verified in Chromium with the replay tool on frames from this run: held 2.0 s, then off.

## Not tested yet (part 2, needs OBS)

The OBS Virtual Camera as input (`--source device:<n>`), the overlay as an OBS Browser Source
(transparency, placement, the browser's reconnects), and the latency from OBS frame to card.

Reproduce:

    uv run python -m dlns_live.run --source data/footage/vod/mALd-gdHnHQ.mp4 --start 1000 \
        --duration 2200 --realtime --serve --db data/live_trial/w57.db --fresh --fps 2
