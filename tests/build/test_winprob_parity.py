"""The dashboard's win probability reproduces the research model on the real fixture matches.

``tests/fixtures/winprob/golden.json`` holds, for each fixture payload, the model inputs and
p(amber) the research code (``dlns_live``) computed at every snapshot (``tools/winprob_golden.py``).
Here the same payloads go through ``build`` into the database; the inputs read back from it and
the frozen model must give the same numbers.
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest

from dlns.winprob.model import FrozenModel
from dlns.winprob.moments import series
from dlns.winprob.timeline import Timeline, iter_states, load_timelines

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = json.loads((ROOT / "tests/fixtures/winprob/golden.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def timelines(built_path: Path) -> dict[int, Timeline]:
    con = duckdb.connect(str(built_path), read_only=True)
    try:
        loaded = load_timelines(con)
    finally:
        con.close()
    out = {m: t for m, t in loaded.items() if isinstance(t, Timeline)}
    assert set(out) == {int(m) for m in GOLDEN["matches"]}, loaded
    return out


def test_golden_was_made_with_the_frozen_model() -> None:
    assert GOLDEN["model_version"] == FrozenModel.load().version


@pytest.mark.parametrize("match_id", sorted(int(m) for m in GOLDEN["matches"]))
def test_inputs_match_the_research_features(timelines: dict[int, Timeline], match_id: int) -> None:
    expected = [row["features"] for row in GOLDEN["matches"][str(match_id)]]
    assert [state for _, state in iter_states(timelines[match_id])] == expected


@pytest.mark.parametrize("match_id", sorted(int(m) for m in GOLDEN["matches"]))
def test_probabilities_match_the_research_model(
    timelines: dict[int, Timeline], match_id: int
) -> None:
    expected = [row["p_amber"] for row in GOLDEN["matches"][str(match_id)]]
    points = series(FrozenModel.load(), timelines[match_id])
    assert (points[0].t_s, points[0].p_amber) == (0, 0.5)
    assert [p.p_amber for p in points[1:]] == pytest.approx(expected, abs=1e-12)
