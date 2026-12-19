"""Tiered win-probability models: derived features, fitting, persistence, prediction.

Every tier model is **antisymmetric by construction**: swapping amber and sapphire in the
input turns ``p`` into ``1 - p`` (before the optional side-prior intercept). This is done with
"advantage" features that change sign under a swap, plus symmetric context features (time,
totals). The logistic model has no intercept; the LightGBM model is trained on original and
mirrored rows and scored as ``(f(x) - f(mirror(x))) / 2``.

Persistence is plain JSON (logistic coefficients, calibration, metadata) and LightGBM's text
format: no pickles, so loading is safe and deterministic.
"""

from __future__ import annotations

import inspect
import json
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.linear_model import LogisticRegression

from dlns_live.ml.features import MAX_TIER, tier_feature_keys

Getter = Callable[[str], Any]
MANIFEST_SCHEMA = "dlns-live/model-manifest/2"  # 2: monotone time basis (r1 finding 2)


class BundleError(ValueError):
    """A model directory is missing, malformed or incompatible with this code."""


ANTI_BY_TIER: dict[int, tuple[str, ...]] = {
    1: ("soul_lr", "soul_diff_k"),
    2: ("kill_diff", "kill180_diff", "alive_diff", "souls180_diff_k"),
    3: ("guardian_adv", "walker_adv", "base_adv", "mid_boss_diff"),
}
SYM_BY_TIER: dict[int, tuple[str, ...]] = {
    1: ("tmin", "soul_total_k"),
    2: ("kill_total",),
    3: ("objectives_lost_total", "mid_boss_total"),
}


def anti_names(tier: int) -> tuple[str, ...]:
    return tuple(n for t in range(1, tier + 1) for n in ANTI_BY_TIER[t])


def sym_names(tier: int) -> tuple[str, ...]:
    return tuple(n for t in range(1, tier + 1) for n in SYM_BY_TIER[t])


def derive(get: Getter, tier: int) -> dict[str, Any]:
    """Derived features for ``tier`` (>= 1). ``get(key)`` returns a float or a numpy array.

    The same code path serves training (arrays) and inference (floats), so they cannot drift.
    """
    a_souls, s_souls = get("amber_souls"), get("sapphire_souls")
    out: dict[str, Any] = {
        "soul_lr": np.log(np.maximum(a_souls, 1.0) / np.maximum(s_souls, 1.0)),
        "soul_diff_k": (a_souls - s_souls) / 1000.0,
        "tmin": get("game_time_s") / 60.0,
        "soul_total_k": (a_souls + s_souls) / 1000.0,
    }
    if tier >= 2:
        out["kill_diff"] = get("amber_kills") - get("sapphire_kills")
        out["kill180_diff"] = get("amber_kills_180s") - get("sapphire_kills_180s")
        out["alive_diff"] = get("amber_alive") - get("sapphire_alive")
        out["souls180_diff_k"] = (get("amber_souls_180s") - get("sapphire_souls_180s")) / 1000.0
        out["kill_total"] = get("amber_kills") + get("sapphire_kills")
    if tier >= 3:
        total = 0.0
        for key, name in (
            ("guardians_lost", "guardian_adv"),
            ("walkers_lost", "walker_adv"),
            ("base_lost", "base_adv"),
        ):
            amber, sapphire = get(f"amber_{key}"), get(f"sapphire_{key}")
            out[name] = sapphire - amber  # the opponent losing structures is an amber advantage
            total = total + amber + sapphire
        out["objectives_lost_total"] = total
        out["mid_boss_diff"] = get("amber_mid_boss") - get("sapphire_mid_boss")
        out["mid_boss_total"] = get("amber_mid_boss") + get("sapphire_mid_boss")
    return out


def frame_getter(frame: pd.DataFrame) -> Getter:
    return lambda key: frame[key].to_numpy(dtype=float)


def _sigmoid(z: Any) -> Any:
    return 1.0 / (1.0 + np.exp(-z))


TIME_CAP_MIN = 40.0  # beyond this the time weighting is frozen (data is sparse after 40 min)


def _logistic_matrix(derived: Mapping[str, Any], tier: int) -> np.ndarray:
    """Antisymmetric design: each advantage feature times three non-negative time weights.

    With ``v = min(minutes, TIME_CAP_MIN) / TIME_CAP_MIN`` in ``[0, 1]`` the weights are
    ``1 - v`` (early), ``v`` (late) and ``4 v (1 - v)`` (mid-game bump). They are never
    negative, and the coefficients are fitted with a non-negativity constraint, so the effect
    of every advantage feature is >= 0 at every game time: more souls can never lower the win
    probability, however long the game runs.
    """
    v = np.clip(np.asarray(derived["tmin"], dtype=float), 0.0, TIME_CAP_MIN) / TIME_CAP_MIN
    columns = []
    for name in anti_names(tier):
        base = np.asarray(derived[name], dtype=float)
        columns.extend((base * (1.0 - v), base * v, base * 4.0 * v * (1.0 - v)))
    return np.column_stack(columns)


def _lgbm_matrix(derived: Mapping[str, Any], tier: int, mirror: bool = False) -> np.ndarray:
    sign = -1.0 if mirror else 1.0
    columns = [sign * np.asarray(derived[n], dtype=float) for n in anti_names(tier)]
    columns += [np.asarray(derived[n], dtype=float) for n in sym_names(tier)]
    return np.column_stack(np.broadcast_arrays(*columns))


@dataclass
class TierModel:
    """One fitted model for one tier. ``score`` returns an antisymmetric logit."""

    tier: int
    kind: str  # "logistic" or "lgbm"
    coef: np.ndarray | None = None  # logistic: coefficients on scaled columns
    scale: np.ndarray | None = None
    booster: lgb.Booster | None = None
    cal_a: float = 1.0  # Platt slope
    cal_b: float = 0.0  # Platt intercept = side prior in logit units (0 when not significant)
    info: dict[str, Any] = field(default_factory=dict)

    def score(self, derived: Mapping[str, Any]) -> np.ndarray:
        if self.kind == "logistic":
            assert self.coef is not None and self.scale is not None
            return (_logistic_matrix(derived, self.tier) / self.scale) @ self.coef
        assert self.booster is not None
        plain = self.booster.predict(_lgbm_matrix(derived, self.tier), raw_score=True)
        mirrored = self.booster.predict(_lgbm_matrix(derived, self.tier, True), raw_score=True)
        return (np.asarray(plain) - np.asarray(mirrored)) / 2.0

    def predict(self, derived: Mapping[str, Any]) -> np.ndarray:
        return _sigmoid(self.cal_a * self.score(derived) + self.cal_b)

    def predict_frame(self, frame: pd.DataFrame) -> np.ndarray:
        return self.predict(derive(frame_getter(frame), self.tier))


# -- fitting ------------------------------------------------------------------------------


def _log_loss(y: np.ndarray, p: np.ndarray) -> float:
    p = np.clip(p, 1e-12, 1 - 1e-12)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def _weights(frame: pd.DataFrame) -> np.ndarray | None:
    """Optional per-row sample weights (column ``weight``), used when mixing data sources."""
    return frame["weight"].to_numpy(dtype=float) if "weight" in frame.columns else None


def _logreg(c: float, fit_intercept: bool) -> LogisticRegression:
    """L2 logistic regression with inverse strength ``c`` (scikit-learn renamed ``C`` to
    ``alpha = 1 / C`` in 1.10)."""
    common: dict[str, Any] = {"fit_intercept": fit_intercept, "max_iter": 5000, "tol": 1e-9}
    if "alpha" in inspect.signature(LogisticRegression).parameters:
        return LogisticRegression(alpha=1.0 / c, **common)
    return LogisticRegression(C=c, **common)


def _fit_nonneg_logistic(
    x: np.ndarray, y: np.ndarray, weights: np.ndarray | None, c: float
) -> np.ndarray:
    """L2 logistic regression without intercept and with coefficients >= 0 (L-BFGS-B)."""
    w = np.ones(len(y)) if weights is None else weights
    w = w / w.sum()
    sign = 2.0 * y - 1.0
    penalty = 1.0 / (2.0 * c * len(y))

    def objective(beta: np.ndarray) -> tuple[float, np.ndarray]:
        margin = sign * (x @ beta)
        loss = float(w @ np.logaddexp(0.0, -margin)) + penalty * float(beta @ beta)
        grad = -(x.T @ (w * sign * _sigmoid(-margin))) + 2.0 * penalty * beta
        return loss, grad

    result = minimize(
        objective,
        np.zeros(x.shape[1]),
        jac=True,
        method="L-BFGS-B",
        bounds=[(0.0, None)] * x.shape[1],
        options={"maxiter": 5000, "ftol": 1e-12, "gtol": 1e-9},
    )
    return np.maximum(result.x, 0.0)


def fit_logistic(train: pd.DataFrame, val: pd.DataFrame, tier: int) -> TierModel:
    """Monotone L2 logistic regression without intercept; ``C`` chosen on validation log loss."""
    x_train = _logistic_matrix(derive(frame_getter(train), tier), tier)
    x_val = _logistic_matrix(derive(frame_getter(val), tier), tier)
    y_train, y_val = train["label"].to_numpy(dtype=float), val["label"].to_numpy()
    scale = x_train.std(axis=0)
    scale[scale == 0] = 1.0
    best: tuple[float, float, np.ndarray] | None = None
    for c in (0.01, 0.1, 1.0, 10.0, 100.0):
        coef = _fit_nonneg_logistic(x_train / scale, y_train, _weights(train), c)
        loss = _log_loss(y_val, _sigmoid((x_val / scale) @ coef))
        if best is None or loss < best[0]:
            best = (loss, c, coef)
    assert best is not None
    return TierModel(
        tier,
        "logistic",
        coef=best[2],
        scale=scale,
        info={"C": best[1], "val_log_loss_raw": best[0], "time_cap_min": TIME_CAP_MIN},
    )


LGBM_PARAMS: dict[str, Any] = {
    "objective": "binary",
    "learning_rate": 0.05,
    "num_leaves": 15,
    "feature_fraction": 0.9,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "lambda_l2": 10.0,
    "verbosity": -1,
    "deterministic": True,
    "force_row_wise": True,
    "num_threads": 4,
}


def fit_lgbm(train: pd.DataFrame, val: pd.DataFrame, tier: int, seed: int) -> TierModel:
    """LightGBM on original + mirrored rows, monotone in every advantage feature."""
    d_train, d_val = derive(frame_getter(train), tier), derive(frame_getter(val), tier)
    y_train, y_val = train["label"].to_numpy(), val["label"].to_numpy()
    x_train = np.vstack([_lgbm_matrix(d_train, tier), _lgbm_matrix(d_train, tier, True)])
    x_val = np.vstack([_lgbm_matrix(d_val, tier), _lgbm_matrix(d_val, tier, True)])
    n_matches = train["match_id"].nunique()
    weights = _weights(train)
    params = LGBM_PARAMS | {
        "seed": seed,
        "min_data_in_leaf": int(np.clip(n_matches // 10, 30, 400)),
        "monotone_constraints": [1] * len(anti_names(tier)) + [0] * len(sym_names(tier)),
    }
    names = list(anti_names(tier) + sym_names(tier))
    booster = lgb.train(
        params,
        lgb.Dataset(
            x_train,
            np.concatenate([y_train, 1 - y_train]),
            weight=None if weights is None else np.concatenate([weights, weights]),
            feature_name=names,
        ),
        num_boost_round=2000,
        valid_sets=[lgb.Dataset(x_val, np.concatenate([y_val, 1 - y_val]), feature_name=names)],
        callbacks=[lgb.early_stopping(50, verbose=False)],
    )
    model = TierModel(tier, "lgbm", booster=booster)
    model.info = {
        "best_iteration": booster.best_iteration,
        "min_data_in_leaf": params["min_data_in_leaf"],
        "val_log_loss_raw": _log_loss(y_val, _sigmoid(model.score(d_val))),
    }
    # Keep only the early-stopped trees so saved and in-memory models are identical.
    model.booster = lgb.Booster(
        model_str=booster.model_to_string(num_iteration=booster.best_iteration)
    )
    return model


def calibrate(model: TierModel, val: pd.DataFrame, side_prior: bool) -> TierModel:
    """Platt scaling on the validation split only. The intercept (a side prior) is fitted only
    when the training data shows a significant side advantage; otherwise it stays 0 and the
    calibrated model remains exactly antisymmetric."""
    z = model.score(derive(frame_getter(val), model.tier)).reshape(-1, 1)
    platt = _logreg(1e6, fit_intercept=side_prior)
    platt.fit(z, val["label"].to_numpy())
    model.cal_a = float(platt.coef_[0][0])
    model.cal_b = float(platt.intercept_[0]) if side_prior else 0.0
    return model


def side_advantage(frame: pd.DataFrame) -> dict[str, float]:
    """Amber win rate over matches with a two-sided z test against 0.5."""
    wins = frame.groupby("match_id")["label"].first()
    n, rate = len(wins), float(wins.mean())
    z = (rate - 0.5) / math.sqrt(0.25 / n)
    p_value = math.erfc(abs(z) / math.sqrt(2))
    return {"matches": n, "amber_win_rate": rate, "z": z, "p_value": p_value}


# -- bundle -------------------------------------------------------------------------------


@dataclass
class Bundle:
    """Tier models 1..3 plus the tier-0 prior. Tier 0 knows only the clock: a constant."""

    tiers: dict[int, TierModel]
    prior_amber: float = 0.5
    meta: dict[str, Any] = field(default_factory=dict)

    def predict_frame(self, frame: pd.DataFrame, tier: int = MAX_TIER) -> np.ndarray:
        if tier == 0:
            return np.full(len(frame), self.prior_amber)
        return self.tiers[tier].predict_frame(frame)

    def save(self, directory: Path, manifest_extra: dict[str, Any] | None = None) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        tiers: dict[str, Any] = {}
        for tier, model in sorted(self.tiers.items()):
            entry: dict[str, Any] = {
                "kind": model.kind,
                "features": list(tier_feature_keys(tier)),
                "derived_advantage": list(anti_names(tier)),
                "derived_context": list(sym_names(tier)),
                "calibration": {"method": "platt", "a": model.cal_a, "b": model.cal_b},
                "info": model.info,
            }
            if model.kind == "logistic":
                assert model.coef is not None and model.scale is not None
                entry["coef"] = [float(v) for v in model.coef]
                entry["scale"] = [float(v) for v in model.scale]
            else:
                assert model.booster is not None
                entry["file"] = f"tier{tier}.lgbm.txt"
                (directory / entry["file"]).write_text(model.booster.model_to_string())
            tiers[str(tier)] = entry
        manifest = (
            {
                "schema": MANIFEST_SCHEMA,
                "tier0": {"features": list(tier_feature_keys(0)), "prior_amber": self.prior_amber},
                "tiers": tiers,
            }
            | self.meta
            | (manifest_extra or {})
        )
        (directory / "manifest.json").write_text(json.dumps(manifest, indent=1))

    @classmethod
    def load(cls, directory: Path) -> Bundle:
        """Load and validate a bundle. Raises :class:`BundleError` on any inconsistency."""
        directory = Path(directory).resolve()
        try:
            manifest = json.loads((directory / "manifest.json").read_text())
        except (OSError, json.JSONDecodeError) as exc:
            raise BundleError(f"cannot read manifest: {exc}") from exc
        if not isinstance(manifest, dict) or manifest.get("schema") != MANIFEST_SCHEMA:
            raise BundleError(f"unsupported manifest schema, expected {MANIFEST_SCHEMA!r}")
        try:
            prior = float(manifest["tier0"]["prior_amber"])
            entries = manifest["tiers"]
            if list(manifest["tier0"]["features"]) != list(tier_feature_keys(0)):
                raise BundleError("tier 0 features do not match the contract")
            if sorted(entries) != [str(t) for t in range(1, len(entries) + 1)] or not entries:
                raise BundleError(f"tiers must be contiguous from 1, got {sorted(entries)}")
            if len(entries) > MAX_TIER or not 0.0 < prior < 1.0:
                raise BundleError("too many tiers or prior outside (0, 1)")
            tiers: dict[int, TierModel] = {}
            for key, entry in entries.items():
                tier = int(key)
                if list(entry["features"]) != list(tier_feature_keys(tier)):
                    raise BundleError(f"tier {tier}: features do not match the contract order")
                if list(entry.get("derived_advantage", anti_names(tier))) != list(anti_names(tier)):
                    raise BundleError(f"tier {tier}: derived features do not match this code")
                model = TierModel(tier, entry["kind"], info=entry.get("info", {}))
                model.cal_a = float(entry["calibration"]["a"])
                model.cal_b = float(entry["calibration"]["b"])
                if not (math.isfinite(model.cal_a) and math.isfinite(model.cal_b)):
                    raise BundleError(f"tier {tier}: calibration is not finite")
                if model.cal_a <= 0:
                    raise BundleError(f"tier {tier}: calibration slope must be positive")
                if entry["kind"] == "logistic":
                    model.coef = np.asarray(entry["coef"], dtype=float)
                    model.scale = np.asarray(entry["scale"], dtype=float)
                    width = 3 * len(anti_names(tier))
                    if model.coef.shape != (width,) or model.scale.shape != (width,):
                        raise BundleError(f"tier {tier}: expected {width} coefficients and scales")
                    if not (np.isfinite(model.coef).all() and np.isfinite(model.scale).all()):
                        raise BundleError(f"tier {tier}: non-finite coefficient or scale")
                    if (model.scale <= 0).any() or (model.coef < 0).any():
                        raise BundleError(f"tier {tier}: scales must be > 0, coefficients >= 0")
                elif entry["kind"] == "lgbm":
                    name = entry["file"]
                    path = (directory / name).resolve()
                    if not isinstance(name, str) or path.parent != directory or not path.is_file():
                        raise BundleError(f"tier {tier}: model file must be inside the bundle")
                    model.booster = lgb.Booster(model_str=path.read_text())
                    expected = len(anti_names(tier)) + len(sym_names(tier))
                    if model.booster.num_feature() != expected:
                        raise BundleError(f"tier {tier}: booster expects wrong feature count")
                else:
                    raise BundleError(f"tier {tier}: unsupported model kind {entry['kind']!r}")
                tiers[tier] = model
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, BundleError):
                raise
            raise BundleError(f"malformed manifest: {exc!r}") from exc
        meta = {k: v for k, v in manifest.items() if k not in ("schema", "tier0", "tiers")}
        return cls(tiers, prior, meta)
