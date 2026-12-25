"""The model family: a symmetric logistic on side advantages times v5's three time weights.

``design`` and the fit follow the live-intelligence research code (``ml/model.py`` at commit
fd292eed: ``_logistic_matrix``, ``_fit_nonneg_logistic``), so v5 can be reproduced; the
advantage list is longer here. There is no intercept and every advantage changes sign when the
sides swap, so ``p(sapphire) = 1 - p(amber)`` exactly.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import minimize, minimize_scalar

TIME_CAP_MIN = 40.0
DAMAGE_OFFSET = 1000.0  # log((a + 1000) / (s + 1000)): damage counters start at 0
FORMAT = "winprob-lab/logistic/1"

Getter = Callable[[str], Any]


def _diff(key: str, scale: float = 1.0) -> Callable[[Getter], Any]:
    return lambda get: (get(f"amber_{key}") - get(f"sapphire_{key}")) / scale


def _lost(key: str) -> Callable[[Getter], Any]:
    # The opponent losing structures is an amber advantage.
    return lambda get: get(f"sapphire_{key}") - get(f"amber_{key}")


def _log_ratio(key: str, offset: float = 0.0) -> Callable[[Getter], Any]:
    return lambda get: np.log(
        np.maximum(get(f"amber_{key}") + offset, 1.0)
        / np.maximum(get(f"sapphire_{key}") + offset, 1.0)
    )


#: name -> (function of the state, monotone). A monotone advantage gets a coefficient >= 0.
ADVANTAGES: dict[str, tuple[Callable[[Getter], Any], bool]] = {
    # v5's ten, in v5's order
    "soul_lr": (_log_ratio("souls"), True),
    "soul_diff_k": (_diff("souls", 1000.0), True),
    "kill_diff": (_diff("kills"), True),
    "kill180_diff": (_diff("kills_180s"), True),
    "alive_diff": (_diff("alive"), True),
    "souls180_diff_k": (_diff("souls_180s", 1000.0), True),
    "guardian_adv": (_lost("guardians_lost"), True),
    "walker_adv": (_lost("walkers_lost"), True),
    "base_adv": (_lost("base_lost"), True),
    "mid_boss_diff": (_diff("mid_boss"), True),
    # C2: the base in three parts
    "barracks_adv": (_lost("barracks_lost"), True),
    "shrine_adv": (_lost("shrines_lost"), True),
    "patron_adv": (_lost("patron_lost"), True),
    # C3: player state, as ratios between the sides
    "level_lr": (_log_ratio("levels"), True),
    "health_lr": (_log_ratio("health"), True),
    "boss_dmg_lr": (_log_ratio("boss_damage", DAMAGE_OFFSET), True),
    "hero_dmg_lr": (_log_ratio("hero_damage", DAMAGE_OFFSET), False),
    # only for the tree diagnostic
    "taken_lr": (_log_ratio("damage_taken", DAMAGE_OFFSET), False),
    "heal_lr": (_log_ratio("healing", DAMAGE_OFFSET), False),
    "farm_lr": (_log_ratio("farm", 10.0), False),
    "denies_diff": (_diff("denies"), False),
    "assists_diff": (_diff("assists"), False),
    "creep_deaths_adv": (_lost("creep_deaths"), False),
}

V5 = (
    "soul_lr", "soul_diff_k", "kill_diff", "kill180_diff", "alive_diff", "souls180_diff_k",
    "guardian_adv", "walker_adv", "base_adv", "mid_boss_diff",
)  # fmt: skip
C2 = (*V5[:8], "barracks_adv", "shrine_adv", "patron_adv", "mid_boss_diff")
C3 = (*C2, "level_lr", "health_lr", "boss_dmg_lr", "hero_dmg_lr")
TREE = (*C3, "taken_lr", "heal_lr", "farm_lr", "denies_diff", "assists_diff", "creep_deaths_adv")
CANDIDATES: dict[str, tuple[str, ...]] = {"C1": V5, "C2": C2, "C3": C3}


def frame_getter(frame: pd.DataFrame) -> Getter:
    return lambda key: frame[key].to_numpy(dtype=float)


def time_weights(game_time_s: Any) -> tuple[Any, Any, Any]:
    """v5's three non-negative weights of ``v = min(minutes, 40) / 40``."""
    v = np.clip(np.asarray(game_time_s, dtype=float) / 60.0, 0.0, TIME_CAP_MIN) / TIME_CAP_MIN
    return 1.0 - v, v, 4.0 * v * (1.0 - v)


def advantages(get: Getter, names: Sequence[str]) -> np.ndarray:
    """Columns: the advantages ``names`` (rows x len(names))."""
    return np.column_stack(np.broadcast_arrays(*[ADVANTAGES[n][0](get) for n in names]))


def design(get: Getter, names: Sequence[str]) -> np.ndarray:
    """Each advantage times the three time weights, in ``names`` order (rows x 3 len(names))."""
    weights = time_weights(get("game_time_s"))
    columns = []
    for name in names:
        base = np.asarray(ADVANTAGES[name][0](get), dtype=float)
        columns.extend(base * w for w in weights)
    return np.column_stack(np.broadcast_arrays(*columns))


def sigmoid(z: Any) -> Any:
    return 1.0 / (1.0 + np.exp(-np.asarray(z, dtype=float)))


def fit_nonneg_logistic(
    x: np.ndarray, y: np.ndarray, weights: np.ndarray | None, c: float, nonneg: Sequence[bool]
) -> np.ndarray:
    """L2 logistic regression without intercept (L-BFGS-B); coefficients >= 0 where ``nonneg``.

    The loss is the weighted mean log loss plus ``|beta|^2 / (2 c n)`` (research definition).
    """
    w = np.ones(len(y)) if weights is None else np.asarray(weights, dtype=float)
    w = w / w.sum()
    sign = 2.0 * y - 1.0
    penalty = 1.0 / (2.0 * c * len(y))
    mask = np.asarray(nonneg, dtype=bool)

    def objective(beta: np.ndarray) -> tuple[float, np.ndarray]:
        margin = sign * (x @ beta)
        loss = float(w @ np.logaddexp(0.0, -margin)) + penalty * float(beta @ beta)
        grad = -(x.T @ (w * sign * sigmoid(-margin))) + 2.0 * penalty * beta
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


def platt_slope(z: np.ndarray, y: np.ndarray) -> float:
    """The ``a > 0`` minimising the log loss of ``sigmoid(a z)`` (no intercept: no side prior)."""
    sign = 2.0 * np.asarray(y, dtype=float) - 1.0

    def loss(log_a: float) -> float:
        return float(np.mean(np.logaddexp(0.0, -sign * np.exp(log_a) * z)))

    result = minimize_scalar(loss, bounds=(-3.0, 3.0), method="bounded", options={"xatol": 1e-10})
    return float(np.exp(result.x))


@dataclass(frozen=True)
class Logistic:
    """Fitted coefficients on scaled columns; ``score`` is the uncalibrated logit."""

    names: tuple[str, ...]
    coef: np.ndarray
    scale: np.ndarray
    info: Mapping[str, Any] = field(default_factory=dict)

    def score(self, frame: pd.DataFrame) -> np.ndarray:
        return (design(frame_getter(frame), self.names) / self.scale) @ self.coef

    def to_json(self, slope: float, extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
        return {
            "format": FORMAT,
            "advantage": list(self.names),
            "time_cap_min": TIME_CAP_MIN,
            "damage_offset": DAMAGE_OFFSET,
            "coef": [float(c) for c in self.coef],
            "scale": [float(s) for s in self.scale],
            "calibration": {"a": float(slope), "b": 0.0},
            "info": dict(self.info) | dict(extra or {}),
        }


def fit(
    frame: pd.DataFrame, names: Sequence[str], c: float, weights: np.ndarray | None = None
) -> Logistic:
    x = design(frame_getter(frame), names)
    scale = x.std(axis=0)
    scale[scale == 0] = 1.0
    nonneg = [ADVANTAGES[n][1] for n in names for _ in range(3)]
    coef = fit_nonneg_logistic(x / scale, frame["label"].to_numpy(dtype=float), weights, c, nonneg)
    return Logistic(tuple(names), coef, scale, {"C": c, "rows": len(frame)})


def load_v5(path: Path) -> tuple[Logistic, float]:
    """The shipped model's coefficients and its Night Shift Platt slope."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if tuple(data["advantage"]) != V5:
        raise ValueError("v5.json does not list the advantages this code expects")
    model = Logistic(V5, np.asarray(data["coef"], float), np.asarray(data["scale"], float))
    return model, float(data["calibration"]["a"])
