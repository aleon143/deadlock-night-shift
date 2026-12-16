"""Tests for the fixture trimmer ``dlns.api.trim``."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from dlns.api import parse_match
from dlns.api.trim import PATH_SAMPLES_KEPT, main, trim_payload


def _raw_payload() -> dict[str, Any]:
    snapshot = {"time_stamp_s": 0, "gold_sources": [1], "custom_user_stats": [2], "net_worth": 1}
    return {
        "banned_hero_ids": [],
        "match_info": {
            "match_id": 1,
            "damage_matrix": {"big": True},
            "custom_user_stats": [],
            "players": [
                {
                    "player_slot": 1,
                    "items": [1],
                    "pings": [2],
                    "accolades": [],
                    "kills": 3,
                    "stats": [
                        {**snapshot, "time_stamp_s": t} for t in (180, 900, 1200, 1500, 1600)
                    ],
                }
            ],
            "match_paths": {
                "interval_s": 1.0,
                "paths": [
                    {
                        "player_slot": 1,
                        "x_min": -1.0,
                        "x_pos": list(range(500)),
                        "y_pos": list(range(500)),
                        "health": [1] * 500,
                        "combat_type": [0],
                        "move_type": [0],
                    }
                ],
            },
        },
    }


def test_trim_drops_bulky_sections_and_keeps_modelled_fields() -> None:
    raw = _raw_payload()
    original = copy.deepcopy(raw)
    trimmed = trim_payload(raw)
    assert raw == original, "input must not be mutated"
    info = trimmed["match_info"]
    assert "damage_matrix" not in info
    assert "custom_user_stats" not in info
    player = info["players"][0]
    assert player.keys() == {"player_slot", "kills", "stats"}
    assert [s["time_stamp_s"] for s in player["stats"]] == [180, 900, 1600]
    assert all(s.keys() == {"time_stamp_s", "net_worth"} for s in player["stats"])
    path = info["match_paths"]["paths"][0]
    assert path.keys() == {"player_slot", "x_min", "x_pos", "y_pos"}
    assert path["x_pos"] == list(range(PATH_SAMPLES_KEPT))
    assert trimmed["banned_hero_ids"] == []


def test_trim_tolerates_null_paths() -> None:
    raw = _raw_payload()
    raw["match_info"]["match_paths"] = None
    assert trim_payload(raw)["match_info"]["match_paths"] is None


def test_committed_fixtures_are_trim_outputs(fixture_dir: Path) -> None:
    """Re-trimming a fixture is a no-op, so fixtures were produced by the trimmer."""
    for path in sorted(fixture_dir.glob("*.json")):
        data = json.loads(path.read_bytes())
        assert trim_payload(data) == data, path.name
        parse_match(data)


def test_cli_writes_compact_sorted_json(tmp_path: Path, fixture_dir: Path) -> None:
    source = fixture_dir / "38787362.json"
    target = tmp_path / "out.json"
    assert main([str(source), str(target)]) == 0
    assert target.read_text(encoding="utf-8") == source.read_text(encoding="utf-8")


def test_cli_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 2
    assert "usage" in capsys.readouterr().err
