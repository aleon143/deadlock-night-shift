"""Merging candidates into the registry: dedup, keys, fills, conflicts, team names."""

import copy
from datetime import date

from discover_helpers import OPEN_1, dated_draft, game, series, weekly

from dlns.discover.candidate import Candidate, EventRef, SeriesRef
from dlns.discover.dlns_repo import Feed, candidates_from_feed
from dlns.discover.merge import RegistryDraft, merge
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
from dlns.registry.models import Team, TeamAlias

NA_FINALS = SeriesRef(
    team_a="Hydra Nation",
    team_b="PKP",
    region=Region.NA,
    stage=Stage.FINALS,
    format=SeriesFormat.BO3,
)


# -- the feed excerpt ------------------------------------------------------------------


def test_excerpt_produces_the_expected_keys(feed_candidates: list[Candidate]) -> None:
    draft = dated_draft()
    report = merge(draft, feed_candidates)

    assert not report.conflicts
    assert not report.held
    assert {g.game_key for g in draft.games} == {
        "ns-week-01-na-finals-g1",
        "ns-week-01-na-finals-g2",
        "ns-week-40-na-finals-g1",
        "ns-week-40-na-finals-g2",
        "ns-week-46-na-qualifier-g1",
        "ns-week-46-na-qualifier-g2",
        "ns-week-57-na-finals-g1",
        "ns-week-57-na-finals-g2",
        "open-1-m85619599",
        "open-1-on-stream-cloud9-abrahams-g1",
        "open-1-m85822371",
        "open-1-on-stream-lowkey-w-floormen-g3",
    }


def test_sides_follow_team_a_side(feed_candidates: list[Candidate]) -> None:
    draft = dated_draft()
    merge(draft, feed_candidates)
    week_1 = game(draft, "ns-week-01-na-finals-g1")
    assert (week_1.amber_team, week_1.sapphire_team) == ("hydra-nation", "pkp")
    # team_a_side 1: team_a (POPPERS' PUPILS) is sapphire, so the other team is amber.
    week_57 = game(draft, "ns-week-57-na-finals-g1")
    assert (week_57.amber_team, week_57.sapphire_team) == ("cloud9", "poppers-pupils")


def test_placeholders_are_stored_without_match_id(feed_candidates: list[Candidate]) -> None:
    draft = dated_draft()
    merge(draft, feed_candidates)
    forfeit = game(draft, "ns-week-40-na-finals-g1")
    assert forfeit.match_id is None
    assert forfeit.status is GameStatus.FORFEIT
    assert forfeit.note == "source placeholder id -791232009000 flagged forfeit"
    unavailable = game(draft, "ns-week-46-na-qualifier-g2")
    assert unavailable.match_id is None
    assert unavailable.status is GameStatus.UNAVAILABLE
    assert all(g.match_id is None or g.match_id > 0 for g in draft.games)
    assert series(draft, "ns-week-40-na-finals").awarded_winner is None


def test_match_85822371_in_both_shapes_collapses_to_one_game(
    feed_candidates: list[Candidate],
) -> None:
    draft = dated_draft()
    report = merge(draft, feed_candidates)

    rows = [g for g in draft.games if g.match_id == 85822371]
    assert len(rows) == 1
    # The flat record came first, so its key stays; the nested record adds the series.
    assert rows[0].game_key == "open-1-m85822371"
    assert rows[0].series_id == "open-1-on-stream-cloud9-abrahams"
    assert rows[0].game_number == 2
    assert rows[0].source_ref == "matches.json#/series/1/weeks/0/games/1"
    assert {(c.key, c.column) for c in report.changes} == {
        ("open-1-m85822371", "series_id"),
        ("open-1-m85822371", "game_number"),
    }


def test_ungrouped_flat_record_85619599(feed_candidates: list[Candidate]) -> None:
    draft = dated_draft()
    merge(draft, feed_candidates)
    flat = game(draft, "open-1-m85619599")
    assert flat.series_id is None
    assert flat.game_number is None
    assert flat.amber_team is None
    assert flat.sapphire_team is None
    assert flat.status is GameStatus.PENDING_API
    assert flat.source is Source.DLNS_REPO
    assert flat.source_ref == "matches.json#/series/1/weeks/0/games/0"


def test_series_with_only_game_3_keeps_its_gap(feed_candidates: list[Candidate]) -> None:
    draft = dated_draft()
    merge(draft, feed_candidates)
    only = [g for g in draft.games if g.series_id == "open-1-on-stream-lowkey-w-floormen"]
    assert [(g.game_number, g.match_id) for g in only] == [(3, 85835174)]
    found = series(draft, "open-1-on-stream-lowkey-w-floormen")
    assert found.stage is Stage.ON_STREAM
    assert found.format is SeriesFormat.UNKNOWN
    assert (found.team_a, found.team_b) == ("lowkey-w", "floormen")
    # No sides in the source: the series knows the teams, the game does not.
    assert only[0].amber_team is None


def test_merging_the_same_candidates_again_changes_nothing(
    feed_candidates: list[Candidate],
) -> None:
    draft = dated_draft()
    merge(draft, feed_candidates)
    snapshot = (list(draft.events), list(draft.series), list(draft.games), list(draft.teams))

    again = merge(draft, feed_candidates)

    assert not again.modifies_registry
    assert not again.conflicts
    assert again.identical == len(feed_candidates)
    assert (draft.events, draft.series, draft.games, draft.teams) == snapshot


# -- events ----------------------------------------------------------------------------


def test_new_event_takes_its_dates_and_regions_from_the_candidates() -> None:
    draft = RegistryDraft([], [], [], [], [])
    candidates = [
        weekly(1, 1, series=NA_FINALS, played_on=date(2025, 8, 14)),
        weekly(
            2,
            1,
            team_a="Abrahams",
            team_b="Leviathan",
            series=SeriesRef("Abrahams", "Leviathan", region=Region.EU, stage=Stage.FINALS),
            played_on=date(2025, 8, 13),
        ),
    ]
    report = merge(draft, candidates)
    (event,) = report.new_events
    assert event.event_id == "ns-week-01"
    assert (event.start_date, event.end_date) == (date(2025, 8, 13), date(2025, 8, 14))
    assert event.regions == (Region.EU, Region.NA)


def test_candidate_of_an_undated_unknown_event_is_held_not_guessed() -> None:
    draft = RegistryDraft([], [], [], [], [])
    report = merge(draft, [Candidate(Source.DLNS_REPO, "ref", OPEN_1, match_id=85619599)])
    assert not draft.events
    assert not draft.games
    (held,) = report.held
    assert "open-1" in held.reason
    assert "events.csv" in held.reason


def test_a_later_game_extends_the_events_last_day() -> None:
    draft = RegistryDraft([], [], [], [], [])
    merge(draft, [weekly(1, 1, played_on=date(2025, 8, 13))])
    report = merge(draft, [weekly(2, 2, played_on=date(2025, 8, 14))])
    assert draft.events[0].end_date == date(2025, 8, 14)
    assert [(c.table, c.column, c.old, c.new) for c in report.changes] == [
        ("events", "end_date", "2025-08-13", "2025-08-14")
    ]


# -- conflicts -------------------------------------------------------------------------


def test_different_side_for_a_known_match_is_reported_not_applied() -> None:
    draft = dated_draft()
    merge(draft, [weekly(38787362, 1, side=Side.AMBER)])
    report = merge(draft, [weekly(38787362, 1, side=Side.SAPPHIRE)])

    (conflict,) = report.conflicts
    assert (conflict.table, conflict.key, conflict.column) == (
        "games",
        "ns-week-01-hydra-nation-pkp-g1",
        "sides",
    )
    assert conflict.registry == "amber hydra-nation, sapphire pkp"
    assert conflict.candidate == "amber pkp, sapphire hydra-nation"
    assert conflict.source_ref == "test#38787362-g1"
    assert not report.modifies_registry
    assert game(draft, "ns-week-01-hydra-nation-pkp-g1").amber_team == "hydra-nation"


def test_different_teams_for_a_known_match_is_reported_not_applied() -> None:
    draft = dated_draft()
    merge(draft, [weekly(47057479, 1, team_a="Abrahams", team_b="Leviathan")])
    report = merge(draft, [weekly(47057479, 1, team_a="Abrahams", team_b="Fearless Furies")])

    (conflict,) = report.conflicts
    assert conflict.column == "teams"
    assert conflict.registry == "abrahams vs leviathan"
    assert conflict.candidate == "abrahams vs fearless-furies"
    assert not report.modifies_registry
    # The team the rejected candidate named is not added either.
    assert "fearless-furies" not in {team.team_id for team in draft.teams}


def test_another_match_in_an_occupied_game_slot_is_a_conflict() -> None:
    draft = dated_draft()
    merge(draft, [weekly(41787634, 1)])
    report = merge(draft, [weekly(41787534, 1, side=None, source=Source.DLNS_WEEK_PAGES)])

    (conflict,) = report.conflicts
    assert (conflict.column, conflict.registry, conflict.candidate) == (
        "match_id",
        "41787634",
        "41787534",
    )
    assert len(draft.games) == 1


def test_real_match_against_a_registered_forfeit_is_a_conflict() -> None:
    draft = dated_draft()
    merge(draft, [weekly(None, 1, status=GameStatus.FORFEIT)])
    report = merge(draft, [weekly(85256685, 1, side=None)])

    (conflict,) = report.conflicts
    assert (conflict.registry, conflict.candidate) == ("none (forfeit)", "85256685")
    assert draft.games[0].match_id is None


def test_placeholder_for_a_game_the_registry_has_is_ignored_and_listed() -> None:
    draft = dated_draft()
    merge(draft, [weekly(111485877, 1)])
    report = merge(draft, [weekly(None, 1, side=None, status=GameStatus.UNAVAILABLE)])

    assert not report.conflicts
    assert not report.modifies_registry
    (ignored,) = report.superseded
    assert "111485877" in ignored.reason


def test_placeholder_past_a_known_format_is_held_not_added() -> None:
    # Regression (events-regions r2): week 61's EU final is a bo3 (brackets.json) played in
    # three games, but its week page still lists a game 4 placeholder.
    draft = dated_draft()
    merge(draft, [weekly(m, n, series=NA_FINALS) for m, n in ((1, 1), (2, 2), (3, 3))])
    page_shape = SeriesRef(team_a="Hydra Nation", team_b="PKP")
    stray = weekly(None, 4, side=None, series=page_shape, status=GameStatus.UNAVAILABLE)
    report = merge(draft, [stray])

    assert not report.conflicts
    assert not report.modifies_registry
    (held,) = report.held
    assert held.subject == "ns-week-01-na-finals"
    assert "game 4 of a bo3" in held.reason
    assert len(draft.games) == 3


def test_placeholder_past_the_format_is_held_whatever_the_candidate_order() -> None:
    # events-regions r3: the format may arrive with the candidates (a new series).
    for order in ((4, 1, 2), (2, 1, 4), (1, 4, 2)):
        draft = dated_draft()
        candidates = {
            n: weekly(None, 4, side=None, series=NA_FINALS, status=GameStatus.UNAVAILABLE)
            if n == 4
            else weekly(n, n, series=NA_FINALS)
            for n in order
        }
        report = merge(draft, [candidates[n] for n in order])
        assert sorted(g.game_number for g in draft.games) == [1, 2], order
        (held,) = report.held
        assert "game 4 of a bo3" in held.reason


def test_a_held_placeholder_does_not_leave_its_series_unresolved() -> None:
    # events-regions r3: a week page puts game 4 (placeholder) beside three real games.
    draft = dated_draft()
    open_bo3 = SeriesRef(
        "Hydra Nation",
        "PKP",
        region=Region.NA,
        stage=Stage.FINALS,
        format=SeriesFormat.BO3,
        status=SeriesStatus.IN_PROGRESS,
    )
    merge(draft, [weekly(m, m, series=open_bo3) for m in (1, 2, 3)])
    assert series(draft, "ns-week-01-na-finals").status is SeriesStatus.IN_PROGRESS

    page = SeriesRef("Hydra Nation", "PKP", status=SeriesStatus.COMPLETED, placeholder_games=(4,))
    stray = weekly(None, 4, side=None, series=page, status=GameStatus.UNAVAILABLE)
    real = [weekly(m, m, series=page) for m in (1, 2, 3)]
    report = merge(draft, [*real, stray])
    assert len(report.held) == 1
    assert series(draft, "ns-week-01-na-finals").status is SeriesStatus.COMPLETED

    # A placeholder within the format still leaves the result open.
    other = dated_draft()
    merge(other, [weekly(m, m, series=open_bo3) for m in (1, 2)])
    gap = SeriesRef("Hydra Nation", "PKP", status=SeriesStatus.COMPLETED, placeholder_games=(3,))
    merge(other, [weekly(1, 1, series=gap), weekly(2, 2, series=gap)])
    assert series(other, "ns-week-01-na-finals").status is SeriesStatus.UNRESOLVED


def test_placeholder_within_the_format_or_an_unknown_format_is_still_added() -> None:
    draft = dated_draft()
    merge(draft, [weekly(m, n, series=NA_FINALS) for m, n in ((1, 1), (2, 2))])
    report = merge(draft, [weekly(None, 3, side=None, status=GameStatus.UNAVAILABLE)])
    assert not report.held
    assert game(draft, "ns-week-01-na-finals-g3").status is GameStatus.UNAVAILABLE

    unknown = dated_draft()
    merge(unknown, [weekly(1, 1), weekly(2, 2), weekly(3, 3)])
    report = merge(unknown, [weekly(None, 4, side=None, status=GameStatus.UNAVAILABLE)])
    assert not report.held
    assert len(unknown.games) == 4


def test_same_match_in_another_event_is_a_conflict() -> None:
    draft = dated_draft()
    merge(draft, [weekly(38787362, 1)])
    elsewhere = Candidate(Source.DLNS_REPO, "ref", OPEN_1, match_id=38787362)
    report = merge(draft, [elsewhere])
    (conflict,) = report.conflicts
    assert (conflict.column, conflict.registry, conflict.candidate) == (
        "event_id",
        "ns-week-01",
        "open-1",
    )
    assert len(draft.games) == 1


def test_stage_and_format_contradictions_are_reported_once_per_series() -> None:
    draft = dated_draft()
    merge(draft, [weekly(1, 1, series=NA_FINALS), weekly(2, 2, series=NA_FINALS)])
    other = SeriesRef(
        "Hydra Nation", "PKP", region=Region.NA, stage=Stage.FINALS, format=SeriesFormat.BO5
    )
    report = merge(draft, [weekly(1, 1, series=other), weekly(2, 2, series=other)])
    assert [(c.table, c.column, c.registry, c.candidate) for c in report.conflicts] == [
        ("series", "format", "bo3", "bo5"),
    ] * 2
    assert series(draft, "ns-week-01-na-finals").format is SeriesFormat.BO3


# -- fills -----------------------------------------------------------------------------


def test_a_fuller_source_fills_blank_sides_region_and_format() -> None:
    draft = dated_draft()
    merge(draft, [weekly(38787362, 1, side=None, source=Source.DLNS_WEEK_PAGES)])
    page_key = "ns-week-01-hydra-nation-pkp-g1"
    assert game(draft, page_key).amber_team is None

    report = merge(draft, [weekly(38787362, 1, side=Side.SAPPHIRE, series=NA_FINALS)])

    filled = game(draft, page_key)
    assert (filled.amber_team, filled.sapphire_team) == ("pkp", "hydra-nation")
    # Provenance and key stay with the source that found the game first.
    assert filled.source is Source.DLNS_WEEK_PAGES
    found = series(draft, "ns-week-01-hydra-nation-pkp")
    assert found.region is Region.NA
    assert found.format is SeriesFormat.BO3
    # ``other`` stands for "no stage known" here, but a person may also have chosen it,
    # so the stage is offered as a diff instead of being overwritten.
    assert found.stage is Stage.OTHER
    assert [(c.column, c.registry, c.candidate) for c in report.conflicts] == [
        ("stage", "other", "finals")
    ]
    assert {c.column for c in report.changes} == {
        "amber_team",
        "sapphire_team",
        "region",
        "format",
    }


def test_a_teams_only_source_finds_the_series_the_feed_described() -> None:
    draft = dated_draft()
    merge(draft, [weekly(1, 1, series=NA_FINALS)])
    report = merge(draft, [weekly(2, 2, side=None, source=Source.DLNS_WEEK_PAGES)])
    assert not report.new_series
    added = game(draft, "ns-week-01-na-finals-g2")
    assert added.match_id == 2
    assert added.source is Source.DLNS_WEEK_PAGES
    assert added.amber_team is None


def test_series_in_progress_is_moved_on_but_a_finished_one_is_left_alone() -> None:
    running = SeriesRef("Hydra Nation", "PKP", status=SeriesStatus.IN_PROGRESS)
    finished = SeriesRef("Hydra Nation", "PKP", status=SeriesStatus.COMPLETED)
    draft = dated_draft()
    merge(draft, [weekly(1, 1, series=running)])

    report = merge(draft, [weekly(1, 1, series=finished)])
    assert [(c.column, c.old, c.new) for c in report.changes] == [
        ("status", "in_progress", "completed")
    ]

    report = merge(draft, [weekly(1, 1, series=running)])
    assert not report.changes
    assert draft.series[0].status is SeriesStatus.COMPLETED


# -- series ids ------------------------------------------------------------------------


def test_series_id_gains_team_names_only_when_the_stage_is_shared() -> None:
    def challenger(match_id: int, team_a: str, team_b: str) -> Candidate:
        ref = SeriesRef(team_a, team_b, region=Region.EU, stage=Stage.CHALLENGER)
        return weekly(match_id, 1, series=ref)

    alone = dated_draft()
    merge(alone, [challenger(1, "Abrahams", "Leviathan")])
    assert [s.series_id for s in alone.series] == ["ns-week-01-eu-challenger"]

    shared = dated_draft()
    merge(shared, [challenger(1, "Abrahams", "Leviathan"), challenger(2, "Lotos", "Valhalla")])
    assert [s.series_id for s in shared.series] == [
        "ns-week-01-eu-challenger-abrahams-leviathan",
        "ns-week-01-eu-challenger-lotos-valhalla",
    ]


def test_game_key_is_permanent_when_a_later_run_would_name_the_series_differently() -> None:
    draft = dated_draft()
    first = SeriesRef("Abrahams", "Leviathan", region=Region.EU, stage=Stage.CHALLENGER)
    second = SeriesRef("Lotos", "Valhalla", region=Region.EU, stage=Stage.CHALLENGER)
    merge(draft, [weekly(1, 1, series=first)])
    merge(draft, [weekly(1, 1, series=first), weekly(2, 1, series=second)])
    assert [g.game_key for g in draft.games] == [
        "ns-week-01-eu-challenger-g1",
        "ns-week-01-eu-challenger-lotos-valhalla-g1",
    ]


# -- team names ------------------------------------------------------------------------


def test_case_variants_and_dated_aliases_resolve_to_one_team() -> None:
    draft = dated_draft()
    week_64 = EventRef("ns-week-64", "Night Shift Week 64", EventKind.WEEK)
    late = Candidate(
        Source.DLNS_WEEK_PAGES,
        "ref",
        week_64,
        match_id=3,
        series=SeriesRef("Cloud9", "Yfp"),
        game_number=1,
    )
    report = merge(
        draft,
        [
            weekly(1, 1, team_a="MELEE CREEPS", team_b="Abrahams"),
            weekly(2, 1, team_a="melee  creeps", team_b="aBRAHAMS", side=Side.SAPPHIRE),
            late,
        ],
    )
    assert not report.held
    assert {team.team_id for team in draft.teams} == {"cloud9", "abrahams", "yfp"}
    assert {s.team_a for s in draft.series} == {"cloud9"}
    # One alias row per new name; spellings that differ only in case add none.
    assert [(a.alias, a.team_id) for a in report.new_aliases] == [
        ("Abrahams", "abrahams"),
        ("Yfp", "yfp"),
    ]
    assert len(draft.series) == 2


def test_alias_used_outside_its_dates_is_held_for_review() -> None:
    draft = dated_draft()
    week_64 = EventRef("ns-week-64", "Night Shift Week 64", EventKind.WEEK)
    # "Melee Creeps" stopped being valid the day before week 64 began.
    stale = Candidate(
        Source.DLNS_WEEK_PAGES,
        "ref",
        week_64,
        match_id=1,
        series=SeriesRef("Melee Creeps", "Abrahams"),
        game_number=1,
    )
    report = merge(draft, [stale])
    assert not draft.games
    (held,) = report.held
    assert "alias of cloud9" in held.reason
    assert "2026-11-11" in held.reason
    assert not report.new_teams


def test_name_matching_an_existing_team_id_by_slug_is_that_team() -> None:
    draft = dated_draft()
    draft.teams.append(Team(team_id="team-focus", display_name="Team Focus"))
    report = merge(draft, [weekly(1, 1, team_a="Team Focus", team_b="PKP")])
    assert [team.team_id for team in report.new_teams] == ["pkp"]
    assert ("Team Focus", "team-focus") in {(a.alias, a.team_id) for a in report.new_aliases}


def test_series_between_one_team_under_two_names_is_held() -> None:
    draft = dated_draft()
    draft.team_aliases.append(TeamAlias(alias="MC", team_id="cloud9"))
    report = merge(draft, [weekly(1, 1, team_a="Melee Creeps", team_b="MC")])
    (held,) = report.held
    assert "same team" in held.reason
    assert not draft.series


# -- repository placeholders against the stated format (events-regions r4) --------------


def _week_1_finals_with(feed: Feed, placeholder_game: int) -> list[Candidate]:
    """The excerpt's week 1 NA final (bo3 per brackets, two real games) plus an unflagged
    placeholder numbered ``placeholder_game``; only that series' candidates."""
    matches = copy.deepcopy(dict(feed.matches))
    final = matches["series"][0]["weeks"][0]["games"][0]
    final["matches"].append({"game": f"Game {placeholder_game}", "match_id": -999000111})
    candidates = candidates_from_feed(Feed(matches=matches, brackets=feed.brackets))
    return [
        c
        for c in candidates
        if c.series is not None
        and c.series.stage is Stage.FINALS
        and c.event.event_id == "ns-week-01"
    ]


def test_repo_placeholder_past_a_bo3_is_held_and_the_series_completes(feed: Feed) -> None:
    candidates = _week_1_finals_with(feed, 4)
    assert {c.series.format for c in candidates if c.series} == {SeriesFormat.BO3}
    running = dated_draft()
    merge(running, [c for c in candidates if c.match_id is not None])
    final = series(running, "ns-week-01-na-finals")
    running.series[running.series.index(final)] = final.model_copy(
        update={"status": SeriesStatus.IN_PROGRESS}
    )
    for order in (candidates, list(reversed(candidates))):
        draft = copy.deepcopy(running)
        report = merge(draft, order)
        assert len(report.held) == 1
        assert series(draft, "ns-week-01-na-finals").status is SeriesStatus.COMPLETED
        assert len([g for g in draft.games if g.series_id == "ns-week-01-na-finals"]) == 2


def test_repo_placeholder_within_a_bo3_leaves_the_series_unresolved(feed: Feed) -> None:
    draft = dated_draft()
    report = merge(draft, _week_1_finals_with(feed, 3))
    assert not report.held
    assert series(draft, "ns-week-01-na-finals").status is SeriesStatus.UNRESOLVED
    assert game(draft, "ns-week-01-na-finals-g3").status is GameStatus.UNAVAILABLE
