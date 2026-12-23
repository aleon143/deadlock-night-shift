# Live intelligence (research)

Watches the Deadlock Night Shift broadcast, reads the match state off the spectator HUD,
stores it, and estimates each team's chance of winning for an OBS browser-source overlay.

This is a research project inside the dashboard repository and independent of it: its own
dependencies, database, tests and docs live in this folder, and it only reads the dashboard's
registry and match archive. Nothing here is deployed.

Match data comes from the [Deadlock API](https://deadlock-api.com) and, for Night Shift games,
from the [dlns-stats](https://dlns-stats.co.uk) ([source](https://github.com/Jonesyboy07/dlns-stats-site)) community project through the dashboard's
archive. Not endorsed by Valve; Deadlock and its art are Valve's.

## Setup

```sh
cd live-intelligence
uv sync                      # Python 3.12; installs ffmpeg and yt-dlp inside .venv
uv run pytest                # offline, about 5 s
```

Text readers (`--reader`): `glyph` reads the numeric fields (clock, souls) with a small model
of its own, about 8 ms a frame. Match ID, team names and the post-game scoreboard need a general
reader beside it: `hybrid`, the default on macOS, uses Apple's Vision framework (`ocrmac`);
`portable`, the default elsewhere, uses RapidOCR. `vision` reads everything with Apple's.
Windows: see [docs/windows.md](docs/windows.md). On a broadcast PC: [docs/show-day.md](docs/show-day.md).

The win-probability model is not in Git (`models/` is ignored). Build it with the commands
in [docs/model.md](docs/model.md); `models/current` is what a run loads. Without a model
the pipeline runs and publishes state with no probability.

Footage, scans, databases and models are git-ignored under `data/` and `models/`.

```sh
# one public VOD from the league's channel (4.7 GB, 1080p60, video only)
FF=$(uv run python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")
uv run yt-dlp --ffmpeg-location "$FF" -f 299 -N 8 -o "data/footage/vod/%(id)s.%(ext)s" \
    "https://www.youtube.com/watch?v=kSoLtekXbKk"
```

## Run

```sh
# Recorded-video demonstration: plays game 1 at real-time speed and serves the overlay
uv run python -m dlns_live.run --source data/footage/vod/kSoLtekXbKk.mp4 \
    --start 928 --duration 1900 --realtime --serve --fresh
#   overlay  http://127.0.0.1:8765/overlay/
#   debug    http://127.0.0.1:8765/debug/

# The same footage as fast as the machine allows, into the database only
uv run python -m dlns_live.run --source data/footage/vod/kSoLtekXbKk.mp4 --start 928 --duration 1900

# Overlay demonstration with no video and no vision (synthetic sample)
uv run python -m dlns_live.serve.replay --file overlay/sample/state_sample.jsonl --speed 4 --loop

# Live: a capture device (OBS Virtual Camera) or a stream URL
uv run python -m dlns_live.run --source device:0 --serve
```

Connecting to OBS is described in [docs/obs.md](docs/obs.md). OBS is not installed on the
machine this was built on, so those steps are untested.

A file is identified by its content, and a run on it resumes where the last one stopped:
stored observations are replayed through the engine first. `--fresh` forgets them. A capture
device or stream gets a new source ID each session.

## Evaluate

```sh
uv run python -m dlns_live.tools.scan data/footage/vod/kSoLtekXbKk.mp4 --fps 1 --start 900 \
    --duration 1850 --strips                       # cache what the vision layer saw
uv run python -m dlns_live.tools.enrich data/scans/kSoLtekXbKk
uv run python -m dlns_live.eval.cv_eval data/scans/kSoLtekXbKk --match 112691800

uv run python -m dlns_live.eval.bench data/footage/vod/kSoLtekXbKk.mp4 --start 1500   # latency
```

Results: vision and engine on real footage in [docs/reports/cv-eval.md](docs/reports/cv-eval.md),
the model in [docs/reports/model-eval.md](docs/reports/model-eval.md), minimap objectives in
[docs/minimap.md](docs/minimap.md), the glyph reader in [docs/glyph-reader.md](docs/glyph-reader.md).
Model training: [docs/model.md](docs/model.md), [docs/data.md](docs/data.md).

## Where things are

| Path | What |
|---|---|
| `src/dlns_live/video` | Frame sources (ffmpeg, capture device) |
| `src/dlns_live/vision` | Layout profile, text readers, death classifier, minimap, scoreboard |
| `src/dlns_live/engine` | Clock tracker, filters, match-state engine |
| `src/dlns_live/db` | SQLite schema and store |
| `src/dlns_live/pipeline.py`, `run.py` | The live loop and its command |
| `src/dlns_live/acquire`, `ml` | Deadlock API client, features, training, inference |
| `src/dlns_live/serve`, `overlay/` | Local service, overlay, developer view |
| `src/dlns_live/tools`, `eval` | Scanning, labelling from the API, evaluation |
| `docs/` | [architecture](docs/architecture.md), [contracts](docs/contracts.md), [broadcast inventory](docs/broadcast.md), [decisions](docs/decisions.md), [research](docs/research/), [reports](docs/reports/), [review log](docs/review-log.md), [backlog](docs/backlog.md) |
| `PROGRESS.md` | State of the work and how to resume it |
