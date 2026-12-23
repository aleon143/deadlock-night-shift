# Architecture

```
video file / stream URL / capture device
        |  video/source.py      ffmpeg samples frames (live default 1 fps, D47), letterboxed to 1920x1080
        v
Frame(video_time_s, image)
        |  vision/hud.py        fixed regions from vision/layout.py
        |    bar colours  -> in-game? which faction is on which screen side
        |    reader       -> clock, team souls, player souls (every frame);
        |                    match ID, team names (every 10th frame, every frame until settled)
        |    portrait.py  -> P(dead) for each of the 12 portraits
        |    minimap.py   -> structure icons present / absent
        v
HudObservation                  what one frame showed: raw text, parsed value, confidence
        |  engine/engine.py     deterministic; the only place that decides what is true
        |    clock.py     -> live / paused / replay / pending
        |    filters.py   -> k-of-n confirmation, plausibility steps, votes
        v
Tick: state snapshot, new events, model features
        |  pipeline.py
        +--> db/store.py        SQLite: observations, matches, events, snapshots, predictions
        +--> ml/inference.py    P(amber wins) from the highest tier whose inputs are present
        +--> serve/bus.py  -->  serve/app.py  -->  overlay/ (OBS browser source), /debug/
```

## Layers and what each may do

| Layer | Knows | Never does |
|---|---|---|
| `video` | How to get frames and their source timestamps | Interpret pixels |
| `vision` | Where fields are and how to read one frame | Remember anything between frames, correct a reading |
| `engine` | Time: confirmation, plausibility, replays, match identity, sides, events | Touch pixels, the database or the network |
| `pipeline` | Order of work, persistence, health, the model call | Decide what is true |
| `serve` | Delivery and staleness | Compute state |
| `ml` | Features from API payloads, training, calibration, inference | Read video |
| `acquire` | Polite, resumable downloads from the Deadlock API | Write outside `data/` |

The contracts between them are in [contracts.md](contracts.md): the feature mapping (section
2), the model interface (section 3) and the state snapshot (section 4).

## Three clocks

| Clock | Meaning | Stored as |
|---|---|---|
| Video time | Position in the source, or seconds since capture began | `video_time_ms`, `video_time_s` |
| Game time | The in-game clock, only when the clock tracker accepted the reading | `game_time_s` |
| Processing time | Wall clock when this project handled the row | `processed_at`, `wall_time` |

They are never converted into each other except by the clock tracker, which holds the live
relation between video time and game time and updates it through pauses.

## Five identities

| Identity | Example | Decided from |
|---|---|---|
| Screen side | `left` | The layout profile |
| Faction | `amber` | Colour of the soul bar on that screen side, voted over frames |
| Team | `new-legacy` | The name drawn next to the bar, matched to registry aliases; cross-checked with the registry row of the on-screen match ID |
| Player | HUD slot `left:3` | Position in the top bar; mapped to an API player only in evaluation |
| Benefiting and affected side | A death in an amber slot benefits `sapphire` | The event rule |

`matches.side_status` records how well the team assignment is supported: `confirmed` (screen
and registry agree), `conflict` (they disagree: the screen is shown, the evidence of both is
stored, health turns `unreliable`), `unverified` (only one source).

## From observation to event to prediction

Every stored row can be traced back:

1. `observations.payload` holds the raw text and confidence of every field of a frame, with
   the clock tracker's verdict (`clock_status`) beside it.
2. An event's `evidence` names the frames and readings behind it; its `event_id` is a hash of
   match, type, subject and ordinal, so the same footage gives the same IDs.
3. `snapshots.features` is the exact model input of a tick; `predictions` holds the output
   with the model version; `runs` records layout, reader and model for each processing run.
4. `corrections` are manual overrides (`set_match_id`, `set_sides`, `void_event`). They are
   applied when the engine is rebuilt from stored observations, so a correction changes the
   derived rows and leaves the observations as they were.

## Failure handling

| Situation | Behaviour |
|---|---|
| One misread value | Rejected by the field's filter; stored as an observation only |
| Clock misread | `pending`; the live clock does not move |
| Replay or highlight | `replay`; no state change, no events, no probability |
| Pause | `paused`; state kept |
| HUD gone (desk, ads, draft) | `idle`; state kept for when the HUD returns |
| Gap of 12 s or more while a game runs | Kills marked incomplete, kill features become `None`, the model drops to a lower tier; deaths first seen after the gap are `uncertain` |
| Joining mid-game | Same as a gap from 0:00 |
| New match ID confirmed | New match, trackers reset; an ID of a game already finished in this source is treated as a replay |
| Clock restarts and stays restarted without a readable ID | New unidentified match after 150 s |
| Process restart | Stored observations are replayed through a fresh engine, then processing continues: always for a file; for a device or stream with `--resume` (contracts §7), otherwise a new session |
| Slow tick on a live source | The reader thread keeps only the newest frame |
| Pipeline stops publishing | The service reports `stale` after 5 s and the overlay hides the probability |

## Data separation

Nothing is written outside `live-intelligence/`. The dashboard's registry
(`data/nightshift/*.csv`) and match archive are opened read-only; registry rows are copied into
the SQLite reference tables. Match data in the archive originates from the dlns-stats
community project and the Deadlock API (deadlock-api.com); both are credited wherever their
data is used. Videos, scans, databases and models stay under git-ignored `data/` and `models/`.
