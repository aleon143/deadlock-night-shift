# Progress: live intelligence (research)

Branch `research/live-intelligence`, worktree `.claude/worktrees/live-intelligence/`, project
directory `live-intelligence/`. Nothing outside that directory is modified. Never merged, never
deployed; integration is the owner's decision.

Last updated 2026-12-19 (during the autonomous run).

## Phases

- [x] Phase 0: worktree, hardware inspection, environment, broadcast inspection, contracts
- [x] Phase 1: video ingestion (`video/source.py`: files, URLs, capture devices)
- [x] Phase 2: computer vision (clock, souls, match ID, team names, dead portraits, post-game
      scoreboard). Glyph reader and minimap objectives: built by agents, merge pending.
- [x] Phase 3: event engine and database (`engine/`, `db/`, `pipeline.py`)
- [ ] Phase 4: historical data and training (agent, branch `research/li-ml`; v0 model merged,
      high-rank retrain in progress)
- [ ] Phase 5: win probability model (same agent)
- [x] Phase 6: live integration (service, overlay, OBS client). Not tried inside OBS (B1).
- [ ] Phase 7: validation, Codex review, handoff. CV and engine: round 1 fixed (21 findings),
      round 2 running. Serve, ML, glyph, minimap: not reviewed yet.

## Measured so far (real footage, labels from the API)

Shift #59 NA finals VOD (`kSoLtekXbKk`), after the round-1 fixes. The dead-portrait
classifier was trained on games 1 and 2 of this VOD, so these are not held-out numbers for
the classifier; the second VOD is.

| Scan | Match | API deaths | Detected | Matched | Sides right | Timing p90 | Team souls exact |
|---|---|---|---|---|---|---|---|
| game 1 | 112691800 | 47 | 50 | 47 | 47 | 1.0 s | 11 of 14 |
| game 2 (from clock 1:31) | 112714806 | 53 | 55 | 53 | 53 | 1.0 s | 13 of 14 |
| game 2, second airing | 112714806 | 53 | 55 | 53 | 53 | 1.0 s | 11 of 14 |

The extra detections were checked by eye where noted in `docs/reports/cv-eval.md`: Rejuvenator
revives and end-of-game deaths, which the API's `death_details` does not list.

## Facts established

- Machine: Apple M1 Pro, 10 cores, 16 GB, macOS 26.6; no system ffmpeg, OBS or tesseract:
  ffmpeg comes from `imageio-ffmpeg`, downloads from `yt-dlp`, both inside `.venv`.
- VODs: 233 registry series carry a public YouTube link on the league's channel.
- The HUD shows the match ID bottom-right; the match payload in the dashboard archive (read
  only) gives labels aligned by game clock.
- Left of the top bar was amber in every inspected game; teams swap sides between games. The
  engine reads the bar colour and does not assume this.
- The NA finals VOD airs game 2 twice (second time from video 7,116 s) with the same match ID.

## Decisions, blockers, backlog

`docs/decisions.md`, `docs/blockers.md`, `docs/backlog.md`, `docs/review-log.md`.

## Data on this machine (git-ignored, under `data/` and `models/`)

- `data/footage/vod/kSoLtekXbKk.mp4`, `qp0mpcj7qYs.mp4` (Shift #58 EU finals)
- `data/scans/<name>/`: cached observations and top-bar/minimap strips
- `models/`: win-probability bundles (`v0-dlns`, later ones from the ML agent)

## Other worktrees of this initiative

`.claude/worktrees/li-ml`, `li-serve` (merged), `li-glyph`, `li-minimap`: one branch each,
`research/li-*`. They can be removed once merged into `research/live-intelligence`.

## Resume

```sh
cd .claude/worktrees/live-intelligence/live-intelligence
uv sync
uv run ruff check && uv run pytest           # 225 tests at the last commit
# recorded-video demonstration: overlay at http://127.0.0.1:8765/overlay/
uv run python -m dlns_live.run --source data/footage/vod/kSoLtekXbKk.mp4 \
    --start 928 --realtime --serve
# evaluate a cached scan against the API
uv run python -m dlns_live.tools.enrich data/scans/kSoLtekXbKk
uv run python -m dlns_live.eval.cv_eval data/scans/kSoLtekXbKk --match 112691800
```
