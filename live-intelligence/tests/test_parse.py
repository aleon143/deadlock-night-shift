import pytest

from dlns_live.vision.parse import (
    normalize_name,
    parse_clock,
    parse_match_id,
    parse_player_souls,
    parse_team_souls,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("9:32", 572),
        ("0:32", 32),
        ("14:32", 872),
        ("27:19", 1639),
        ("l4:3O", 870),  # OCR confusions of the HUD font
        ("9:72", None),  # seconds out of range
        ("932", None),
        ("", None),
        ("LOCK", None),
    ],
)
def test_parse_clock(text, expected):
    assert parse_clock(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("38", 38000),
        ("48kt", 48000),
        ("* 147k", 147000),
        ("191 W", 191000),
        ("3", 3000),
        ("152H", 152000),
        ("пля", None),
        ("", None),
    ],
)
def test_parse_team_souls(text, expected):
    assert parse_team_souls(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("600", 600),
        ("8.1k", 8100),
        ("8.11", 8100),  # the k read as a digit must not change the value
        ("7.8.", 7800),
        ("14lt", 14000),
        ("10K", 10000),
        ("13", 13000),
        ("999", 999),
        ("123.4", None),
        ("", None),
    ],
)
def test_parse_player_souls(text, expected):
    assert parse_player_souls(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("MATCH: 112691800", 112691800),
        ("MATCH 12741906", 12741906),
        ("MATCH: 127II3OG", None),  # too few digits survive: rejected, not repaired
        ("SERVER CPU: 52% (peak: 59%)", None),
        ("", None),
    ],
)
def test_parse_match_id(text, expected):
    assert parse_match_id(text) == expected


def test_normalize_name():
    assert normalize_name("MELEE CREEPS") == "meleecreeps"
    assert normalize_name(" New-Legacy! ") == "newlegacy"
