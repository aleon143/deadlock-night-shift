# Win-probability model

Numbers here are copied from [reports/model-eval.md](reports/model-eval.md), which is generated
by `scripts/ml_report.py`; that report has the full tables, intervals and plots. DLNS match
data originates from the dlns-stats community project.

**All test-split results are exploratory.** No test game was used to fit, tune or calibrate,
but the design was revised three times after test numbers had been seen (selection rule, then
the monotone time weights and mid-boss timing after a code review). See report §3.

## What ships

`models/v2` (also reachable as `models/current`), `model_version = v2+12c9a09e-3e89792b`
(name + first 8 hex digits of the DLNS and Eternus dataset content hashes). `v1` is
superseded and is rejected by the loader (manifest schema 1).

- **Recipe `highrank-dlnscal`:** fitted on 13,664 ranked matches with a lobby average badge of
  Eternus (2026-09-21 to 2026-11-03), hyper-parameters tuned on 2,928 later ranked matches,
  then **recalibrated for professional play** with one Platt slope per tier fitted on the 341
  matches of the DLNS training split.
- **Three tier models plus a prior**, as in contract §2: tier 1 = clock + team souls; tier 2
  adds kills, kills in the last 180 s, players alive, souls gained per 180 s; tier 3 adds
  guardians, walkers, base objectives and mid boss. Tier 0 (clock only) returns 0.5.
  Inference uses the highest tier whose inputs are all present and says which one.
- **The live engine currently supplies `<side>_mid_boss = None`, so tier 3 is never reached
  live**: the broadcast model in practice is tier 2 (or tier 1 when kills or alive counts are
  missing). Tier 3 numbers describe the model on API data only.
- **Every tier is an L2 logistic regression without intercept** on "advantage" features (log
  soul ratio, soul difference, kill difference, alive difference, objective differences).
  Each is multiplied by three non-negative time weights (`1 - v`, `v`, `4v(1 - v)` with
  `v = min(minutes, 40) / 40`) and the coefficients are fitted under a non-negativity
  constraint. Two properties hold by construction, at any game time and any soul totals:
  swapping the sides turns `p` into `1 - p`, and improving any advantage (more souls, more
  kills, more players alive, more enemy structures down) never lowers the win probability.
  The earlier quadratic time terms did not guarantee this: at 60 minutes, 360k / 400k / 440k
  amber souls against 400k gave 74 % / 50 % / 22.5 % at tier 2 in `v1`; `v2` gives 10.0 % /
  50 % / 89.3 %. Time weights are frozen after minute 40 because data is sparse beyond it
  (166 Eternus test rows at minute 40, 26 at minute 45).
- Stored as JSON coefficients (no pickle). The loader validates the manifest (schema, model
  kinds, contiguous tiers, feature order, coefficient dimensions, finite positive scales,
  calibration, files inside the bundle) and raises `BundleError` otherwise. Median latency
  0.02-0.05 ms per call (limit: 5 ms).

## Evidence (DLNS test split: 102 pro matches, 817 rows; exploratory)

| Model | Fitted on | log loss [95 %] | Brier | ECE | AUC |
|---|---|---|---|---|---|
| constant 50 % | nothing | 0.693 | 0.250 | | 0.500 |
| logistic(time, soul difference) | 341 DLNS matches | 0.509 [0.469, 0.554] | 0.172 | 0.078 | 0.832 |
| `dlns`, tier 1 | 206 DLNS matches, calibrated on 135 | 0.498 [0.446, 0.558] | 0.166 | 0.039 | 0.837 |
| `dlns`, tier 3 | same | 0.507 [0.452, 0.567] | 0.170 | 0.031 | 0.826 |
| `highrank`, tier 3 | 13,664 ranked, no pro game | 0.507 [0.470, 0.546] | 0.169 | 0.071 | 0.839 |
| `mixed`, tier 3 | 13,664 ranked + 206 DLNS, calibrated on 135 | 0.495 [0.445, 0.555] | 0.166 | 0.033 | 0.836 |
| **shipped** `highrank-dlnscal`, tier 1 | 13,664 ranked, Platt on 341 DLNS | 0.493 [0.443, 0.551] | 0.165 | 0.042 | 0.838 |
| **shipped**, tier 2 | same | 0.495 [0.444, 0.553] | 0.166 | 0.041 | 0.836 |
| **shipped**, tier 3 | same | 0.494 [0.439, 0.556] | 0.165 | 0.035 | 0.839 |

What this does and does not establish:

- **Selection.** The recipe was chosen automatically by mean DLNS validation log loss over
  tiers 1-3: `highrank-dlnscal` 0.4848, `mixed` 0.4899, `dlns` 0.4975, `highrank` 0.5068.
- **Against DLNS-only training** (which had 206 + 135 matches, not the whole archive): paired
  test differences are -0.005 [-0.012, +0.002] at tier 1 and -0.013 [-0.027, +0.001] at
  tier 3. Both intervals include zero: the shipped recipe is not shown to be better, and no
  claim is made about a DLNS-only model trained on all pro games.
- **Against the soul-difference baseline:** intervals overlap; the gain is small and unproven
  at this sample size.
- **Upper tiers** do not measurably help on pro games (0.493 / 0.495 / 0.494).
- **Ranked transfers in ranking, not in confidence.** The ranked-only recipe reaches AUC
  0.839 on DLNS test without seeing a pro game but is under-confident there (ECE 0.071); the
  Platt slopes fitted on DLNS train are 1.29 / 1.32 / 1.43. After recalibration ECE is
  0.042 / 0.041 / 0.035.
- **On ranked games** (Eternus test split, 2,929 matches) the ranked-only recipe `highrank`
  scores log loss 0.575 [0.566, 0.583], ECE 0.012 at tier 3. The **shipped** recalibrated
  model scores 0.596 [0.582, 0.609], ECE 0.065 there: it is calibrated for pro play and is
  over-confident on ranked games by design.
- **Logistic or LightGBM.** A monotone, mirrored LightGBM was fitted for every tier and
  recipe and was never better than the logistic model by the required 0.002 on the selection
  split.
- **Neural network.** Not tried: two families already tie within noise and 102 pro test
  matches could not show the gain.
- **Side advantage.** Amber won 51.2 % of 13,664 ranked training matches (p = 0.007) and
  56.0 % of 341 DLNS training matches (p = 0.026). The rule (p < 0.01 in the calibration
  data) is not met for DLNS, so no side prior is used.
- **Rank criterion.** The training set is lobby-average Eternus (see `data.md`). The choice
  was made before any model existed, because it is the API's own filter. An exploratory
  comparison afterwards (ranked-only and recalibrated recipes refitted on the 6,089
  training-window matches with twelve Eternus players) shows no measurable difference: DLNS
  test tier 3 0.493 [0.440, 0.554] against 0.494 [0.439, 0.556] for the recalibrated recipes,
  Eternus test tier 3 0.575 against 0.575 for the ranked-only recipes. That is a test-split
  observation, not the reason for the criterion.

## Calibration, honestly

- DLNS test reliability (shipped, tier 3): predicted 0.03 -> observed 0.06 (100 rows),
  0.15 -> 0.21, 0.45 -> 0.40, 0.85 -> 0.91, 0.96 -> 0.97 (92 rows). Bins hold 46-114 rows
  from 102 matches, so each observed rate carries roughly +-0.08.
- Early game is close to a coin flip; the by-minute table is in the report.
- A large early lead is rarer and more decisive in pro play than intuition suggests. Example
  from footage: `game_time_s=613, amber_souls=42000, sapphire_souls=52000` gives
  `p_amber = 0.110` at tier 1 (`v0-dlns`: 0.085). Empirically, in DLNS games at the 9 and 12
  minute snapshots with a soul ratio of 1.19-1.29, the trailing side won 9 of 97 rows (9.3 %,
  +-5.8, 82 matches); in the held-out DLNS validation + test games with a ratio of 1.15-1.33
  it won 7.3 % (82 rows, 62 matches, +-5.6). In ranked Eternus games the same situation is
  won 19-21 % of the time.

## Simulated broadcast noise (shipped model, DLNS test, log loss)

| Input | tier 3 | tier 2 | tier 1 |
|---|---|---|---|
| clean | 0.494 | 0.495 | 0.493 |
| souls rounded to 1k | 0.494 | 0.496 | 0.494 |
| every soul reading +-5 % | 0.514 | 0.522 | 0.522 |

Simulated on API data, not measured on footage; kill and alive perturbations are in the report.

## Reproduce

```sh
cd live-intelligence && uv sync
uv run python -m dlns_live.acquire.highrank download --stratum eternus --days 120 --max-matches 20000
uv run python -m dlns_live.ml.dataset dlns
uv run python -m dlns_live.ml.dataset highrank --stratum eternus
uv run python scripts/ml_report.py --name v2            # all recipes, report, saves models/v2
uv run python -m dlns_live.ml.train --recipe highrank-dlnscal --name v2 --seed 7   # one recipe
uv run python -m dlns_live.ml.train --recipe dlns --name v0-dlns --seed 7          # DLNS only
```

Seeds are fixed (7); LightGBM runs in deterministic mode; the logistic fits are deterministic.

## Limits

- 102 pro test matches, looked at under three designs: exploratory, wide intervals.
- Most ranked training games are later than the DLNS test games. The strictly chronological
  variant (report §4: ranked games before 2026-11-05, tested on the 43 DLNS matches after it)
  gives 0.501 [0.402, 0.619] at tier 3 for this recipe.
- Trained on snapshot times only (3, 6, 9, 12, 15, 20, ... minutes); in between, the model
  interpolates through its smooth time weights. Not validated at arbitrary times.
- Mid-boss claims are credited 10 s after the API kill time (the claimant is not observable
  earlier); the API has no claim timestamp, so the true delay per claim is unknown.
- No hero, draft, item or team-strength features: the contract has none.
- `<side>_base_lost` counts base guardians and shrines only (not the Patron), per the contract.
