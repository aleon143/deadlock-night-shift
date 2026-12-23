# Development

How to run, evaluate and find things. For a broadcast PC see [show-day.md](use/show-day.md) instead.

## Setup

```sh
cd live-intelligence
uv sync                      # Python 3.12; installs ffmpeg and yt-dlp inside .venv
uv run pytest                # offline, about two minutes
```

Text readers (`--reader`): `glyph` reads the numeric fields (clock, souls) with a small model
of its own, about 8 ms a frame. Match ID, team names and the post-game scoreboard need a general
reader beside it: `hybrid`, the default on macOS, uses Apple's Vision framework (`ocrmac`);
`portable`, the default elsewhere, uses RapidOCR. `vision` reads everything with Apple's.
Windows: see [windows.md](use/windows.md).

The win-probability model is not in Git (`models/` is ignored). Build it with the commands
in [model.md](how-it-works/model.md); `models/current` is what a run loads. Without a model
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
uv run python -m dlns_live.live --source device:2
```

Connecting to OBS is described in [obs.md](use/obs.md), tested with OBS 33 on macOS.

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

Results: vision and engine on real footage in [reports/cv-eval.md](reports/cv-eval.md),
the model in [reports/model-eval.md](reports/model-eval.md), minimap objectives in
[minimap.md](readers/minimap.md), the glyph reader in [glyph-reader.md](readers/glyph-reader.md).
Model training: [model.md](how-it-works/model.md), [data.md](how-it-works/data.md).

## Where things are

Code, under `src/dlns_live/`:

| Path | What |
|---|---|
| `live.py` | The command for a show: checks, starts the analyzer, restarts it |
| `run.py`, `pipeline.py` | The analyzer: its command and its main loop |
| `video/`, `capture/` | Pictures from a camera, file or stream; read-only OBS client |
| `vision/` | [Screen readers](readers/README.md) and their small models |
| `engine/` | Clock, confirmation of readings, match state |
| `ml/`, `acquire/` | Model: features, training, prediction; downloads of training data |
| `serve/`, `../../overlay/` | Local web service; overlay and debug page |
| `db/` | SQLite schema and store |
| `tools/`, `eval/` | Scanning footage, training readers, evaluation |

Scripts, under `scripts/`: `make_package.py` makes the [ZIP](use/windows.md#make-the-zip); `ml_report.py` writes the model report;
`serve_make_sample.py` makes the demo data. The others each belong to one [report](reports/README.md), which names them.

[How the parts work together](how-it-works/architecture.md) · [contracts between them](how-it-works/contracts.md) ·
[decisions](project/decisions.md) · [status](project/status.md)

## Before a push

```sh
uv run ruff check && uv run ruff format --check && uv run pytest
```

GitHub then runs the tests, the ZIP and both ways of setting up on Windows. New document? Add it to the README of its folder.
A test checks that no link is broken.
