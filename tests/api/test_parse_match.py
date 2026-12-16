"""Tests for ``dlns.api.parse_match`` and the metadata models."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pydantic import ValidationError

from dlns.api import MatchMetadata, parse_match


def test_fixtures_parse_with_twelve_players(matches: dict[int, MatchMetadata]) -> None:
    for match_id, meta in matches.items():
        info = meta.match_info
        assert info.match_id == match_id
        assert sorted(p.player_slot for p in info.players) == list(range(1, 13))
        assert {p.team for p in info.players if p.player_slot <= 6} == {0}
        assert {p.team for p in info.players if p.player_slot > 6} == {1}
        assert len(info.objectives) == 26


def test_match_info_values_152324662(matches: dict[int, MatchMetadata]) -> None:
    info = matches[152324662].match_info
    assert (info.start_time, info.duration_s, info.winning_team) == (1796985097, 2591, 1)
    assert (info.match_mode, info.game_mode) == (2, 1)
    assert [(m.team_killed, m.team_claimed, m.destroyed_time_s) for m in info.mid_boss] == [
        (0, 0, 1115),
        (0, 0, 1691),
        (1, 1, 2068),
        (1, 1, 2436),
    ]
    assert [p.pause_duration_s for p in info.match_pauses] == [0, 240, 0, 10]


def test_bytes_str_and_mapping_inputs_agree(raw_152324662: dict[str, Any]) -> None:
    text = json.dumps(raw_152324662)
    from_mapping = parse_match(raw_152324662)
    assert parse_match(text) == from_mapping
    assert parse_match(text.encode()) == from_mapping


def test_unknown_fields_are_ignored(raw_152324662: dict[str, Any]) -> None:
    raw_152324662["future_top_level"] = 1
    raw_152324662["match_info"]["future_field"] = {"nested": True}
    raw_152324662["match_info"]["players"][0]["future_player_field"] = [1, 2]
    raw_152324662["match_info"]["objectives"][0]["future_objective_field"] = "x"
    assert parse_match(raw_152324662).match_info.match_id == 152324662


@pytest.mark.parametrize(
    ("container", "key"),
    [
        (("match_info",), "duration_s"),
        (("match_info",), "winning_team"),
        (("match_info", "players", 0), "kills"),
        (("match_info", "players", 0), "abandon_match_time_s"),
        (("match_info", "players", 0, "stats", 0), "net_worth"),
        (("match_info", "objectives", 0), "team_objective_id"),
        (("match_info", "match_paths"), "x_resolution"),
    ],
)
def test_missing_required_field_fails(
    raw_152324662: dict[str, Any], container: tuple[str | int, ...], key: str
) -> None:
    node: Any = raw_152324662
    for step in container:
        node = node[step]
    del node[key]
    with pytest.raises(ValidationError, match=key):
        parse_match(raw_152324662)


def test_nullable_field_accepts_null_but_not_wrong_type(raw_152324662: dict[str, Any]) -> None:
    player = raw_152324662["match_info"]["players"][0]
    player["abandon_match_time_s"] = None
    assert not parse_match(raw_152324662).match_info.players[0].abandoned
    player["kills"] = "3"
    with pytest.raises(ValidationError, match="kills"):
        parse_match(raw_152324662)


def test_team_outside_zero_one_fails(raw_152324662: dict[str, Any]) -> None:
    raw_152324662["match_info"]["players"][0]["team"] = 2
    with pytest.raises(ValidationError, match="team"):
        parse_match(raw_152324662)


def test_duplicate_player_slot_fails(raw_152324662: dict[str, Any]) -> None:
    players = raw_152324662["match_info"]["players"]
    players[1]["player_slot"] = players[0]["player_slot"]
    with pytest.raises(ValidationError, match="duplicate player_slot"):
        parse_match(raw_152324662)


def test_player_in_slot(matches: dict[int, MatchMetadata]) -> None:
    info = matches[152324662].match_info
    assert info.player_in_slot(12).hero_id == 67
    with pytest.raises(KeyError):
        info.player_in_slot(13)


def test_objective_destroyed_flag(matches: dict[int, MatchMetadata]) -> None:
    objectives = matches[152324662].match_info.objectives
    assert sum(o.destroyed for o in objectives) == 20
    assert all(o.destroyed == (o.destroyed_time_s > 0) for o in objectives)
