"""Adapting the ranked-trained model further to professional play (owner question 2026-12-19).

The shipped model (v5) learns from top-rank ranked games, then rescales its logit with one
Platt slope per tier fitted on the DLNS training split. Two richer adaptations, each fitted on
the DLNS training split only, are compared with v5 on the DLNS validation split:

- ``time_platt``: three non-negative slopes on the time weights (1 - v, v, 4 v (1 - v)), so
  early, mid and late game may convert a lead differently in pro play.
- ``refit``: every feature coefficient is refitted on DLNS games, pulled toward v5's
  calibrated coefficients by an L2 penalty of strength ``lambda``. ``lambda`` is chosen on the
  DLNS training split alone (fit on its first 70 % of series, scored on the last 30 %), then
  the model is refitted on the whole training split.

Both keep the model's guarantees: no intercept (swapping sides gives 1 - p) and
non-negative effects of every advantage feature.

Adoption rule, fixed before any result was seen (as for D32): a method is adopted only if
the 95 % bootstrap interval (1000 resamples of validation matches, paired) of its log loss
minus v5's is entirely below 0 at tiers 1 and 2, the tiers used live. The test split is
scored once, after the decision, and reported as exploratory.

    uv run python -m dlns_live.ml.pro_adapt --model models/v5 --out data/eval/pro_adapt.json
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from dlns_live.config import writable_path
from dlns_live.ml.model import (
    Bundle,
    TierModel,
    _fit_nonneg_logistic,
    _logistic_matrix,
    _monotone,
    _sigmoid,
)
from dlns_live.ml.train import calibrate, dlns_fit_cal, load_data

LAMBDAS = (1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0)
N_BOOT = 1000
LIVE_TIERS = (1, 2)


def _losses(y: np.ndarray, p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-12, 1 - 1e-12)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def _time_weights(tmin: np.ndarray) -> np.ndarray:
    v = np.clip(np.asarray(tmin, dtype=float), 0.0, 40.0) / 40.0
    return np.column_stack([1.0 - v, v, 4.0 * v * (1.0 - v)])


class TimePlatt:
    def __init__(self, model: TierModel) -> None:
        self.model = model
        self.a = np.array([model.cal_a] * 3)

    def _x(self, frame: pd.DataFrame) -> np.ndarray:
        d = self.model.derive_frame(frame)
        z = self.model.score(d)
        return z[:, None] * _time_weights(d["tmin"])

    def fit(self, frame: pd.DataFrame) -> TimePlatt:
        y = frame["label"].to_numpy(dtype=float)
        self.a = _fit_nonneg_logistic(self._x(frame), y, None, c=1e6)
        return self

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        return _sigmoid(self._x(frame) @ self.a)


class Refit:
    def __init__(self, model: TierModel, lam: float) -> None:
        assert model.kind == "logistic" and model.coef is not None and model.scale is not None
        self.model = model
        self.lam = lam
        self.prior = model.cal_a * model.coef  # v5's calibrated logit, in scaled columns
        self.beta = self.prior.copy()

    def _x(self, frame: pd.DataFrame) -> np.ndarray:
        m = self.model
        return _logistic_matrix(m.derive_frame(frame), m.tier, m.extras) / m.scale

    def fit(self, frame: pd.DataFrame) -> Refit:
        x = self._x(frame)
        sign = 2.0 * frame["label"].to_numpy(dtype=float) - 1.0
        n = len(sign)
        prior, lam = self.prior, self.lam
        mask = [k for k in _monotone(self.model.tier, self.model.extras) for _ in range(3)]

        def objective(beta: np.ndarray) -> tuple[float, np.ndarray]:
            margin = sign * (x @ beta)
            diff = beta - prior
            loss = float(np.logaddexp(0.0, -margin).sum() / n) + lam * float(diff @ diff)
            grad = -(x.T @ (sign * _sigmoid(-margin))) / n + 2.0 * lam * diff
            return loss, grad

        result = minimize(
            objective,
            prior.copy(),
            jac=True,
            method="L-BFGS-B",
            bounds=[(0.0, None) if keep else (None, None) for keep in mask],
            options={"maxiter": 5000, "ftol": 1e-12, "gtol": 1e-9},
        )
        self.beta = result.x
        return self

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        return _sigmoid(self._x(frame) @ self.beta)


def paired_ci(
    base: np.ndarray, new: np.ndarray, groups: np.ndarray, seed: int = 0
) -> dict[str, float]:
    """Mean log-loss difference (new - base) with a match-level bootstrap 95 % interval."""
    uniq, inv = np.unique(groups, return_inverse=True)
    d_sum = np.bincount(inv, weights=new - base)
    n_rows = np.bincount(inv)
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(N_BOOT):
        pick = rng.integers(0, len(uniq), len(uniq))
        draws.append(d_sum[pick].sum() / n_rows[pick].sum())
    lo, hi = np.quantile(draws, [0.025, 0.975])
    return {
        "diff": float((new - base).mean()),
        "lo": float(lo),
        "hi": float(hi),
        "base": float(base.mean()),
        "new": float(new.mean()),
    }


def inner_prior(model: TierModel, fit: pd.DataFrame) -> TierModel:
    """A copy of the ranked model recalibrated on the inner fit groups only, so the prior used
    while choosing lambda has seen none of the tuning labels (Codex week-40 r1 #5). The final
    refit keeps the calibration fitted on all DLNS training matches."""
    return calibrate(copy.copy(model), fit, side_prior=model.cal_b != 0.0)


def choose_lambda(model: TierModel, train: pd.DataFrame) -> tuple[float, dict[str, float]]:
    fit, tune = dlns_fit_cal(train)
    prior = inner_prior(model, fit)
    y = tune["label"].to_numpy(dtype=float)
    scores = {
        str(lam): float(_losses(y, Refit(prior, lam).fit(fit).predict(tune)).mean())
        for lam in LAMBDAS
    }
    best = min(LAMBDAS, key=lambda lam: scores[str(lam)])
    return best, scores


def run(model_dir: Path) -> dict:
    bundle = Bundle.load(model_dir)
    data = load_data("eternus", "_f3")
    split = data.dlns_split
    out: dict = {
        "model": str(model_dir),
        "rule": __doc__.split("Adoption rule")[1].split("\n\n")[0],
    }
    out["sizes"] = {
        name: int(getattr(split, name)["match_id"].nunique()) for name in ("train", "val", "test")
    }
    decision: dict[str, bool] = {}
    results: dict = {}
    for tier, model in sorted(bundle.tiers.items()):
        lam, lam_scores = choose_lambda(model, split.train)
        methods = {
            "time_platt": TimePlatt(model).fit(split.train),
            "refit": Refit(model, lam).fit(split.train),
        }
        tier_res: dict = {"lambda": lam, "lambda_scores": lam_scores}
        for part in ("val", "test"):
            frame = getattr(split, part)
            y = frame["label"].to_numpy(dtype=float)
            groups = frame["match_id"].to_numpy()
            base = _losses(y, model.predict_frame(frame))
            for name, method in methods.items():
                tier_res[f"{name}_{part}"] = paired_ci(
                    base, _losses(y, method.predict(frame)), groups
                )
        tier_res["time_platt_slopes"] = [float(a) for a in methods["time_platt"].a]
        tier_res["v5_slope"] = model.cal_a
        results[str(tier)] = tier_res
    for name in ("time_platt", "refit"):
        decision[name] = all(results[str(t)][f"{name}_val"]["hi"] < 0 for t in LIVE_TIERS)
    out["tiers"] = results
    out["adopt"] = decision
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", default="models/v5")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    res = run(Path(args.model))
    text = json.dumps(res, indent=1)
    print(text)
    if args.out:
        writable_path(Path(args.out)).write_text(text)


if __name__ == "__main__":
    main()
