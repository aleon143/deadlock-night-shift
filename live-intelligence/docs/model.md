# Win-probability model

Numbers here are copied from [reports/model-eval.md](reports/model-eval.md), which is generated
by `scripts/ml_report.py`; that report has the full tables, intervals and plots. DLNS match
data originates from the dlns-stats community project.

## What ships

`models/v1` (also reachable as `models/current`), `model_version = v1+0aad8176-0d42dd0d`
(name + first 8 hex digits of the DLNS and Eternus dataset content hashes).

- **Recipe `highrank-dlnscal`:** fitted on 13,664 ranked matches with a lobby average badge of
  Eternus (106,422 snapshot rows, 2026-09-21 to 2026-11-03), hyper-parameters tuned on 2,928
  later ranked matches, then **recalibrated for professional play** with one Platt slope per
  tier fitted on the 341 matches of the DLNS training split. No DLNS validation or test game,
  and no ranked test game, was used to fit, tune or calibrate it.
- **Three tier models plus a prior**, as in contract §2: tier 1 = clock + team souls; tier 2
  adds kills, kills in the last 180 s, players alive, souls gained per 180 s; tier 3 adds
  guardians, walkers, base objectives and mid boss. Tier 0 (clock only) returns 0.5.
  Inference uses the highest tier whose inputs are all present and says which one.
- **Every tier is an L2 logistic regression without intercept** on "advantage" features (log
  soul ratio, soul difference, kill difference, alive difference, objective differences), each
  also multiplied by `u` and `u^2` with `u = minutes / 30`, so the weight of a lead changes
  with game time. Advantage features change sign when the sides are swapped, so the model is
  exactly antisymmetric: `p(amber | x) = 1 - p(amber | mirrored x)`.
- Stored as JSON coefficients (no pickle). Median latency 0.02-0.04 ms per call (limit: 5 ms).

## Why this one

| Question | Evidence (DLNS test split: 102 pro matches, 817 rows) |
|---|---|
| Better than the baselines? | Constant 50 %: log loss 0.693. Logistic on (time, soul difference) trained on DLNS: 0.509 [0.469, 0.554]. Shipped tier 1: 0.493 [0.443, 0.550], tier 3: 0.489 [0.433, 0.553]. The intervals overlap the soul-difference baseline: the gain over it is small and not proven at this sample size. |
| Ranked data or pro data? | Ranked-fit + DLNS-recalibrated has the lowest DLNS validation log loss (mean over tiers 0.4835, vs 0.4892 mixed, 0.4962 DLNS-only, 0.5044 ranked-only) and the lowest test log loss; paired test differences against DLNS-only are -0.005 [-0.012, +0.002] (tier 1) and -0.014 [-0.028, +0.000] (tier 3). So: at least as good as training on 500 pro games, not proven better. |
| Does ranked transfer to pro? | Ranking transfers (AUC 0.842 on DLNS test with zero pro games seen), confidence does not: pro games are more decided by a lead than ranked games, so the ranked-only model is under-confident on pro games (ECE 0.068) and the fitted Platt slopes are 1.29 / 1.32 / 1.43 for tiers 1-3. After recalibration ECE is 0.044 / 0.036 / 0.038. |
| Logistic or LightGBM? | Monotone, mirrored LightGBM was fitted for every tier and recipe; it never beat the logistic model by the required 0.002 log loss on the selection split for the shipped recipe (differences 0.0006-0.0015 in favour of logistic). Logistic is also smooth between the 3-5 minute snapshot times, which a tree model is not. |
| Neural network? | Not tried. Two model families already tie within noise, there are at most 12 snapshots per match, and 102 pro test matches cannot show a gain of the size a GRU could plausibly add. |
| Side advantage? | Amber won 51.2 % of 13,664 ranked training matches (p = 0.007) and 56.0 % of 341 DLNS training matches (p = 0.026). The side-prior rule (p < 0.01 in the calibration data) is not met for DLNS, so no side prior is used. |
| Do the upper tiers help? | Slightly and not significantly on pro games (0.493 -> 0.490 -> 0.489). On ranked test games tier 3 helps after minute 25. Falling back to tier 1 costs little. |

The ranked games here are lobby-average Eternus (see `data.md` for exactly what that admits).
Training only on the 6,089 training-window matches in which all twelve players are Eternus
gives the same result within noise (DLNS test tier 3: 0.490 [0.437, 0.551] against 0.489
[0.433, 0.553]; Eternus test tier 3: 0.575 against 0.574), so the wider set was kept.

## Calibration, honestly

- Calibrated for **professional** games. On ranked games the shipped model is over-confident
  by design (ECE 0.053-0.065 on the Eternus test split); use the `highrank` recipe for ranked.
- DLNS test reliability (tier 3): predicted 0.04 -> observed 0.07 (104 rows), 0.16 -> 0.22,
  0.45 -> 0.42, 0.85 -> 0.93, 0.97 -> 0.97 (93 rows). Bins hold 54-118 rows from 102 matches,
  so each observed rate carries roughly +-0.08.
- Early game is close to a coin flip: DLNS test log loss 0.664 at minute 3, 0.631 at minute
  6, 0.515 at minute 12, 0.376 at minute 20.
- A large early lead is rarer and more decisive in pro play than intuition suggests. Example
  from footage: `game_time_s=613, amber_souls=42000, sapphire_souls=52000` gives
  `p_amber = 0.111` at tier 1 (v0-dlns gave 0.092; the ranked-scale score before
  recalibration is 0.166). Empirically, in DLNS games at the 9 and 12 minute snapshots with a
  soul ratio of 1.19-1.29, the trailing side won 9 of 97 rows (9.3 %, +-5.8, 82 matches); in
  the held-out DLNS validation + test games with a ratio of 1.15-1.33 it won 7.3 % (82 rows,
  62 matches, +-5.6). In ranked Eternus games the same situation is won 19-21 % of the time.
  A 10k deficit at ten minutes is a 24 % ratio, which only about 10 % of snapshots reach.

## Simulated broadcast noise (DLNS test, log loss; clean tier 3 = 0.489)

| Input | tier 3 | tier 2 | tier 1 |
|---|---|---|---|
| clean | 0.489 | 0.490 | 0.493 |
| souls rounded to 1k | 0.490 | 0.490 | 0.493 |
| every soul reading +-5 % | 0.510 | 0.514 | 0.522 |
| kill counts +-1 | 0.489 | 0.490 | n/a |
| alive unknown (assume 6) | 0.487 | 0.489 | n/a |

Simulated on API data, not measured on footage. Rounding to thousands is harmless; a 5 % OCR
error on souls costs about 0.02-0.03 log loss.

## Reproduce

```sh
cd live-intelligence && uv sync
uv run python -m dlns_live.acquire.highrank download --stratum eternus --days 120 --max-matches 20000
uv run python -m dlns_live.ml.dataset dlns
uv run python -m dlns_live.ml.dataset highrank --stratum eternus
uv run python scripts/ml_report.py --name v1            # all recipes, report, saves models/v1
uv run python -m dlns_live.ml.train --recipe highrank-dlnscal --name v1 --seed 7   # one recipe
uv run python -m dlns_live.ml.train --recipe dlns --name v0-dlns --seed 7          # DLNS only
```

Seeds are fixed (7); LightGBM runs in deterministic mode; the logistic fits are deterministic.

## Limits

- 102 pro test matches. Every DLNS interval is wide; differences between recipes are mostly
  inside the noise.
- The first selection rule was biased and was replaced after test numbers had been seen
  (report §3). The shipped recipe has the best validation score under the corrected rule, but
  the test table is not a blind estimate.
- Most ranked training games are later than the DLNS test games. The strictly chronological
  variant (report §4: ranked games before 2026-11-05, tested on the 43 DLNS matches after it)
  gives 0.493 [0.392, 0.613] at tier 3 for this recipe.
- Trained on snapshot times only (3, 6, 9, 12, 15, 20, ... minutes); in between, the model
  interpolates through its smooth time terms. Not validated at arbitrary times.
- No hero, draft, item or team-strength features: the contract has none.
- `<side>_base_lost` counts base guardians and shrines only (not the Patron), per the contract.
