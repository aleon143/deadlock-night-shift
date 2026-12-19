# Data + ML agent report

Branch `research/li-ml`, worktree `.claude/worktrees/li-ml`. Final state, 2026-12-19.

## Status

- [x] Polite API client + resumable high-rank downloader (`dlns_live.acquire`), offline tests
- [x] Feature construction, contract §2 (`dlns_live.ml.features`), both payload shapes
- [x] v0 model on the DLNS archive alone (`models/v0-dlns`)
- [x] High-rank download: 20,003 lobby-average-Eternus ranked matches (finished, cap reached)
- [x] v1 model, ranked-to-pro evaluation, report, docs
- No background job is running.

## Where things are

| Thing | Location |
|---|---|
| Model to load | `.claude/worktrees/live-intelligence/live-intelligence/models/current` (symlink to `v1`), `model_version = v1+0aad8176-0d42dd0d` |
| DLNS-only model | `.../models/v0-dlns` |
| Raw high-rank data + manifest | `.../data/api_highrank/eternus/` (624 MB) |
| Snapshot datasets + manifests | `.../data/datasets/` |
| Evaluation report | `docs/reports/model-eval.md` (+ `.json`, 4 PNG) |
| Model and data docs | `docs/model.md`, `docs/data.md` |

## Environment and commands

```sh
cd live-intelligence && uv sync
export DLNS_LIVE_DATA=/Users/alejandroleon/code/deadlock-night-shift/.claude/worktrees/live-intelligence/live-intelligence/data
export DLNS_LIVE_MODELS=/Users/alejandroleon/code/deadlock-night-shift/.claude/worktrees/live-intelligence/live-intelligence/models
# resume / extend the download (idempotent; finished days are skipped)
uv run python -m dlns_live.acquire.highrank download --stratum eternus --days 120 --max-matches 20000
uv run python -m dlns_live.ml.dataset dlns
uv run python -m dlns_live.ml.dataset highrank --stratum eternus
uv run python scripts/ml_report.py --name v1     # about 10 minutes
uv run ruff check . && uv run ruff format --check . && uv run pytest
```

Without the two variables, data and models go to `data/` and `models/` in the project dir.
No new dependency was added.

## Headline numbers (from `docs/reports/model-eval.md`)

- Shipped recipe `highrank-dlnscal`: fit on 13,664 Eternus-average ranked matches, Platt slope
  per tier from 341 DLNS training matches.
- DLNS test split (102 pro matches, 817 rows): tier 1 log loss 0.493 [0.443, 0.550], Brier
  0.165, ECE 0.044, AUC 0.838; tier 3 log loss 0.489 [0.433, 0.553], Brier 0.163, ECE 0.038,
  AUC 0.842. Baseline logistic(time, soul difference): 0.509 [0.469, 0.554]. Constant: 0.693.
- Eternus test split (2,929 matches), ranked-only model: tier 3 log loss 0.574 [0.565, 0.583],
  ECE 0.011, AUC 0.755.
- Latency: median 0.02-0.04 ms per call.

## Decisions

1. Eligibility = ranked, normal mode, lobby `average_badge >= 110` (Eternus), verified
   client-side per payload; unknown badge means rejected. Only 36 % of these lobbies have
   twelve Eternus players; the report compares training on that strict subset.
2. Bulk endpoint, 50 matches per request, 3 s apart, one UTC day at a time.
3. No secondary (Ascendant) stratum downloaded: Eternus reached the 20,000 cap.
4. Matches with a leaver (2.4 %) dropped from ranked training and evaluation.
5. DLNS `eligible_no_sides` games are used (the model is side-based).
6. Antisymmetric models, no side prior unless p < 0.01 in the calibration data.
7. DLNS validation is used only to choose between recipes; DLNS-based recipes calibrate on
   the last 30 % of DLNS train. This replaced a biased first rule (report §3).
8. Logistic preferred unless LightGBM gains more than 0.002 log loss.

## Proposed contract changes (not applied; `contracts.md` is the lead's)

- §3: say what `predict` returns when `game_time_s` is missing. Implemented: the prior with
  `tier = -1`.
- §3: `predict(features, max_tier=None)` has an optional cap, used by the evaluation.
- §2: `<side>_souls_180s` at the first snapshot equals the souls gained since 0:00; a live
  engine with less than 180 s of history should scale its gain to 180 s the same way.
- §2: `<side>_alive` counts distinct dead players (death intervals of one player can overlap
  in the payload).

## Not done / open

- No model was validated on broadcast footage; noise robustness is simulated on API data.
- Whether the on-screen team souls equal the API's summed `net_worth` is unchecked.
- No GRU or other sequence model; no hero/draft/team-strength features.
- No Codex review of this branch.
- No evaluation between snapshot times (the API has none).
- The strictly chronological ranked-to-pro test has only 43 pro matches.
- The download used about 50,000 of the 65,000 hourly budget units; slow down
  (`--min-interval`) before fetching more than this in one hour.
