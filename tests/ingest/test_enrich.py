"""Enrichment: match checks on the real fixture matches and modified copies, and the side check."""

from collections.abc import Callable
from typing import Any

import pytest
from ingest_helpers import fixture_payload, modified_payload

from dlns.api import MatchInfo, parse_match
from dlns.build.errors import BuildError
from dlns.build.rows import check_match_shape
from dlns.ingest.enrich import ArchivedRosterHistory, SideFlag, check_sides, enrich
from dlns.ingest.sides import Lineup
from dlns.registry.enums import GameStatus, Source
from dlns.registry.models import Game

APAC_MAP_1, APAC_MAP_2, WEEK_1 = 152324662, 152343093, 38787362


def game(match_id: int, amber: str | None = "auskr", sapphire: str | None = "team-focus") -> Game:
    return Game(
        game_key=f"test-m{match_id}",
        event_id="test",
        match_id=match_id,
        amber_team=amber,
        sapphire_team=sapphire,
        status=GameStatus.PENDING_API,
        source=Source.MANUAL,
    )


def match(match_id: int, change: Callable[[dict[str, Any]], None] | None = None) -> MatchInfo:
    raw = fixture_payload(match_id) if change is None else modified_payload(match_id, change)
    return parse_match(raw).match_info


def no_history() -> ArchivedRosterHistory:
    return ArchivedRosterHistory([], lambda _match_id: None)


def history_of(games: list[Game], matches: dict[int, MatchInfo]) -> ArchivedRosterHistory:
    def load(match_id: int) -> Lineup | None:
        return Lineup.of(matches[match_id]) if match_id in matches else None

    return ArchivedRosterHistory(games, load)


@pytest.mark.parametrize("match_id", [APAC_MAP_1, APAC_MAP_2, WEEK_1])
def test_real_fixture_matches_are_eligible(match_id: int) -> None:
    result = enrich(game(match_id), match(match_id), no_history())
    assert result.status is GameStatus.ELIGIBLE
    assert result.reason is None
    assert result.side_flag is None


def test_game_without_teams_is_eligible_no_sides() -> None:
    result = enrich(game(WEEK_1, None, None), match(WEEK_1), no_history())
    assert result.status is GameStatus.ELIGIBLE_NO_SIDES


def drop_player(info: dict[str, Any]) -> None:
    info["players"] = info["players"][:-1]
    info["match_paths"]["paths"] = info["match_paths"]["paths"][:-1]


def unranked(info: dict[str, Any]) -> None:
    info["match_mode"] = 1


def street_brawl(info: dict[str, Any]) -> None:
    info["game_mode"] = 4


def other_id(info: dict[str, Any]) -> None:
    info["match_id"] = 1


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (unranked, "match mode is Unranked (1)"),
        (street_brawl, "game mode is StreetBrawl (4)"),
        (other_id, f"API returned match 1 for match_id {APAC_MAP_1}"),
    ],
)
def test_failing_matches_are_rejected_with_the_reason(
    change: Callable[[dict[str, Any]], None], expected: str
) -> None:
    result = enrich(game(APAC_MAP_1), match(APAC_MAP_1, change), no_history())
    assert result.status is GameStatus.REJECTED
    assert result.reason is not None
    assert result.reason.startswith("not a Normal private lobby: ")
    assert expected in result.reason


def duplicate_hero(info: dict[str, Any]) -> None:
    info["players"][1]["hero_id"] = info["players"][0]["hero_id"]


def seven_against_five(info: dict[str, Any]) -> None:
    next(p for p in info["players"] if p["team"] == 0)["team"] = 1


def repeated_account(info: dict[str, Any]) -> None:
    info["players"][1]["account_id"] = info["players"][0]["account_id"]


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (duplicate_hero, "duplicate hero id "),
        (seven_against_five, "expected 6 players per side, found 5 amber and 7 sapphire"),
        (repeated_account, "duplicate account id "),
        (drop_player, "expected 6 players per side, found "),
    ],
)
def test_lineups_the_build_would_refuse_are_rejected(
    change: Callable[[dict[str, Any]], None], expected: str
) -> None:
    """Regression: these passed enrichment, became eligible and then stopped every build."""
    changed = match(APAC_MAP_1, change)
    result = enrich(game(APAC_MAP_1), changed, no_history())
    assert result.status is GameStatus.REJECTED
    assert result.reason is not None
    assert result.reason.startswith("unusable lineup: ")
    assert expected in result.reason
    with pytest.raises(BuildError):
        check_match_shape(changed, "test-g1")


@pytest.mark.parametrize("match_id", [APAC_MAP_1, APAC_MAP_2, WEEK_1])
def test_what_enrichment_accepts_the_build_accepts(match_id: int) -> None:
    check_match_shape(match(match_id), "test-g1")


def test_lobby_and_lineup_problems_are_both_listed() -> None:
    def both(info: dict[str, Any]) -> None:
        unranked(info)
        duplicate_hero(info)

    result = enrich(game(APAC_MAP_1), match(APAC_MAP_1, both), no_history())
    assert result.reason is not None
    assert "match mode is Unranked (1); unusable lineup: duplicate hero id" in result.reason


def test_every_failed_check_is_listed() -> None:
    def everything(info: dict[str, Any]) -> None:
        unranked(info)
        street_brawl(info)

    result = enrich(game(APAC_MAP_1), match(APAC_MAP_1, everything), no_history())
    assert result.reason is not None
    assert "match mode" in result.reason
    assert "game mode" in result.reason


def test_unknown_codes_are_named_unknown() -> None:
    def future_mode(info: dict[str, Any]) -> None:
        info["match_mode"] = 42

    result = enrich(game(APAC_MAP_1), match(APAC_MAP_1, future_mode), no_history())
    assert result.reason is not None
    assert "match mode is unknown (42)" in result.reason


def test_lineup_splits_players_by_side() -> None:
    lineup = Lineup.of(match(APAC_MAP_1))
    assert len(lineup.amber) == len(lineup.sapphire) == 6
    assert 24362522 in lineup.amber
    assert 257532919 in lineup.sapphire


@pytest.fixture
def apac_history() -> ArchivedRosterHistory:
    """Map 1 of the APAC final, registered with AUSKR on amber (as the broadcast shows)."""
    return history_of([game(APAC_MAP_1)], {APAC_MAP_1: match(APAC_MAP_1)})


def test_consistent_sides_are_not_flagged(apac_history: ArchivedRosterHistory) -> None:
    result = enrich(game(APAC_MAP_2), match(APAC_MAP_2), apac_history)
    assert result.status is GameStatus.ELIGIBLE
    assert result.side_flag is None


def test_swapped_sides_are_flagged_not_fixed(apac_history: ArchivedRosterHistory) -> None:
    swapped = game(APAC_MAP_2, amber="team-focus", sapphire="auskr")
    result = enrich(swapped, match(APAC_MAP_2), apac_history)
    assert result.status is GameStatus.ELIGIBLE
    assert result.side_flag == SideFlag(
        swapped.game_key,
        APAC_MAP_2,
        "sides look swapped: 12 known players support auskr on amber and team-focus on "
        "sapphire, 0 the registry's sides (clear-cut: `dlns ingest reenrich` swaps them)",
    )


def test_confirmed_sides_are_not_flagged(apac_history: ArchivedRosterHistory) -> None:
    swapped = game(APAC_MAP_2, amber="team-focus", sapphire="auskr")
    confirmed = swapped.model_copy(update={"note": "sides confirmed on the VOD"})
    assert enrich(confirmed, match(APAC_MAP_2), apac_history).side_flag is None


def test_only_earlier_games_count_as_history() -> None:
    """Map 2 started after map 1, so it says nothing about map 1's sides."""
    history = history_of([game(APAC_MAP_2)], {APAC_MAP_2: match(APAC_MAP_2)})
    swapped = game(APAC_MAP_1, amber="team-focus", sapphire="auskr")
    assert enrich(swapped, match(APAC_MAP_1), history).side_flag is None


def test_one_team_with_history_is_enough_to_flag() -> None:
    history = history_of([game(APAC_MAP_1, "auskr", "other-team")], {APAC_MAP_1: match(APAC_MAP_1)})
    swapped = game(APAC_MAP_2, amber="team-focus", sapphire="auskr")
    flag = check_sides(swapped, Lineup.of(match(APAC_MAP_2)), history)
    assert flag is not None
    assert flag.message.startswith("sides look swapped: 6 known players support auskr on amber")


def test_unloadable_history_gives_no_evidence() -> None:
    history = ArchivedRosterHistory([game(APAC_MAP_1)], lambda _match_id: None)
    swapped = game(APAC_MAP_2, amber="team-focus", sapphire="auskr")
    assert enrich(swapped, match(APAC_MAP_2), history).side_flag is None


def test_history_lineups_are_loaded_once() -> None:
    calls: list[int] = []
    map_1 = Lineup.of(match(APAC_MAP_1))

    def load(match_id: int) -> Lineup:
        calls.append(match_id)
        return map_1

    history = ArchivedRosterHistory([game(APAC_MAP_1)], load)
    assert len(history.recent("auskr", before=map_1.start_time + 1)) == 1
    assert len(history.recent("team-focus", before=map_1.start_time + 1)) == 1
    assert calls == [APAC_MAP_1]
