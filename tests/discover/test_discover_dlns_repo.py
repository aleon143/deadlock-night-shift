"""The repository feed adapter on the saved excerpt: both record shapes and placeholders."""

import copy
from typing import Any

import httpx
import pytest

from dlns.discover.candidate import Candidate
from dlns.discover.dlns_repo import (
    PINNED_COMMIT,
    Feed,
    FeedError,
    candidates_from_feed,
    fetch_feed,
    raw_url,
)
from dlns.domain.sides import Side
from dlns.registry.enums import (
    EventKind,
    GameStatus,
    Region,
    SeriesFormat,
    SeriesStatus,
    Source,
    Stage,
)


def by_ref(candidates: list[Candidate], suffix: str) -> Candidate:
    found = [c for c in candidates if c.source_ref.endswith(suffix)]
    assert len(found) == 1, f"{suffix} matched {len(found)} candidates"
    return found[0]


def test_every_record_of_the_excerpt_becomes_one_candidate(
    feed_candidates: list[Candidate],
) -> None:
    # 2 + 2 + 2 + 2 nested weekly games, 2 flat records, 2 + 1 nested Open 1 games.
    assert len(feed_candidates) == 13
    assert {c.source for c in feed_candidates} == {Source.DLNS_REPO}


def test_nested_weekly_record_carries_teams_side_stage_and_region(
    feed_candidates: list[Candidate],
) -> None:
    game = by_ref(feed_candidates, "/series/0/weeks/0/games/0/matches/1")
    assert game.match_id == 38788265
    assert game.game_number == 2
    assert game.status is GameStatus.PENDING_API
    assert game.event.event_id == "ns-week-01"
    assert game.event.kind is EventKind.WEEK
    assert game.series is not None
    assert (game.series.team_a, game.series.team_b) == ("Hydra Nation", "PKP")
    assert game.series.region is Region.NA
    assert game.series.stage is Stage.FINALS
    assert game.series.status is SeriesStatus.COMPLETED
    assert game.vod == "https://www.youtube.com/watch?v=O6CLG-6Vufw"


def test_team_a_side_zero_is_amber_and_one_is_sapphire(
    feed_candidates: list[Candidate],
) -> None:
    assert by_ref(feed_candidates, "/weeks/0/games/0/matches/0").team_a_side is Side.AMBER
    # Week 57, game 1: POPPERS' PUPILS (team_a) has team_a_side 1.
    assert by_ref(feed_candidates, "/weeks/3/games/0/matches/0").team_a_side is Side.SAPPHIRE


def test_format_comes_from_the_bracket_round_not_from_the_game_count(
    feed: Feed, feed_candidates: list[Candidate]
) -> None:
    finals = by_ref(feed_candidates, "/series/0/weeks/0/games/0/matches/0")
    assert finals.series is not None
    assert finals.series.format is SeriesFormat.BO3

    without_brackets = candidates_from_feed(Feed(matches=feed.matches))
    finals = by_ref(without_brackets, "/series/0/weeks/0/games/0/matches/0")
    assert finals.series is not None
    assert finals.series.format is SeriesFormat.UNKNOWN


def test_flagged_placeholders_become_forfeit_or_unavailable_without_match_id(
    feed_candidates: list[Candidate],
) -> None:
    forfeit = by_ref(feed_candidates, "/weeks/1/games/0/matches/1")
    assert forfeit.match_id is None
    assert forfeit.status is GameStatus.FORFEIT
    assert forfeit.game_number == 1
    assert forfeit.note == "source placeholder id -791232009000 flagged forfeit"

    unavailable = by_ref(feed_candidates, "/weeks/3/games/0/matches/1")
    assert unavailable.match_id is None
    assert unavailable.status is GameStatus.UNAVAILABLE
    assert unavailable.note == "source placeholder id -791233410367 flagged unavailable"
    assert unavailable.series is not None
    assert unavailable.series.status is SeriesStatus.COMPLETED


def test_week_46_placeholders_take_their_flag_from_the_brackets(
    feed_candidates: list[Candidate],
) -> None:
    for index, placeholder in enumerate((-783717274388, -783717274389)):
        game = by_ref(feed_candidates, f"/weeks/2/games/0/matches/{index}")
        assert game.match_id is None
        assert game.status is GameStatus.UNAVAILABLE
        assert game.note == f"source placeholder id {placeholder} flagged unavailable"


def test_placeholders_without_any_flag_are_unavailable_and_marked_for_review(
    feed: Feed,
) -> None:
    # matches.json alone has no flag on the two week 46 placeholders.
    candidates = candidates_from_feed(Feed(matches=feed.matches))
    for index, placeholder in enumerate((-783717274388, -783717274389)):
        game = by_ref(candidates, f"/weeks/2/games/0/matches/{index}")
        assert game.match_id is None
        assert game.status is GameStatus.UNAVAILABLE
        assert game.note == f"REVIEW: unflagged source placeholder id {placeholder}"
        assert game.series is not None
        assert game.series.placeholder_games == (1, 2)
        assert game.series.status_for(game.series.format) is SeriesStatus.UNRESOLVED
        assert game.series.stage is Stage.QUALIFIER


def test_flat_record_is_an_ungrouped_pending_game(feed_candidates: list[Candidate]) -> None:
    flat = by_ref(feed_candidates, "/series/1/weeks/0/games/0")
    assert flat.match_id == 85619599
    assert flat.series is None
    assert flat.game_number is None
    assert flat.team_a_side is None
    assert flat.status is GameStatus.PENDING_API
    assert flat.event.event_id == "open-1"
    assert flat.event.kind is EventKind.OPEN
    assert flat.note == "flat record: Qualifier R1 · match-3"


def test_match_85822371_is_listed_in_both_shapes(feed_candidates: list[Candidate]) -> None:
    both = [c for c in feed_candidates if c.match_id == 85822371]
    assert [c.series is None for c in both] == [True, False]
    assert both[1].game_number == 2


def test_open_series_with_only_game_3_keeps_the_source_numbering(
    feed_candidates: list[Candidate],
) -> None:
    game = next(c for c in feed_candidates if c.match_id == 85835174)
    assert game.game_number == 3
    assert game.series is not None
    assert (game.series.team_a, game.series.team_b) == ("Lowkey W", "Floormen")
    assert game.series.stage is Stage.ON_STREAM
    assert game.series.region is None
    assert game.series.format is SeriesFormat.UNKNOWN
    assert game.team_a_side is None


def test_positive_id_flagged_unavailable_stays_pending_with_a_note() -> None:
    matches = {
        "series": [
            {
                "title": "Night Shift",
                "weeks": [
                    {
                        "week": 22,
                        "games": [
                            {
                                "team_a": "Floormen",
                                "team_b": "Bunny with Clock",
                                "matches": [
                                    {"game": "Game 1", "match_id": 51316473, "team_a_side": 0}
                                ],
                            }
                        ],
                    }
                ],
            }
        ]
    }
    brackets = {
        "events": [
            {
                "region": "NA",
                "rounds": [{"round": 1, "name": "Challenger", "best_of": 1}],
                "series": [
                    {"round": 1, "games": [{"game": 1, "match_id": 51316473, "unavailable": True}]}
                ],
            }
        ]
    }
    (game,) = candidates_from_feed(Feed(matches=matches, brackets=brackets))
    assert game.match_id == 51316473
    assert game.status is GameStatus.PENDING_API
    assert game.note == "source flags this match unavailable"
    assert game.series is not None
    # Region and stage are missing in matches.json and filled from the bracket.
    assert game.series.region is Region.NA
    assert game.series.stage is Stage.CHALLENGER
    assert game.series.format is SeriesFormat.BO1


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (("matches", 0, "game"), "Decider", "game number"),
        (("matches", 0, "team_a_side"), 2, "team_a_side"),
        (("matches", 0, "match_id"), "38787362", "match_id"),
        (("team_a",), None, "team_a and team_b"),
    ],
)
def test_unreadable_records_fail_loudly_with_their_path(
    feed: Feed, path: tuple[Any, ...], value: object, message: str
) -> None:
    matches = copy.deepcopy(dict(feed.matches))
    target = matches["series"][0]["weeks"][0]["games"][0]
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] = value
    with pytest.raises(FeedError, match=message) as excinfo:
        candidates_from_feed(Feed(matches=matches))
    assert "matches.json#/series/0/weeks/0/games/0" in str(excinfo.value)


def test_fetch_reads_both_files_at_the_pinned_commit(feed: Feed) -> None:
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        body = feed.matches if request.url.path.endswith("matches.json") else feed.brackets
        return httpx.Response(200, json=body)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        fetched = fetch_feed(client=client)

    assert requested == [raw_url("matches.json"), raw_url("brackets.json")]
    assert all(f"/{PINNED_COMMIT}/data/" in url for url in requested)
    assert fetched == feed
