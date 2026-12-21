"""The frozen win-probability model: a copy of a live-intelligence research model (plan F18).

The research project (branch ``research/live-intelligence``) trains a tiered logistic model;
the dashboard keeps only its full tier, frozen to JSON by ``tools/freeze_winprob.py``, because
after the match every input is known. Prediction here re-implements the research model's
``derive`` and logistic score in plain Python; ``tests/winprob`` checks it against probabilities
the research code computed (``tests/fixtures/winprob/golden.json``).

The model is **antisymmetric**: each advantage feature changes sign when amber and sapphire swap,
there is no intercept (``calibration.b`` is 0 for v5), so ``p_sapphire = 1 - p_amber``. Every
coefficient is non-negative and every time weight is non-negative, so a bigger lead never lowers
the probability.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FORMAT = "dlns/winprob-frozen/1"
#: The model the export uses.
DEFAULT_MODEL = Path(__file__).with_name("v5.json")
#: The research model's tier the dashboard keeps (every input known after the match).
TIER = 3
#: Kills, souls gained: counted over the last ``WINDOW_S`` seconds (research ``WINDOW_S``).
WINDOW_S = 180
#: A Mid Boss claim counts this long after the kill (research ``MID_BOSS_CLAIM_DELAY_S``).
MID_BOSS_CLAIM_DELAY_S = 10

SIDES = ("amber", "sapphire")
#: Inputs at one snapshot, in the research contract's order (tiers 0 to 3).
FEATURES: tuple[str, ...] = (
    "game_time_s",
    "amber_souls",
    "sapphire_souls",
    "amber_kills",
    "sapphire_kills",
    "amber_kills_180s",
    "sapphire_kills_180s",
    "amber_alive",
    "sapphire_alive",
    "amber_souls_180s",
    "sapphire_souls_180s",
    "amber_guardians_lost",
    "sapphire_guardians_lost",
    "amber_walkers_lost",
    "sapphire_walkers_lost",
    "amber_base_lost",
    "sapphire_base_lost",
    "amber_mid_boss",
    "sapphire_mid_boss",
)
#: Advantage features (amber minus sapphire, or the reverse for structures lost), in order.
ADVANTAGE: tuple[str, ...] = (
    "soul_lr",
    "soul_diff_k",
    "kill_diff",
    "kill180_diff",
    "alive_diff",
    "souls180_diff_k",
    "guardian_adv",
    "walker_adv",
    "base_adv",
    "mid_boss_diff",
)


class ModelError(ValueError):
    """The model file is missing, malformed or does not match this code."""


def advantages(state: Mapping[str, float]) -> tuple[float, ...]:
    """The advantage features of ``state`` in :data:`ADVANTAGE` order (research ``derive``)."""
    amber, sapphire = state["amber_souls"], state["sapphire_souls"]
    return (
        math.log(max(amber, 1.0) / max(sapphire, 1.0)),
        (amber - sapphire) / 1000.0,
        state["amber_kills"] - state["sapphire_kills"],
        state["amber_kills_180s"] - state["sapphire_kills_180s"],
        state["amber_alive"] - state["sapphire_alive"],
        (state["amber_souls_180s"] - state["sapphire_souls_180s"]) / 1000.0,
        # The opponent losing structures is an amber advantage.
        state["sapphire_guardians_lost"] - state["amber_guardians_lost"],
        state["sapphire_walkers_lost"] - state["amber_walkers_lost"],
        state["sapphire_base_lost"] - state["amber_base_lost"],
        state["amber_mid_boss"] - state["sapphire_mid_boss"],
    )


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def _floats(value: Any, length: int, what: str) -> tuple[float, ...]:
    if not isinstance(value, list) or len(value) != length:
        raise ModelError(f"{what}: expected a list of {length} numbers")
    out = tuple(float(v) for v in value)
    if not all(math.isfinite(v) for v in out):
        raise ModelError(f"{what}: not finite")
    return out


@dataclass(frozen=True)
class FrozenModel:
    """One frozen tier-3 logistic model with its Platt calibration."""

    name: str
    version: str
    coef: tuple[float, ...]
    scale: tuple[float, ...]
    cal_a: float
    cal_b: float
    time_cap_min: float
    prior_amber: float
    evaluation: Mapping[str, Any]

    @classmethod
    def load(cls, path: Path = DEFAULT_MODEL) -> FrozenModel:
        """Load and validate a frozen model. Raises :class:`ModelError` on any mismatch."""
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ModelError(f"cannot read {path}: {exc}") from exc
        try:
            if data["format"] != FORMAT:
                raise ModelError(f"unsupported format {data['format']!r}, expected {FORMAT}")
            if data["tier"] != TIER or tuple(data["features"]) != FEATURES:
                raise ModelError("the model's inputs differ from this code's")
            if tuple(data["advantage"]) != ADVANTAGE:
                raise ModelError("the model's derived features differ from this code's")
            if (data["window_s"], data["mid_boss_claim_delay_s"]) != (
                WINDOW_S,
                MID_BOSS_CLAIM_DELAY_S,
            ):
                raise ModelError("the model's feature windows differ from this code's")
            width = 3 * len(ADVANTAGE)
            model = cls(
                name=str(data["name"]),
                version=str(data["model_version"]),
                coef=_floats(data["coef"], width, "coef"),
                scale=_floats(data["scale"], width, "scale"),
                cal_a=float(data["calibration"]["a"]),
                cal_b=float(data["calibration"]["b"]),
                time_cap_min=float(data["time_cap_min"]),
                prior_amber=float(data["prior_amber"]),
                evaluation=dict(data.get("evaluation", {})),
            )
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, ModelError):
                raise
            raise ModelError(f"malformed model file {path}: {exc!r}") from exc
        if any(s <= 0 for s in model.scale) or any(c < 0 for c in model.coef):
            raise ModelError("scales must be > 0 and coefficients >= 0 (monotone model)")
        if not (math.isfinite(model.cal_a) and model.cal_a > 0 and math.isfinite(model.cal_b)):
            raise ModelError("the calibration slope must be positive and finite")
        if model.cal_b != 0.0:
            # A side prior would break p(sapphire) = 1 - p(amber) under a side swap.
            raise ModelError("a calibration intercept (side prior) is not supported")
        if not (model.time_cap_min > 0 and 0.0 < model.prior_amber < 1.0):
            raise ModelError("time cap must be positive and the prior inside (0, 1)")
        return model

    def score(self, state: Mapping[str, float]) -> float:
        """The uncalibrated logit: each advantage times three non-negative time weights."""
        minutes = state["game_time_s"] / 60.0
        v = min(max(minutes, 0.0), self.time_cap_min) / self.time_cap_min
        weights = (1.0 - v, v, 4.0 * v * (1.0 - v))
        columns: Sequence[float] = [a * w for a in advantages(state) for w in weights]
        return sum(
            column / scale * coef
            for column, scale, coef in zip(columns, self.scale, self.coef, strict=True)
        )

    def p_amber(self, state: Mapping[str, float]) -> float:
        """Calibrated probability that amber wins, given the state at one snapshot."""
        return _sigmoid(self.cal_a * self.score(state) + self.cal_b)
