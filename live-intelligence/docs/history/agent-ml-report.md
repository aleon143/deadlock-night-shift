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
| Model to load | `.claude/worktrees/live-intelligence/live-intelligence/models/current` (symlink to `v2`; `v1` is superseded and rejected by the loader), `model_version = v2+12c9a09e-3e89792b` |
| DLNS-only model | `.../models/v0-dlns` |
| Raw high-rank data + manifest | `.../data/api_highrank/eternus/` (21 MB, allowlisted fields only) |
| Snapshot datasets + manifests | `.../data/datasets/` |
| Evaluation report | `docs/reports/model-eval.md` (+ `.json`, 4 PNG) |
| Model and data docs | `docs/how-it-works/model.md`, `docs/how-it-works/data.md` |

## Environment and commands

```sh
cd live-intelligence && uv sync
export DLNS_LIVE_DATA=/Users/alejandroleon/code/deadlock-night-shift/.claude/worktrees/live-intelligence/live-intelligence/data
export DLNS_LIVE_MODELS=/Users/alejandroleon/code/deadlock-night-shift/.claude/worktrees/live-intelligence/live-intelligence/models
# resume / extend the download (idempotent; finished days are skipped)
uv run python -m dlns_live.acquire.highrank download --stratum eternus --days 120 --max-matches 20000
uv run python -m dlns_live.ml.dataset dlns
uv run python -m dlns_live.ml.dataset highrank --stratum eternus
uv run python scripts/ml_report.py --name v2     # about 10 minutes
uv run ruff check . && uv run ruff format --check . && uv run pytest
```

Without the two variables, data and models go to `data/` and `models/` in the project dir.
No new dependency was added.

## Headline numbers (from `docs/reports/model-eval.md`, v2; test results are exploratory)

- Shipped recipe `highrank-dlnscal`: fit on 13,664 Eternus-average ranked matches, Platt slope
  per tier from 341 DLNS training matches; monotone time weights.
- DLNS test split (102 pro matches, 817 rows): tier 1 log loss 0.493 [0.443, 0.551], Brier
  0.165, ECE 0.042, AUC 0.838; tier 2 0.495 [0.444, 0.553]; tier 3 0.494 [0.439, 0.556],
  Brier 0.165, ECE 0.035, AUC 0.839. Baseline logistic(time, soul difference): 0.509
  [0.469, 0.554]. Constant: 0.693.
- Eternus test split (2,929 matches), tier 3: ranked-only recipe 0.575 [0.566, 0.583], ECE
  0.012; the shipped recalibrated model 0.596 [0.582, 0.609], ECE 0.065.
- Latency: median 0.02-0.05 ms per call.

## Codex review r1 (model/serve), findings owned here

| # | Verdict | What was done |
|---|---|---|
| 2 (P1) | confirmed (reproduced 74 % / 50 % / 22.5 %) | Time weights are now non-negative, capped at minute 40, coefficients constrained >= 0; retrained as v2 (10.0 % / 50 % / 89.3 %). Tests at 20-75 minutes with 300k-500k souls, all tiers. |
| 4 (P1) | confirmed | Mid-boss claim credited only when `destroyed_time_s + 10 <= t`; test for kill at t, t-9, t-10, both payload shapes. model.md states that live supplies `mid_boss = None`, so tier 3 is not reached live. |
| 5 (P2) | confirmed | Allowlist projection before both disk writes; existing corpus scrubbed in place (624 MB -> 21 MB, no `account_id` left), hashes and manifest regenerated; tests with injected name, country, account fields. Scratch probe files deleted. |
| 13 (P2) | confirmed | Page size is part of the cache file name; a returned id equal to the cursor advances; a full page with no id raises. Two regression tests. |
| 14 (P2) | confirmed | Client-wide not-before deadline survives exhausted retries; HTTP-date `Retry-After` parsed. Two tests. |
| 15 (P2) | confirmed | `Bundle.load` validates schema, kinds, contiguous tiers, feature order, dimensions, finite/positive values, prior, files inside the bundle; `BundleError`; 14 malformed-manifest cases. Manifest schema is now `/2`. |
| 16 (P2) | confirmed | Report and model.md call test results exploratory, give comparator sizes (206 + 135), and name the recipe behind every number. |
| 17 (P2) | confirmed | Missing `death_details` / `objectives` / `mid_boss` raise `PayloadError` (no rows); empty lists stay valid. All 548 DLNS payloads have the collections. |
| 18 (P2) | confirmed for the ML rows | `label_source = "api"` on every dataset row; `evaluate_frame` refuses missing or mixed sources. The glyph and minimap evaluators named in the finding are not mine and were not changed. |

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
