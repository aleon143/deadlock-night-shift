# Progress: live intelligence (research)

Branch `research/live-intelligence`, worktree `.claude/worktrees/live-intelligence/`, project
directory `live-intelligence/`. Nothing outside that directory is modified.

## Phases

- [x] Phase 0: worktree, hardware inspection, environment, broadcast inspection, contracts
- [ ] Phase 1: video ingestion
- [ ] Phase 2: computer vision
- [ ] Phase 3: event engine and database
- [ ] Phase 4: historical data and training (agent, worktree `.claude/worktrees/li-ml`)
- [ ] Phase 5: win probability model (same agent)
- [ ] Phase 6: live integration (service, overlay, OBS)
- [ ] Phase 7: validation, Codex review, handoff

## Facts established

- Machine: Apple M1 Pro, 10 cores, 16 GB, macOS 26.6; 244 GB free. No system ffmpeg, OBS or
  tesseract: ffmpeg comes from `imageio-ffmpeg`, downloads from `yt-dlp`, both inside `.venv`.
- VODs: 233 registry series carry a public YouTube link on the official "Deadlock Night Shift"
  channel (1080p60 available). First inspected: `kSoLtekXbKk` (Shift #59 NA finals).
- The broadcast HUD shows the match ID bottom-right (`MATCH: 112691800`); that match is in the
  dashboard archive, so API payloads give aligned labels. API souls at 540 s were 36,866 /
  45,574; the frame at clock 9:32 shows 38k / 48k.
- Left of the top bar is amber (gold), right is sapphire (blue); teams swapped sides between
  game 1 and game 2 of the same series.

## Decisions

See `docs/decisions.md`.

## Running jobs

None yet.

## Resume

```sh
cd .claude/worktrees/live-intelligence/live-intelligence
uv sync
uv run pytest
```
