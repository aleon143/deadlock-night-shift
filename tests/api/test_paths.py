"""Tests for decoding ``match_paths`` into world positions."""

from __future__ import annotations

import math
from typing import Any

import pytest
from pydantic import ValidationError

from dlns.api import MatchMetadata, MatchPaths, parse_match


def _paths(meta: MatchMetadata) -> MatchPaths:
    paths = meta.match_info.match_paths
    assert paths is not None
    return paths


def test_decoding_agrees_with_death_positions(matches: dict[int, MatchMetadata]) -> None:
    """Early deaths (independent world coordinates) lie on the decoded trail.

    Death times and trail samples can be offset by a second or two, so the closest sample in
    a short window around the death is compared.
    """
    checked = 0
    for meta in matches.values():
        paths = _paths(meta)
        for player in meta.match_info.players:
            for death in player.death_details:
                if death.game_time_s > 296:
                    continue
                t = death.game_time_s
                trail = paths.world_positions(player.player_slot, t - 2, t + 3)
                gap = min(math.dist(p, (death.death_pos.x, death.death_pos.y)) for p in trail)
                assert gap < 400, (meta.match_info.match_id, player.player_slot, t, gap)
                checked += 1
    assert checked >= 4


def test_world_positions_window_and_bounds(matches: dict[int, MatchMetadata]) -> None:
    paths = _paths(matches[152324662])
    path = paths.path_for(12)
    window = paths.world_positions(12, 60, 300)
    assert len(window) == 240
    assert all(path.x_min <= x <= path.x_max and path.y_min <= y <= path.y_max for x, y in window)
    assert len(paths.world_positions(12)) == len(path.x_pos)


def test_path_for_unknown_slot_raises(matches: dict[int, MatchMetadata]) -> None:
    with pytest.raises(KeyError):
        _paths(matches[152324662]).path_for(13)


def test_misaligned_trail_fails(raw_152324662: dict[str, Any]) -> None:
    raw_152324662["match_info"]["match_paths"]["paths"][0]["y_pos"].pop()
    with pytest.raises(ValidationError, match="same length"):
        parse_match(raw_152324662)


def test_null_match_paths_is_allowed(raw_152324662: dict[str, Any]) -> None:
    raw_152324662["match_info"]["match_paths"] = None
    assert parse_match(raw_152324662).match_info.match_paths is None
