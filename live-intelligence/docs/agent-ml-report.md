# Data + ML agent report

Branch `research/li-ml`, worktree `.claude/worktrees/li-ml`. Updated as work proceeds.

## Status

- [x] Polite API client + resumable high-rank downloader (`dlns_live.acquire`), offline tests
- [x] Feature construction, contract §2 (`dlns_live.ml.features`), both payload shapes
- [x] v0 model on the DLNS archive alone + inference interface, contract §3
- [ ] High-rank download finished, dataset built
- [ ] Retrain on high-rank data, ranked-to-pro evaluation, report

## Environment

```sh
cd live-intelligence && uv sync
export DLNS_LIVE_DATA=/Users/alejandroleon/code/deadlock-night-shift/.claude/worktrees/live-intelligence/live-intelligence/data
export DLNS_LIVE_MODELS=/Users/alejandroleon/code/deadlock-night-shift/.claude/worktrees/live-intelligence/live-intelligence/models
```

Without the two variables, data and models go to `data/` and `models/` in the project dir.

## v0 model (DLNS only)

`$DLNS_LIVE_MODELS/v0-dlns`, trained with
`uv run python -m dlns_live.ml.dataset dlns && uv run python -m dlns_live.ml.train --recipe dlns --name v0-dlns --seed 7`.
See the final section for metrics.
