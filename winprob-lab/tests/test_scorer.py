from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from winprob_lab import model, scorer
from winprob_lab.features import snapshot_rows, swap_payload
from winprob_lab.paths import LAB_ROOT

GOLDEN = LAB_ROOT / "models" / "golden.json"


def _toy_file(tmp_path: Path, names: tuple[str, ...]) -> tuple[Path, model.Logistic]:
    rng = np.random.default_rng(5)
    width = 3 * len(names)
    fitted = model.Logistic(names, rng.uniform(-0.2, 0.6, width), rng.uniform(0.5, 2.0, width))
    path = tmp_path / "toy.json"
    path.write_text(json.dumps(fitted.to_json(1.37)))
    return path, fitted


@pytest.mark.parametrize("names", [model.V5, model.C2, model.C3])
def test_plain_scorer_equals_the_vectorised_model(
    tmp_path: Path, match_payload: dict[str, Any], names: tuple[str, ...]
) -> None:
    path, fitted = _toy_file(tmp_path, names)
    loaded = scorer.load(path)
    rows = snapshot_rows(match_payload) + snapshot_rows(swap_payload(match_payload))
    expected = model.sigmoid(1.37 * fitted.score(pd.DataFrame(rows)))
    got = [scorer.p_amber(loaded, row) for row in rows]
    assert np.allclose(got, expected, atol=1e-12)
    half = len(rows) // 2
    assert np.allclose(np.array(got[:half]) + np.array(got[half:]), 1.0, atol=1e-12)


def test_inputs_lists_what_the_model_reads(tmp_path: Path) -> None:
    path, _ = _toy_file(tmp_path, model.C2)
    assert scorer.inputs(scorer.load(path)) == (
        "souls", "kills", "kills_180s", "alive", "souls_180s", "guardians_lost", "walkers_lost",
        "barracks_lost", "shrines_lost", "patron_lost", "mid_boss",
    )  # fmt: skip


@pytest.mark.parametrize(
    "change",
    [
        {"format": "other"},
        {"advantage": ["soul_lr", "team_elo"]},
        {"calibration": {"a": 1.0, "b": 0.1}},
        {"calibration": {"a": -1.0, "b": 0.0}},
        {"coef": [0.0]},
    ],
)
def test_loader_rejects_bad_files(tmp_path: Path, change: dict[str, Any]) -> None:
    path, _ = _toy_file(tmp_path, model.V5)
    path.write_text(json.dumps(json.loads(path.read_text()) | change))
    with pytest.raises(scorer.ModelError):
        scorer.load(path)


def test_golden_rows() -> None:
    """Frozen input/output rows of the delivered model file (written by ``make_golden``)."""
    if not GOLDEN.exists():
        pytest.skip("no candidate was delivered, so there is no golden file")
    golden = json.loads(GOLDEN.read_text())
    loaded = scorer.load(LAB_ROOT / "models" / golden["model_file"])
    assert len(golden["rows"]) >= 20
    for row in golden["rows"]:
        assert scorer.p_amber(loaded, row["state"]) == pytest.approx(row["p_amber"], abs=1e-12)
