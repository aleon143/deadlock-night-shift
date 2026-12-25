from __future__ import annotations

import importlib.util
import math
import sys
from typing import Any

import numpy as np
import pandas as pd
import pytest

from winprob_lab import model
from winprob_lab.features import snapshot_rows, swap_payload
from winprob_lab.paths import REPO_ROOT

V5_JSON = REPO_ROOT / "src" / "dlns" / "winprob" / "v5.json"


def _frame(payload: dict[str, Any]) -> pd.DataFrame:
    return pd.DataFrame(snapshot_rows(payload))


def _toy(names: tuple[str, ...], seed: int = 0) -> model.Logistic:
    rng = np.random.default_rng(seed)
    return model.Logistic(names, rng.uniform(0.0, 0.5, 3 * len(names)), np.ones(3 * len(names)))


@pytest.mark.parametrize("names", [model.V5, model.C2, model.C3, model.TREE])
def test_side_swap_gives_one_minus_p(match_payload: dict[str, Any], names: tuple[str, ...]) -> None:
    toy = _toy(names)
    p = model.sigmoid(1.3 * toy.score(_frame(match_payload)))
    q = model.sigmoid(1.3 * toy.score(_frame(swap_payload(match_payload))))
    assert np.allclose(p + q, 1.0, atol=1e-12)
    assert not np.allclose(p, 0.5)


def test_hand_computed_score() -> None:
    # One row at 20:00 (v = 0.5: weights 0.5, 0.5, 1.0), 60k against 50k souls, all else equal.
    state = {f"{side}_{key}": 0.0 for side in ("amber", "sapphire") for key in (
        "souls_180s", "kills", "kills_180s", "alive", "guardians_lost", "walkers_lost",
        "base_lost", "mid_boss",
    )}  # fmt: skip
    state |= {"game_time_s": 1200.0, "amber_souls": 60000.0, "sapphire_souls": 50000.0}
    coef = np.zeros(30)
    coef[0:3] = (1.0, 2.0, 3.0)  # soul_lr
    coef[3:6] = (0.1, 0.0, 0.2)  # soul_diff_k
    scale = np.ones(30)
    scale[0:3] = 2.0
    z = model.Logistic(model.V5, coef, scale).score(pd.DataFrame([state]))[0]
    lr = math.log(60000 / 50000)
    expected = lr * (0.5 * 1 + 0.5 * 2 + 1.0 * 3) / 2.0 + 10.0 * (0.5 * 0.1 + 1.0 * 0.2)
    assert z == pytest.approx(expected, abs=1e-12)


def test_monotone_advantages_never_lower_the_score(match_payload: dict[str, Any]) -> None:
    frame = _frame(match_payload)
    toy = _toy(model.C2)
    base = toy.score(frame)
    for key in ("amber_souls", "amber_kills", "amber_alive", "sapphire_shrines_lost",
                "sapphire_patron_lost", "amber_mid_boss"):  # fmt: skip
        assert (toy.score(frame.assign(**{key: frame[key] + 1.0})) >= base).all(), key


def test_fit_respects_the_sign_constraints() -> None:
    rng = np.random.default_rng(1)
    x = rng.normal(size=(400, 3))
    y = (rng.random(400) < model.sigmoid(x @ np.array([1.0, -1.0, -1.0]))).astype(float)
    coef = model.fit_nonneg_logistic(x, y, None, 1.0, [True, True, False])
    assert coef[0] > 0.5
    assert coef[1] == 0.0  # would be negative, held at the bound
    assert coef[2] < -0.5  # unconstrained


def test_platt_slope_recovers_a_known_slope() -> None:
    rng = np.random.default_rng(2)
    z = rng.normal(size=20000)
    y = (rng.random(20000) < model.sigmoid(1.5 * z)).astype(float)
    assert model.platt_slope(z, y) == pytest.approx(1.5, abs=0.08)


def _dashboard_model() -> Any:
    path = REPO_ROOT / "src" / "dlns" / "winprob" / "model.py"
    spec = importlib.util.spec_from_file_location("dashboard_winprob_model", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_v5_matches_the_dashboard_code(match_payload: dict[str, Any]) -> None:
    """B0 in the lab is the shipped model: same probabilities as ``src/dlns/winprob``."""
    dashboard = _dashboard_model()
    frozen = dashboard.FrozenModel.load(V5_JSON)
    lab, slope = model.load_v5(V5_JSON)
    frame = _frame(match_payload)
    ours = model.sigmoid(slope * lab.score(frame))
    theirs = [frozen.p_amber(row) for row in frame.to_dict("records")]
    assert np.allclose(ours, theirs, atol=1e-12)
