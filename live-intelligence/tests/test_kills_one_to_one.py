"""`scripts/kills_one_to_one.py` on synthetic payloads (label_source = synthetic)."""

import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "kills_one_to_one", Path(__file__).parents[1] / "scripts" / "kills_one_to_one.py"
)
k121 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(k121)


def payload(details_b):
    return {
        "players": [
            {"player_slot": 1, "team": 0, "death_details": [{"game_time_s": 300}]},
            {"player_slot": 2, "team": 1, "death_details": details_b},
        ]
    }


def test_deaths_are_listed_by_time_and_side():
    assert k121.api_deaths(payload([{"game_time_s": 120}])) == [(120, "sapphire"), (300, "amber")]
    assert k121.api_deaths(payload([])) == [(300, "amber")]


@pytest.mark.parametrize("missing", [None, "x"])
def test_unavailable_death_details_are_refused(missing):
    with pytest.raises(ValueError, match="death_details"):
        k121.api_deaths(payload(missing))


def test_absent_key_is_refused():
    p = payload([])
    del p["players"][1]["death_details"]
    with pytest.raises(ValueError):
        k121.api_deaths(p)
