"""Models for the state "the kill count is incomplete" (docs/reports/kill-gap.md).

After a gap in coverage or a late start the engine's cumulative kill count is short by an
unknown number, so no nested tier above 1 can be used. The models here are fitted by the
shipped recipe on the inputs that are still known then: souls, players alive, and where
available structures, the kills of the last 180 s and Mid Boss claims. Same design as the tier
models (`ml.model`): advantage features times three non-negative time weights, non-negative
coefficients, no intercept, one Platt slope; so swapping the sides still turns ``p`` into
``1 - p`` and no advantage lowers the win probability.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from dlns_live.ml.model import (
    TIME_CAP_MIN,
    BundleError,
    _fit_nonneg_logistic,
    _log_loss,
    _logreg,
    _sigmoid,
    _weights,
    derive,
    frame_getter,
)

# Contract keys behind each advantage feature a variant may use.
KEYS_BY_NAME: dict[str, tuple[str, ...]] = {
    "soul_lr": ("amber_souls", "sapphire_souls"),
    "soul_diff_k": ("amber_souls", "sapphire_souls"),
    "kill_diff": ("amber_kills", "sapphire_kills"),
    "kill180_diff": ("amber_kills_180s", "sapphire_kills_180s"),
    "alive_diff": ("amber_alive", "sapphire_alive"),
    "guardian_adv": ("amber_guardians_lost", "sapphire_guardians_lost"),
    "walker_adv": ("amber_walkers_lost", "sapphire_walkers_lost"),
    "base_adv": ("amber_base_lost", "sapphire_base_lost"),
    "mid_boss_diff": ("amber_mid_boss", "sapphire_mid_boss"),
}
_SOULS_ALIVE = ("soul_lr", "soul_diff_k", "alive_diff")
_STRUCTURES = ("guardian_adv", "walker_adv", "base_adv")
# Every variant measured in the report. None uses the cumulative kill count, and none uses
# souls per 180 s: v5 gives it a weight of exactly 0 at tiers 2 and 3.
VARIANTS: dict[str, tuple[str, ...]] = {
    "souls_alive": _SOULS_ALIVE,
    "souls_alive_k180": ("soul_lr", "soul_diff_k", "kill180_diff", "alive_diff"),
    "structures": _SOULS_ALIVE + _STRUCTURES,
    "structures_k180": ("soul_lr", "soul_diff_k", "kill180_diff", "alive_diff") + _STRUCTURES,
    "structures_mb": _SOULS_ALIVE + _STRUCTURES + ("mid_boss_diff",),
    "structures_k180_mb": ("soul_lr", "soul_diff_k", "kill180_diff", "alive_diff")
    + _STRUCTURES
    + ("mid_boss_diff",),
}


# Tried in this order when the cumulative kill count is absent; the first whose inputs are
# all present is used. Chosen on DLNS validation by the rule in docs/reports/kill-gap.md:
# without structures nothing was better than tier 1, and Mid Boss claims added nothing.
USE_ORDER: tuple[str, ...] = ("structures_k180", "structures")
KILL_KEYS: tuple[str, ...] = KEYS_BY_NAME["kill_diff"]


def variant_for(structures: bool, k180: bool, mid_boss: bool) -> str:
    name = "structures" if structures else "souls_alive"
    return name + ("_k180" if k180 else "") + ("_mb" if mid_boss and structures else "")


def _matrix(derived: Mapping[str, Any], names: tuple[str, ...]) -> np.ndarray:
    """As `ml.model._logistic_matrix`, for a named set of advantage features."""
    v = np.clip(np.asarray(derived["tmin"], dtype=float), 0.0, TIME_CAP_MIN) / TIME_CAP_MIN
    columns = []
    for name in names:
        base = np.asarray(derived[name], dtype=float)
        columns.extend((base * (1.0 - v), base * v, base * 4.0 * v * (1.0 - v)))
    return np.column_stack(np.broadcast_arrays(*columns))


@dataclass
class PartialModel:
    """A logistic model on the advantage features `names` (a subset of tier 3's)."""

    names: tuple[str, ...]
    coef: np.ndarray
    scale: np.ndarray
    cal_a: float = 1.0
    info: dict[str, Any] = field(default_factory=dict)

    def required_keys(self) -> tuple[str, ...]:
        keys = ["game_time_s"]
        for name in self.names:
            keys += [k for k in KEYS_BY_NAME[name] if k not in keys]
        return tuple(keys)

    def predict(self, derived: Mapping[str, Any]) -> np.ndarray:
        return _sigmoid(self.cal_a * ((_matrix(derived, self.names) / self.scale) @ self.coef))

    def predict_frame(self, frame: pd.DataFrame) -> np.ndarray:
        return self.predict(derive(frame_getter(frame), 3))

    def predict_features(self, features: Mapping[str, float | None]) -> float:
        """p(amber) from a contract mapping holding at least `required_keys`. Keys this
        model does not use may be missing: they are never read into the result."""
        needed = set(self.required_keys())

        def get(key: str) -> float:
            return float(features[key]) if key in needed else 0.0  # type: ignore[arg-type]

        return float(self.predict(derive(get, 3))[0])

    def to_json(self) -> dict[str, Any]:
        return {
            "kind": "logistic",
            "derived_advantage": list(self.names),
            "features": list(self.required_keys()),
            "coef": [float(v) for v in self.coef],
            "scale": [float(v) for v in self.scale],
            "calibration": {"method": "platt", "a": self.cal_a, "b": 0.0},
            "info": self.info,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> PartialModel:
        try:
            names = tuple(data["derived_advantage"])
            model = cls(
                names,
                np.asarray(data["coef"], dtype=float),
                np.asarray(data["scale"], dtype=float),
                float(data["calibration"]["a"]),
                dict(data.get("info", {})),
            )
            cal_b = float(data["calibration"]["b"])
        except (KeyError, TypeError, ValueError) as exc:
            raise BundleError(f"malformed kills-unknown model: {exc!r}") from exc
        width = 3 * len(names)
        if not names or len(set(names)) != len(names) or set(names) - set(KEYS_BY_NAME):
            raise BundleError(f"kills-unknown model: unknown or repeated features {names}")
        if "kill_diff" in names:
            raise BundleError("kills-unknown model: must not use the cumulative kill count")
        if data.get("kind") != "logistic" or cal_b != 0.0:
            raise BundleError("kills-unknown model: must be logistic without an intercept")
        if model.coef.shape != (width,) or model.scale.shape != (width,):
            raise BundleError(f"kills-unknown model: expected {width} coefficients and scales")
        values = [model.cal_a, *model.coef, *model.scale]
        if not all(math.isfinite(v) for v in values) or model.cal_a <= 0:
            raise BundleError("kills-unknown model: need finite values and a positive slope")
        if (model.scale <= 0).any() or (model.coef < 0).any():
            raise BundleError("kills-unknown model: scales must be > 0, coefficients >= 0")
        return model


def fit_variant(
    fit: pd.DataFrame, tune: pd.DataFrame, cal: pd.DataFrame, names: tuple[str, ...]
) -> PartialModel:
    """The shipped recipe for one feature set: `ml.model.fit_logistic` (L2 strength chosen on
    `tune`) and `ml.model.calibrate` without a side prior (one Platt slope on `cal`)."""
    x_fit = _matrix(derive(frame_getter(fit), 3), names)
    x_tune = _matrix(derive(frame_getter(tune), 3), names)
    y_fit, y_tune = fit["label"].to_numpy(dtype=float), tune["label"].to_numpy()
    scale = x_fit.std(axis=0)
    scale[scale == 0] = 1.0
    best: tuple[float, float, np.ndarray] | None = None
    for c in (0.01, 0.1, 1.0, 10.0, 100.0):
        coef = _fit_nonneg_logistic(x_fit / scale, y_fit, _weights(fit), c)
        loss = _log_loss(y_tune, _sigmoid((x_tune / scale) @ coef))
        if best is None or loss < best[0]:
            best = (loss, c, coef)
    assert best is not None
    model = PartialModel(tuple(names), best[2], scale)
    z = ((_matrix(derive(frame_getter(cal), 3), names) / scale) @ model.coef).reshape(-1, 1)
    platt = _logreg(1e6, fit_intercept=False)
    platt.fit(z, cal["label"].to_numpy())
    model.cal_a = float(platt.coef_[0][0])
    model.info = {"C": best[1], "val_log_loss_raw": best[0], "time_cap_min": TIME_CAP_MIN}
    return model


def load_variants(data: Any) -> dict[str, PartialModel]:
    """The optional `kills_unknown` section of a manifest. Raises `BundleError` when malformed."""
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise BundleError("kills_unknown must be an object")
    unknown = set(data) - set(VARIANTS)
    if unknown:
        raise BundleError(f"kills_unknown: unknown models {sorted(unknown)}")
    out = {}
    for name, entry in data.items():
        if not isinstance(entry, dict):
            raise BundleError(f"kills_unknown {name}: must be an object")
        model = PartialModel.from_json(entry)
        if model.names != VARIANTS[name]:
            raise BundleError(f"kills_unknown {name}: features do not match this code")
        out[name] = model
    return out


def build(base: str, name: str, suffix: str = "_f3") -> Any:
    """Write `models/<name>`: the bundle `models/<base>` with the `USE_ORDER` models added.

    The base manifest is copied as it is (tiers, prior, context, metrics), so every tier
    coefficient is the base's own; only `name`, `model_version` and the new section differ.
    Refused unless this code and data reproduce the base's tier 3 exactly, which shows the
    new models come from the same recipe and rows."""
    import json

    from dlns_live.acquire.paths import models_root
    from dlns_live.config import writable_path
    from dlns_live.ml.model import Bundle, anti_names
    from dlns_live.ml.train import _sets, load_data

    source = models_root() / base
    target = writable_path(models_root() / name)
    if target.exists():
        raise FileExistsError(f"{target} exists; a model directory is never overwritten")
    manifest = json.loads((source / "manifest.json").read_text())
    bundle = Bundle.load(source)
    if bundle.context is not None or any(m.kind != "logistic" for m in bundle.tiers.values()):
        raise ValueError("the base must be logistic at every tier and have no context head")
    data = load_data("eternus", suffix)
    hashes = {k: m.get("content_sha256") for k, m in (data.manifests or {}).items()}
    for key, entry in manifest["training_data"].items():
        if hashes.get(key) != entry["content_sha256"]:
            raise ValueError(f"dataset {key} is not the one {base} was trained on")
    sets = _sets(manifest["recipe"], data)
    check = fit_variant(sets["fit"], sets["tune"], sets["cal"], anti_names(3))
    top = bundle.tiers[3]
    assert top.coef is not None
    if not (
        np.allclose(check.coef, top.coef, rtol=0, atol=1e-9)
        and math.isclose(check.cal_a, top.cal_a, rel_tol=0, abs_tol=1e-9)
    ):
        raise ValueError(f"this code and data do not reproduce tier 3 of {base}")
    fits = {v: fit_variant(sets["fit"], sets["tune"], sets["cal"], VARIANTS[v]) for v in USE_ORDER}
    manifest["kills_unknown"] = {v: fit.to_json() for v, fit in fits.items()}
    manifest["base_model_version"] = manifest["model_version"]
    manifest["name"] = name
    manifest["model_version"] = f"{name}+{manifest['training_data_manifest_hash']}"
    target.mkdir(parents=True)
    (target / "manifest.json").write_text(json.dumps(manifest, indent=1))
    Bundle.load(target)  # the written bundle must load
    return target


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Add the kills-unknown models to a bundle.")
    parser.add_argument("--base", default="v5")
    parser.add_argument("--name", required=True)
    parser.add_argument("--suffix", default="_f3")
    args = parser.parse_args(argv)
    print(f"saved {build(args.base, args.name, args.suffix)}")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main())
