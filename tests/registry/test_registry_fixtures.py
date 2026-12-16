"""The hand-written registry for the dlns-stats excerpt is valid and agrees with the excerpt."""

import json
from collections.abc import Iterator
from typing import Any

import pytest
from registry_helpers import FIXTURE_REGISTRY, FIXTURES, errors, issues_in

from dlns.registry import IssueCode, load_registry
from dlns.registry.enums import GameStatus
from dlns.registry.models import Game


def excerpt_match_ids() -> Iterator[int]:
    feed: dict[str, Any] = json.loads((FIXTURES / "matches_excerpt.json").read_text())
    for series in feed["series"]:
        for week in series["weeks"]:
            for game in week["games"]:
                if "match_id" in game:
                    yield game["match_id"]
                for match in game.get("matches", []):
                    yield match["match_id"]


@pytest.fixture(scope="module")
def games() -> dict[str, Game]:
    return {row.value.game_key: row.value for row in load_registry(FIXTURE_REGISTRY).games}


def test_fixture_registry_has_no_errors() -> None:
    issues = issues_in(FIXTURE_REGISTRY)
    assert errors(issues) == []
    assert {i.code for i in issues} == {IssueCode.GAME_NUMBER_GAP, IssueCode.FORFEIT_WITHOUT_AWARD}


def test_every_real_match_id_appears_exactly_once(games: dict[str, Game]) -> None:
    feed_ids = list(excerpt_match_ids())
    real = {i for i in feed_ids if i > 0}
    stored = [g.match_id for g in games.values() if g.match_id is not None]
    assert sorted(stored) == sorted(real)
    assert feed_ids.count(85822371) == 2  # flat and nested in the feed, one game here


def test_placeholders_are_games_without_match_id(games: dict[str, Game]) -> None:
    placeholders = sum(1 for i in excerpt_match_ids() if i < 0)
    without_id = [g for g in games.values() if g.match_id is None]
    assert len(without_id) == placeholders == 5
    assert {g.status for g in without_id} == {GameStatus.FORFEIT, GameStatus.UNAVAILABLE}


def test_week_40_forfeits(games: dict[str, Game]) -> None:
    forfeits = [g for g in games.values() if g.status is GameStatus.FORFEIT]
    assert {g.game_key for g in forfeits} == {"ns-week-40-na-finals-g1", "ns-week-40-na-finals-g2"}


def test_week_46_unflagged_placeholders_await_review(games: dict[str, Game]) -> None:
    for number in (1, 2):
        game = games[f"ns-week-46-na-qualifier-g{number}"]
        assert game.status is GameStatus.UNAVAILABLE
        assert game.note is not None
        assert game.note.startswith("REVIEW")


def test_week_57_unavailable_game_beside_a_played_one(games: dict[str, Game]) -> None:
    assert games["ns-week-57-na-finals-g1"].match_id == 107383018
    assert games["ns-week-57-na-finals-g2"].status is GameStatus.UNAVAILABLE


def test_flat_record_is_an_ungrouped_game(games: dict[str, Game]) -> None:
    game = games["open-1-m85619599"]
    assert (game.series_id, game.game_number, game.amber_team) == (None, None, None)


def test_on_stream_series_with_only_game_3(games: dict[str, Game]) -> None:
    game = games["open-1-on-stream-lowkey-w-floormen-g3"]
    assert (game.match_id, game.game_number) == (85835174, 3)
