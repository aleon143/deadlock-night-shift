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

from dlns_live.ml.context import CONTEXT_FEATURES, ContextModel
from dlns_live.ml.features import (
    MAX_TIER,
    MID_BOSS_DECAY_TAUS_S,
    MID_BOSS_RECENT_WINDOWS_S,
    tier_feature_keys,
)

Getter = Callable[[str], Any]
MANIFEST_SCHEMA = "dlns-live/model-manifest/3"  # 3: optional extras, context head and history
SUPPORTED_SCHEMAS = ("dlns-live/model-manifest/2", MANIFEST_SCHEMA)  # 2: monotone time basis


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


# Optional §6.2 advantage features. ``(contract keys, monotone)``: a monotone feature gets a
# non-negative coefficient (an advantage never lowers p); the soul-distribution features have
# no a-priori direction and are fitted without a sign constraint.
EXTRA_DERIVED: dict[str, tuple[tuple[str, ...], bool]] = {
    "top_share_diff": (("amber_souls_top_share", "sapphire_souls_top_share"), False),
    "spread_diff_k": (("amber_souls_spread", "sapphire_souls_spread"), False),
    "dead_adv": (("amber_dead_s", "sapphire_dead_s"), True),
    "rejuv_diff": (("amber_rejuv_active", "sapphire_rejuv_active"), True),
}
# Opt-in Mid Boss recency (features.mid_boss_recency_at; docs/reports/mid-boss.md): claims in
# the last N s, or exponentially decayed claims, amber minus sapphire. Monotone.
MID_BOSS_RECENCY_DERIVED: dict[str, tuple[tuple[str, ...], bool]] = {
    f"mid_boss_{kind}{n}_diff": (
        (f"amber_mid_boss_{kind}_{n}s", f"sapphire_mid_boss_{kind}_{n}s"),
        True,
    )
    for kind, values in (("recent", MID_BOSS_RECENT_WINDOWS_S), ("decay", MID_BOSS_DECAY_TAUS_S))
    for n in values
}
EXTRA_DERIVED.update(MID_BOSS_RECENCY_DERIVED)


def extra_keys(extras: tuple[str, ...]) -> tuple[str, ...]:
    """Contract keys the optional derived features ``extras`` need."""
    return tuple(k for name in extras for k in EXTRA_DERIVED[name][0])


def anti_names(tier: int, extras: tuple[str, ...] = ()) -> tuple[str, ...]:
    return tuple(n for t in range(1, tier + 1) for n in ANTI_BY_TIER[t]) + tuple(extras)


def _monotone(tier: int, extras: tuple[str, ...]) -> list[bool]:
    return [True] * len(anti_names(tier)) + [EXTRA_DERIVED[n][1] for n in extras]


def sym_names(tier: int) -> tuple[str, ...]:
    return tuple(n for t in range(1, tier + 1) for n in SYM_BY_TIER[t])


def derive(get: Getter, tier: int, extras: tuple[str, ...] = ()) -> dict[str, Any]:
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
    for name in extras:
        if name == "top_share_diff":
            out[name] = get("amber_souls_top_share") - get("sapphire_souls_top_share")
        elif name == "spread_diff_k":
            out[name] = (get("amber_souls_spread") - get("sapphire_souls_spread")) / 1000.0
        elif name == "dead_adv":  # enemy respawn minutes still to wait minus own
            out[name] = (get("sapphire_dead_s") - get("amber_dead_s")) / 60.0
        elif name == "rejuv_diff":
            out[name] = get("amber_rejuv_active") - get("sapphire_rejuv_active")
        elif name in MID_BOSS_RECENCY_DERIVED:
            amber_key, sapphire_key = MID_BOSS_RECENCY_DERIVED[name][0]
            out[name] = get(amber_key) - get(sapphire_key)
        else:
            raise KeyError(f"unknown extra feature {name!r}")
    return out


def frame_getter(frame: pd.DataFrame) -> Getter:
    return lambda key: frame[key].to_numpy(dtype=float)


def _sigmoid(z: Any) -> Any:
    return 1.0 / (1.0 + np.exp(-z))


TIME_CAP_MIN = 40.0  # beyond this the time weighting is frozen (data is sparse after 40 min)


def _logistic_matrix(
    derived: Mapping[str, Any], tier: int, extras: tuple[str, ...] = ()
) -> np.ndarray:
    """Antisymmetric design: each advantage feature times three non-negative time weights.

    With ``v = min(minutes, TIME_CAP_MIN) / TIME_CAP_MIN`` in ``[0, 1]`` the weights are
    ``1 - v`` (early), ``v`` (late) and ``4 v (1 - v)`` (mid-game bump). They are never
    negative, and the coefficients are fitted with a non-negativity constraint, so the effect
    of every advantage feature is >= 0 at every game time: more souls can never lower the win
    probability, however long the game runs.
    """
    v = np.clip(np.asarray(derived["tmin"], dtype=float), 0.0, TIME_CAP_MIN) / TIME_CAP_MIN
    columns = []
    for name in anti_names(tier, extras):
        base = np.asarray(derived[name], dtype=float)
        columns.extend((base * (1.0 - v), base * v, base * 4.0 * v * (1.0 - v)))
    return np.column_stack(np.broadcast_arrays(*columns))


def _lgbm_matrix(
    derived: Mapping[str, Any], tier: int, mirror: bool = False, extras: tuple[str, ...] = ()
) -> np.ndarray:
    sign = -1.0 if mirror else 1.0
    columns = [sign * np.asarray(derived[n], dtype=float) for n in anti_names(tier, extras)]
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
    extras: tuple[str, ...] = ()  # optional §6.2 advantage features (EXTRA_DERIVED)
    head: ContextHead | None = None  # pre-game context head, replaces Platt when context is used

    def required_keys(self) -> tuple[str, ...]:
        return tier_feature_keys(self.tier) + extra_keys(self.extras)

    def derive_frame(self, frame: pd.DataFrame) -> dict[str, Any]:
        return derive(frame_getter(frame), self.tier, self.extras)

    def score(self, derived: Mapping[str, Any]) -> np.ndarray:
        if self.kind == "logistic":
            assert self.coef is not None and self.scale is not None
            return (_logistic_matrix(derived, self.tier, self.extras) / self.scale) @ self.coef
        assert self.booster is not None
        x = _lgbm_matrix(derived, self.tier, extras=self.extras)
        x_mirror = _lgbm_matrix(derived, self.tier, True, self.extras)
        plain = self.booster.predict(x, raw_score=True)
        mirrored = self.booster.predict(x_mirror, raw_score=True)
        return (np.asarray(plain) - np.asarray(mirrored)) / 2.0

    def predict(
        self, derived: Mapping[str, Any], context: Mapping[str, Any] | None = None
    ) -> np.ndarray:
        """Calibrated p(amber). With context features and a head, the head replaces Platt."""
        z = self.score(derived)
        if context and self.head is not None and self.head.uses(context):
            return _sigmoid(self.head.logit(z, derived["tmin"], context))
        return _sigmoid(self.cal_a * z + self.cal_b)

    def predict_frame(
        self, frame: pd.DataFrame, context: Mapping[str, Any] | None = None
    ) -> np.ndarray:
        """Batch prediction. Without ``context``, the head (if any) is applied per row exactly
        as :meth:`predict` would: on rows where at least one of its features is in ``frame`` and
        not NaN, Platt elsewhere."""
        derived = self.derive_frame(frame)
        if context is not None or self.head is None:
            return self.predict(derived, context)
        names = [n for n in self.head.features if n in frame.columns]
        z = self.score(derived)
        platt = _sigmoid(self.cal_a * z + self.cal_b)
        if not names:
            return platt
        values = {n: frame[n].to_numpy(dtype=float) for n in names}
        has = np.any([np.isfinite(v) for v in values.values()], axis=0)
        filled = {n: np.nan_to_num(v, nan=0.0) for n, v in values.items()}
        headed = _sigmoid(self.head.logit(z, derived["tmin"], filled))
        return np.where(has, headed, platt)


# -- pre-game context head ----------------------------------------------------------------


@dataclass
class ContextHead:
    """Recalibration with pre-game context, fitted on DLNS training games.

    ``logit = a * z + sum_f (c_f,early * (1 - v) + c_f,late * v) * f + b`` where ``z`` is the
    tier score, ``v = min(minutes, 40) / 40`` and ``f`` the antisymmetric context features of
    :mod:`dlns_live.ml.context` (0 when a feature is unavailable). ``a > 0`` and every
    ``c >= 0``: a stronger own team or a better draft never lowers p, and the soul monotonicity
    of ``z`` is kept. ``b`` is a side prior, 0 unless adopted.
    """

    features: tuple[str, ...]
    a: float
    coef: np.ndarray  # 2 per feature: early, late
    b: float = 0.0
    info: dict[str, Any] = field(default_factory=dict)

    def uses(self, context: Mapping[str, Any]) -> bool:
        return any(name in context for name in self.features)

    def columns(self, tmin: Any, context: Mapping[str, Any]) -> list[Any]:
        v = np.clip(np.asarray(tmin, dtype=float), 0.0, TIME_CAP_MIN) / TIME_CAP_MIN
        cols = []
        for name in self.features:
            value = np.asarray(context.get(name, 0.0), dtype=float)
            value = np.where(np.isfinite(value), value, 0.0)
            cols.extend((value * (1.0 - v), value * v))
        return cols

    def logit(self, z: Any, tmin: Any, context: Mapping[str, Any]) -> Any:
        out = self.a * np.asarray(z, dtype=float) + self.b
        for weight, col in zip(self.coef, self.columns(tmin, context), strict=True):
            out = out + weight * col
        return out

    def to_json(self) -> dict[str, Any]:
        return {
            "features": list(self.features),
            "a": self.a,
            "coef": [float(c) for c in self.coef],
            "b": self.b,
            "info": self.info,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> ContextHead:
        head = cls(
            tuple(data["features"]),
            float(data["a"]),
            np.asarray(data["coef"], dtype=float),
            float(data["b"]),
            dict(data.get("info", {})),
        )
        values = [head.a, head.b, *head.coef]
        if not all(math.isfinite(v) for v in values) or head.a <= 0 or (head.coef < 0).any():
            raise BundleError("context head: need finite values, a > 0 and coefficients >= 0")
        if head.coef.shape != (2 * len(head.features),):
            raise BundleError("context head: expected two coefficients per feature")
        return head


def fit_context_head(
    z: np.ndarray,
    tmin: np.ndarray,
    context: Mapping[str, np.ndarray],
    y: np.ndarray,
    features: tuple[str, ...],
    c: float,
    side_prior: bool = False,
) -> ContextHead:
    """Maximum likelihood with an L2 penalty ``1 / (2 c n)`` on the context coefficients only;
    ``a`` and ``b`` are unpenalised. Bounds: ``a > 0``, context coefficients ``>= 0``."""
    probe = ContextHead(features, 1.0, np.zeros(2 * len(features)))
    x = np.column_stack([np.asarray(z, dtype=float), *probe.columns(tmin, context)])
    if side_prior:
        x = np.column_stack([x, np.ones(len(y))])
    sign = 2.0 * np.asarray(y, dtype=float) - 1.0
    n = len(y)
    pen = np.zeros(x.shape[1])
    pen[1 : 1 + 2 * len(features)] = 1.0 / (2.0 * c * n)

    def objective(beta: np.ndarray) -> tuple[float, np.ndarray]:
        margin = sign * (x @ beta)
        loss = float(np.mean(np.logaddexp(0.0, -margin))) + float(pen @ (beta * beta))
        grad = -(x.T @ (sign * _sigmoid(-margin))) / n + 2.0 * pen * beta
        return loss, grad

    bounds = [(1e-6, None)] + [(0.0, None)] * (2 * len(features))
    if side_prior:
        bounds.append((None, None))
    start = np.zeros(x.shape[1])
    start[0] = 1.0
    result = minimize(objective, start, jac=True, method="L-BFGS-B", bounds=bounds)
    beta = result.x
    coef = np.maximum(beta[1 : 1 + 2 * len(features)], 0.0)
    return ContextHead(
        features, float(beta[0]), coef, float(beta[-1]) if side_prior else 0.0, {"C": c}
    )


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
    x: np.ndarray,
    y: np.ndarray,
    weights: np.ndarray | None,
    c: float,
    nonneg: list[bool] | None = None,
) -> np.ndarray:
    """L2 logistic regression without intercept (L-BFGS-B). Coefficients are >= 0 except the
    columns where ``nonneg`` is False, which are unconstrained."""
    w = np.ones(len(y)) if weights is None else weights
    w = w / w.sum()
    sign = 2.0 * y - 1.0
    penalty = 1.0 / (2.0 * c * len(y))
    mask = np.ones(x.shape[1], dtype=bool) if nonneg is None else np.asarray(nonneg, dtype=bool)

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
        bounds=[(0.0, None) if keep else (None, None) for keep in mask],
        options={"maxiter": 5000, "ftol": 1e-12, "gtol": 1e-9},
    )
    return np.where(mask, np.maximum(result.x, 0.0), result.x)


def fit_logistic(
    train: pd.DataFrame, val: pd.DataFrame, tier: int, extras: tuple[str, ...] = ()
) -> TierModel:
    """Monotone L2 logistic regression without intercept; ``C`` chosen on validation log loss."""
    x_train = _logistic_matrix(derive(frame_getter(train), tier, extras), tier, extras)
    x_val = _logistic_matrix(derive(frame_getter(val), tier, extras), tier, extras)
    nonneg = [m for m in _monotone(tier, extras) for _ in range(3)]
    y_train, y_val = train["label"].to_numpy(dtype=float), val["label"].to_numpy()
    scale = x_train.std(axis=0)
    scale[scale == 0] = 1.0
    best: tuple[float, float, np.ndarray] | None = None
    for c in (0.01, 0.1, 1.0, 10.0, 100.0):
        coef = _fit_nonneg_logistic(x_train / scale, y_train, _weights(train), c, nonneg)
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
        extras=tuple(extras),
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


def fit_lgbm(
    train: pd.DataFrame, val: pd.DataFrame, tier: int, seed: int, extras: tuple[str, ...] = ()
) -> TierModel:
    """LightGBM on original + mirrored rows, monotone in every monotone advantage feature."""
    d_train = derive(frame_getter(train), tier, extras)
    d_val = derive(frame_getter(val), tier, extras)
    y_train, y_val = train["label"].to_numpy(), val["label"].to_numpy()
    x_train = np.vstack(
        [_lgbm_matrix(d_train, tier, extras=extras), _lgbm_matrix(d_train, tier, True, extras)]
    )
    x_val = np.vstack(
        [_lgbm_matrix(d_val, tier, extras=extras), _lgbm_matrix(d_val, tier, True, extras)]
    )
    n_matches = train["match_id"].nunique()
    weights = _weights(train)
    params = LGBM_PARAMS | {
        "seed": seed,
        "min_data_in_leaf": int(np.clip(n_matches // 10, 30, 400)),
        "monotone_constraints": [int(m) for m in _monotone(tier, extras)]
        + [0] * len(sym_names(tier)),
    }
    names = list(anti_names(tier, extras) + sym_names(tier))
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
    model = TierModel(tier, "lgbm", booster=booster, extras=tuple(extras))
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
    z = model.score(model.derive_frame(val)).reshape(-1, 1)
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
    """Tier models 1..3 plus the tier-0 prior. Tier 0 knows only the clock: a constant.

    ``context`` (optional) turns a §6.1 context mapping into pre-game features; it carries the
    league results it needs (ratings are computed from games strictly before the match)."""

    tiers: dict[int, TierModel]
    prior_amber: float = 0.5
    meta: dict[str, Any] = field(default_factory=dict)
    context: ContextModel | None = None
    # Optional models for the state "kill count incomplete" (`ml.kills_unknown`), by name.
    # A bundle without them behaves exactly as before.
    kills_unknown: dict[str, Any] = field(default_factory=dict)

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
                "extras": list(model.extras),
                "derived_advantage": list(anti_names(tier, model.extras)),
                "derived_context": list(sym_names(tier)),
                "calibration": {"method": "platt", "a": model.cal_a, "b": model.cal_b},
                "head": None if model.head is None else model.head.to_json(),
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
                "context": None if self.context is None else self.context.to_json(),
            }
            | self.meta
            | (manifest_extra or {})
        )
        if self.kills_unknown:
            manifest["kills_unknown"] = {k: m.to_json() for k, m in self.kills_unknown.items()}
        (directory / "manifest.json").write_text(json.dumps(manifest, indent=1))

    @classmethod
    def load(cls, directory: Path) -> Bundle:
        """Load and validate a bundle. Raises :class:`BundleError` on any inconsistency."""
        directory = Path(directory).resolve()
        try:
            manifest = json.loads((directory / "manifest.json").read_text())
        except (OSError, json.JSONDecodeError) as exc:
            raise BundleError(f"cannot read manifest: {exc}") from exc
        if not isinstance(manifest, dict) or manifest.get("schema") not in SUPPORTED_SCHEMAS:
            raise BundleError(f"unsupported manifest schema, expected one of {SUPPORTED_SCHEMAS}")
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
                extras = tuple(entry.get("extras") or ())
                if any(name not in EXTRA_DERIVED for name in extras):
                    raise BundleError(f"tier {tier}: unknown extra features {extras}")
                if list(entry["features"]) != list(tier_feature_keys(tier)):
                    raise BundleError(f"tier {tier}: features do not match the contract order")
                expected_anti = list(anti_names(tier, extras))
                if list(entry.get("derived_advantage", expected_anti)) != expected_anti:
                    raise BundleError(f"tier {tier}: derived features do not match this code")
                model = TierModel(tier, entry["kind"], info=entry.get("info", {}), extras=extras)
                model.cal_a = float(entry["calibration"]["a"])
                model.cal_b = float(entry["calibration"]["b"])
                if not (math.isfinite(model.cal_a) and math.isfinite(model.cal_b)):
                    raise BundleError(f"tier {tier}: calibration is not finite")
                if model.cal_a <= 0:
                    raise BundleError(f"tier {tier}: calibration slope must be positive")
                if entry.get("head") is not None:
                    model.head = ContextHead.from_json(entry["head"])
                    unknown = set(model.head.features) - set(CONTEXT_FEATURES)
                    if unknown:
                        raise BundleError(f"tier {tier}: unknown context features {unknown}")
                if entry["kind"] == "logistic":
                    model.coef = np.asarray(entry["coef"], dtype=float)
                    model.scale = np.asarray(entry["scale"], dtype=float)
                    width = 3 * len(expected_anti)
                    if model.coef.shape != (width,) or model.scale.shape != (width,):
                        raise BundleError(f"tier {tier}: expected {width} coefficients and scales")
                    if not (np.isfinite(model.coef).all() and np.isfinite(model.scale).all()):
                        raise BundleError(f"tier {tier}: non-finite coefficient or scale")
                    nonneg = np.repeat(_monotone(tier, extras), 3)
                    if (model.scale <= 0).any() or (model.coef[nonneg] < 0).any():
                        raise BundleError(f"tier {tier}: scales must be > 0, coefficients >= 0")
                elif entry["kind"] == "lgbm":
                    name = entry["file"]
                    path = (directory / name).resolve()
                    if not isinstance(name, str) or path.parent != directory or not path.is_file():
                        raise BundleError(f"tier {tier}: model file must be inside the bundle")
                    model.booster = lgb.Booster(model_str=path.read_text())
                    expected = len(expected_anti) + len(sym_names(tier))
                    if model.booster.num_feature() != expected:
                        raise BundleError(f"tier {tier}: booster expects wrong feature count")
                else:
                    raise BundleError(f"tier {tier}: unsupported model kind {entry['kind']!r}")
                tiers[tier] = model
            context = None
            if manifest.get("context") is not None:
                context = ContextModel.from_json(manifest["context"])
            from dlns_live.ml.kills_unknown import load_variants

            kills_unknown = load_variants(manifest.get("kills_unknown"))
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, BundleError):
                raise
            raise BundleError(f"malformed manifest: {exc!r}") from exc
        own = ("schema", "tier0", "tiers", "context", "kills_unknown")
        meta = {k: v for k, v in manifest.items() if k not in own}
        return cls(tiers, prior, meta, context, kills_unknown)
