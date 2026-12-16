"""The roster-evidence rule on hand-made lineups: who votes, and what the votes decide."""

import pytest

from dlns.ingest.sides import (
    ROSTER_LOOKBACK,
    Lineup,
    Reading,
    RosterHistory,
    Votes,
    absent_teams,
    contradicts,
    count_votes,
    is_clear_swap,
    majority,
    sides_confirmed,
)

REDS = frozenset(range(1, 7))
BLUES = frozenset(range(11, 17))
STRANGERS = frozenset(range(91, 97))


def lineup(start: int, amber: frozenset[int], sapphire: frozenset[int]) -> Lineup:
    return Lineup(match_id=start, start_time=start, amber=amber, sapphire=sapphire)


def history_of(*games: tuple[Lineup, str, str]) -> RosterHistory:
    history = RosterHistory()
    for played, amber_team, sapphire_team in games:
        history.record(played, amber_team, sapphire_team)
    return history


@pytest.fixture
def one_game() -> RosterHistory:
    """Reds (amber) against blues (sapphire) at second 100."""
    return history_of((lineup(100, REDS, BLUES), "reds", "blues"))


@pytest.mark.parametrize(
    ("stated", "reverse", "expected"),
    [
        (3, 1, Reading.STATED),
        (4, 2, Reading.STATED),
        (4, 1, Reading.STATED),
        (5, 2, Reading.STATED),
        (9, 1, Reading.STATED),
        (3, 0, Reading.STATED),
        (2, 0, Reading.UNDECIDED),
        (1, 0, Reading.UNDECIDED),
        (3, 2, Reading.UNDECIDED),
        (5, 3, Reading.UNDECIDED),
        (6, 6, Reading.UNDECIDED),
        (0, 0, Reading.UNDECIDED),
        (1, 3, Reading.REVERSE),
        (2, 4, Reading.REVERSE),
        (0, 2, Reading.UNDECIDED),
        (2, 3, Reading.UNDECIDED),
    ],
)
def test_majority_needs_three_players_and_twice_the_other_count(
    stated: int, reverse: int, expected: Reading
) -> None:
    assert majority(Votes(stated, reverse)) is expected


@pytest.mark.parametrize(
    ("stated", "reverse", "clear"),
    [
        (0, 6, True),
        (0, 12, True),
        (1, 11, True),
        (1, 6, True),
        (0, 5, False),
        (1, 4, False),
        (2, 10, False),
        (6, 0, False),
    ],
)
def test_a_swap_is_clear_cut_only_with_a_full_side_against_at_most_one(
    stated: int, reverse: int, clear: bool
) -> None:
    assert is_clear_swap(Votes(stated, reverse)) is clear


def test_contradiction_is_any_lead_of_the_reverse_sides() -> None:
    assert contradicts(Votes(1, 2))
    assert not contradicts(Votes(2, 2))
    assert not contradicts(Votes(0, 0))


def test_known_players_on_their_stated_sides_support_them(one_game: RosterHistory) -> None:
    game = lineup(200, REDS, BLUES)
    assert count_votes(game, "reds", "blues", one_game) == Votes(stated=12, reverse=0)
    assert count_votes(game, "blues", "reds", one_game) == Votes(stated=0, reverse=12)


def test_players_seen_for_neither_team_do_not_vote(one_game: RosterHistory) -> None:
    game = lineup(200, STRANGERS, BLUES)
    assert count_votes(game, "reds", "blues", one_game) == Votes(stated=6, reverse=0)
    assert count_votes(game, "greens", "yellows", one_game) == Votes(stated=0, reverse=0)


def test_only_games_that_started_earlier_count(one_game: RosterHistory) -> None:
    """A game at the same second or before the recorded one learns nothing from it."""
    for start in (99, 100):
        assert count_votes(lineup(start, BLUES, REDS), "reds", "blues", one_game) == Votes(0, 0)
    assert count_votes(lineup(101, BLUES, REDS), "reds", "blues", one_game) == Votes(0, 12)


def test_only_the_last_three_games_of_a_team_count() -> None:
    old_reds = frozenset(range(21, 27))
    games = [(lineup(100, old_reds, BLUES), "reds", "blues")]
    games += [(lineup(200 + n, REDS, STRANGERS), "reds", "greens") for n in range(ROSTER_LOOKBACK)]
    history = history_of(*games)
    assert [a.start_time for a in history.recent("reds", before=300)] == [202, 201, 200]
    # The old reds are forgotten; the blues' only game is still within their own lookback.
    assert count_votes(lineup(300, old_reds, BLUES), "blues", "reds", history) == Votes(0, 6)
    assert count_votes(lineup(300, REDS, BLUES), "reds", "blues", history) == Votes(12, 0)


def test_a_player_who_changed_team_votes_for_the_latest_one() -> None:
    mover = 1
    history = history_of(
        (lineup(100, REDS, STRANGERS), "reds", "greens"),
        (lineup(200, (BLUES - {11}) | {mover}, STRANGERS), "blues", "greens"),
    )
    game = lineup(300, REDS - {mover}, (BLUES - {11}) | {mover})
    assert count_votes(game, "reds", "blues", history) == Votes(stated=11, reverse=0)


def test_a_player_seen_for_both_teams_at_the_same_second_does_not_vote() -> None:
    history = history_of(
        (lineup(100, REDS, STRANGERS), "reds", "greens"),
        (lineup(100, frozenset({1}), STRANGERS), "blues", "greens"),
    )
    game = lineup(200, REDS, BLUES)
    assert count_votes(game, "reds", "blues", history) == Votes(stated=5, reverse=0)


def test_a_team_with_history_and_no_known_player_present_is_absent(
    one_game: RosterHistory,
) -> None:
    game = lineup(200, REDS, STRANGERS)
    assert absent_teams(game, ("reds", "blues"), one_game) == ["blues"]
    assert absent_teams(game, ("reds", "newcomers"), one_game) == []
    assert absent_teams(lineup(200, REDS, BLUES), ("reds", "blues"), one_game) == []
    assert absent_teams(lineup(50, REDS, STRANGERS), ("reds", "blues"), one_game) == []


def test_confirmation_mark_is_found_in_a_note() -> None:
    assert sides_confirmed("VOD checked 2026-12-20; Sides confirmed")
    assert not sides_confirmed("sides swapped from source: 6 vs 0 known players")
    assert not sides_confirmed(None)
