"""The frozen model: loading rules, hand-computed score, symmetry and monotonicity."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest

from dlns.winprob.model import (
    ADVANTAGE,
    DEFAULT_MODEL,
    FEATURES,
    FrozenModel,
    ModelError,
    advantages,
)


def _state(**changes: float) -> dict[str, float]:
    """An even game at 12:00 (every advantage 0), with ``changes`` applied."""
    state = dict.fromkeys(FEATURES, 0.0)
    state.update(
        game_time_s=720.0,
        amber_souls=40_000.0,
        sapphire_souls=40_000.0,
        amber_alive=6.0,
        sapphire_alive=6.0,
    )
    state.update(changes)
    return state


def _swap(state: dict[str, float]) -> dict[str, float]:
    swapped = dict(state)
    for key, value in state.items():
        if key.startswith("amber_"):
            swapped["sapphire_" + key[6:]] = value
        elif key.startswith("sapphire_"):
            swapped["amber_" + key[9:]] = value
    return swapped


def _write(tmp_path: Path, **changes: Any) -> Path:
    data = json.loads(DEFAULT_MODEL.read_text(encoding="utf-8")) | changes
    path = tmp_path / "model.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def model() -> FrozenModel:
    return FrozenModel.load()


def test_shipped_model_is_v5(model: FrozenModel) -> None:
    assert (model.name, model.version) == ("v5", "v5+14d4c965-bfcb9e40")
    assert model.prior_amber == 0.5


def test_even_game_is_a_coin_flip(model: FrozenModel) -> None:
    assert model.p_amber(_state()) == 0.5


def test_score_by_hand(model: FrozenModel) -> None:
    """Two more kills for amber at 12:00: only ``kill_diff`` is non-zero (k = 2 in ADVANTAGE)."""
    state = _state(amber_kills=2.0)
    v = 12.0 / 40.0  # minutes over the 40-minute cap
    k = ADVANTAGE.index("kill_diff")
    columns = (2.0 * (1 - v), 2.0 * v, 2.0 * 4 * v * (1 - v))
    expected = sum(
        col / model.scale[3 * k + i] * model.coef[3 * k + i] for i, col in enumerate(columns)
    )
    assert model.score(state) == pytest.approx(expected, rel=1e-12)
    assert model.p_amber(state) == pytest.approx(1 / (1 + math.exp(-model.cal_a * expected)))


def test_advantages_by_hand() -> None:
    state = _state(
        amber_souls=50_000.0,
        amber_kills=7.0,
        sapphire_kills=3.0,
        sapphire_alive=4.0,
        amber_souls_180s=6_000.0,
        sapphire_souls_180s=4_500.0,
        sapphire_guardians_lost=2.0,
        amber_walkers_lost=1.0,
        sapphire_base_lost=1.0,
        sapphire_mid_boss=1.0,
    )
    assert advantages(state) == pytest.approx(
        (math.log(50_000 / 40_000), 10.0, 4.0, 0.0, 2.0, 1.5, 2.0, -1.0, 1.0, -1.0)
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"amber_souls": 47_000.0, "amber_kills": 5.0, "sapphire_alive": 3.0},
        {"game_time_s": 2_700.0, "sapphire_walkers_lost": 2.0, "sapphire_mid_boss": 1.0},
        {"game_time_s": 180.0, "sapphire_souls": 9_000.0, "amber_souls": 8_000.0},
    ],
)
def test_swapping_sides_gives_the_complement(model: FrozenModel, changes: dict[str, float]) -> None:
    state = _state(**changes)
    assert model.p_amber(_swap(state)) == pytest.approx(1 - model.p_amber(state), abs=1e-12)


@pytest.mark.parametrize("minutes", [3, 12, 25, 40, 60])
def test_more_souls_never_lowers_the_probability(model: FrozenModel, minutes: int) -> None:
    probabilities = [
        model.p_amber(_state(game_time_s=60.0 * minutes, amber_souls=40_000.0 + lead))
        for lead in range(-20_000, 20_001, 2_500)
    ]
    assert probabilities == sorted(probabilities)


def test_rejects_a_negative_coefficient(tmp_path: Path) -> None:
    coef = json.loads(DEFAULT_MODEL.read_text(encoding="utf-8"))["coef"]
    coef[0] = -0.1
    with pytest.raises(ModelError, match="coefficients"):
        FrozenModel.load(_write(tmp_path, coef=coef))


def test_rejects_a_side_prior(tmp_path: Path) -> None:
    with pytest.raises(ModelError, match="side prior"):
        FrozenModel.load(_write(tmp_path, calibration={"a": 1.3, "b": 0.2}))


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"format": "other/1"}, "unsupported format"),
        ({"advantage": list(reversed(ADVANTAGE))}, "derived features"),
        ({"window_s": 120}, "feature windows"),
        ({"coef": [1.0]}, "expected a list of 30"),
    ],
)
def test_rejects_a_mismatched_file(tmp_path: Path, changes: dict[str, Any], message: str) -> None:
    with pytest.raises(ModelError, match=message):
        FrozenModel.load(_write(tmp_path, **changes))
