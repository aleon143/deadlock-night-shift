"""Reference scorer: a candidate's probability from its JSON file, in plain Python.

No numpy, no pandas: this is what the dashboard's ``src/dlns/winprob/model.py`` would have to
do for a model of format ``winprob-lab/logistic/1``. ``tests/test_scorer.py`` checks it against
the lab's vectorised code and against golden rows.

A state is a mapping with ``game_time_s`` and, per side (``amber_`` / ``sapphire_``), the
inputs the model's advantages need (see ``INPUTS``).
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

FORMAT = "winprob-lab/logistic/1"
State = Mapping[str, float]


def _diff(key: str, scale: float = 1.0) -> Callable[[State, float], float]:
    return lambda s, _: (s[f"amber_{key}"] - s[f"sapphire_{key}"]) / scale


def _lost(key: str) -> Callable[[State, float], float]:
    return lambda s, _: s[f"sapphire_{key}"] - s[f"amber_{key}"]


def _ratio(key: str, offset: bool = False) -> Callable[[State, float], float]:
    def value(s: State, damage_offset: float) -> float:
        add = damage_offset if offset else 0.0
        return math.log(max(s[f"amber_{key}"] + add, 1.0) / max(s[f"sapphire_{key}"] + add, 1.0))

    return value


#: advantage name -> (function, per-side input it reads)
ADVANTAGES: dict[str, tuple[Callable[[State, float], float], str]] = {
    "soul_lr": (_ratio("souls"), "souls"),
    "soul_diff_k": (_diff("souls", 1000.0), "souls"),
    "kill_diff": (_diff("kills"), "kills"),
    "kill180_diff": (_diff("kills_180s"), "kills_180s"),
    "alive_diff": (_diff("alive"), "alive"),
    "souls180_diff_k": (_diff("souls_180s", 1000.0), "souls_180s"),
    "guardian_adv": (_lost("guardians_lost"), "guardians_lost"),
    "walker_adv": (_lost("walkers_lost"), "walkers_lost"),
    "base_adv": (_lost("base_lost"), "base_lost"),
    "mid_boss_diff": (_diff("mid_boss"), "mid_boss"),
    "barracks_adv": (_lost("barracks_lost"), "barracks_lost"),
    "shrine_adv": (_lost("shrines_lost"), "shrines_lost"),
    "patron_adv": (_lost("patron_lost"), "patron_lost"),
    "level_lr": (_ratio("levels"), "levels"),
    "health_lr": (_ratio("health"), "health"),
    "boss_dmg_lr": (_ratio("boss_damage", offset=True), "boss_damage"),
    "hero_dmg_lr": (_ratio("hero_damage", offset=True), "hero_damage"),
}


class ModelError(ValueError):
    """The model file is malformed or does not fit this scorer."""


def load(path: Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    names = data.get("advantage")
    if data.get("format") != FORMAT or not isinstance(names, list):
        raise ModelError(f"unsupported model file {path}")
    unknown = [n for n in names if n not in ADVANTAGES]
    if unknown:
        raise ModelError(f"unknown advantages {unknown}")
    width = 3 * len(names)
    if len(data["coef"]) != width or len(data["scale"]) != width:
        raise ModelError("coef and scale need three values per advantage")
    if any(not math.isfinite(v) for v in (*data["coef"], *data["scale"])):
        raise ModelError("coefficients and scales must be finite")
    if any(s <= 0 for s in data["scale"]):
        raise ModelError("scales must be positive")
    cal = data["calibration"]
    if not (math.isfinite(cal["a"]) and cal["a"] > 0) or cal["b"] != 0.0:
        raise ModelError("need a positive Platt slope and no intercept (no side prior)")
    return data


def inputs(model: Mapping[str, Any]) -> tuple[str, ...]:
    """The per-side inputs the model reads (without the ``amber_`` / ``sapphire_`` prefix)."""
    return tuple(dict.fromkeys(ADVANTAGES[name][1] for name in model["advantage"]))


def score(model: Mapping[str, Any], state: State) -> float:
    """The uncalibrated logit: each advantage times three non-negative time weights."""
    cap = model["time_cap_min"]
    v = min(max(state["game_time_s"] / 60.0, 0.0), cap) / cap
    weights = (1.0 - v, v, 4.0 * v * (1.0 - v))
    total = 0.0
    index = 0
    for name in model["advantage"]:
        value = ADVANTAGES[name][0](state, model["damage_offset"])
        for weight in weights:
            total += value * weight / model["scale"][index] * model["coef"][index]
            index += 1
    return total


def p_amber(model: Mapping[str, Any], state: State) -> float:
    z = model["calibration"]["a"] * score(model, state)
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)
