"""Structural rules of plan §9/§10, each broken on purpose in a copy of the fixture registry."""

from pathlib import Path

import pytest
from registry_helpers import Edit, Rows, error_codes, errors, find, issues_in

from dlns.registry import IssueCode

G1 = "ns-week-01-na-finals-g1"
UNGROUPED = "open-1-m85619599"


def only_error(registry_dir: Path) -> tuple[IssueCode, str, int | None, str]:
    [issue] = errors(issues_in(registry_dir))
    return issue.code, issue.file, issue.line, issue.message


def update_game(edit: Edit, key: str, **cells: str) -> None:
    edit("games.csv", lambda rows: find(rows, game_key=key).update(cells))


def test_duplicate_game_key(registry_dir: Path, edit: Edit) -> None:
    edit("games.csv", lambda rows: rows.append(dict(find(rows, game_key=G1), match_id="38787999")))
    found = errors(issues_in(registry_dir))
    assert {(i.code, i.line) for i in found} == {
        (IssueCode.DUPLICATE_KEY, 14),
        (IssueCode.DUPLICATE_GAME_NUMBER, 14),
    }
    assert any("already used on line 2" in i.message for i in found)


def test_same_match_in_two_rows_is_a_duplicate(registry_dir: Path, edit: Edit) -> None:
    """85822371 appears in both feed shapes; it must be one game, not two."""

    def add_flat_copy(rows: Rows) -> None:
        rows.append(
            dict(
                find(rows, game_key=UNGROUPED),
                game_key="open-1-g85822371",
                match_id="85822371",
            )
        )

    edit("games.csv", add_flat_copy)
    assert IssueCode.DUPLICATE_MATCH_ID in error_codes(issues_in(registry_dir))


def test_duplicate_game_number_in_series(registry_dir: Path, edit: Edit) -> None:
    update_game(edit, "ns-week-01-na-finals-g2", game_number="1", game_key="ns-week-01-m38788265")
    assert IssueCode.DUPLICATE_GAME_NUMBER in error_codes(issues_in(registry_dir))


def test_game_key_must_match_its_fields(registry_dir: Path, edit: Edit) -> None:
    edit("fetch_state.csv", lambda rows: rows.clear())
    update_game(edit, G1, game_key="ns-week-02-na-finals-g1")
    code, _, line, message = only_error(registry_dir)
    assert (code, line) == (IssueCode.BAD_GAME_KEY, 2)
    assert "should be ns-week-01-na-finals-g1 or ns-week-01-m38787362" in message


def test_renumbered_game_keeps_its_key(registry_dir: Path, edit: Edit) -> None:
    update_game(edit, G1, game_number="3")
    issues = issues_in(registry_dir)
    assert not error_codes(issues)
    assert IssueCode.GAME_RENUMBERED in {issue.code for issue in issues}


def test_game_key_must_be_well_formed(registry_dir: Path, edit: Edit) -> None:
    edit("fetch_state.csv", lambda rows: rows.clear())
    update_game(edit, G1, game_key="Week1-G1")
    code, _, _, message = only_error(registry_dir)
    assert code is IssueCode.BAD_VALUE
    assert message.startswith("game_key:")


def test_attached_game_keeps_its_ungrouped_key(registry_dir: Path, edit: Edit) -> None:
    """Attach-later rule (fixture 85619599): set series, number and teams on the same key."""

    def attach(rows: Rows) -> None:
        find(rows, game_key=UNGROUPED).update(
            series_id="open-1-on-stream-lowkey-w-floormen",
            game_number="1",
            amber_team="lowkey-w",
            sapphire_team="floormen",
        )

    edit("games.csv", attach)
    assert errors(issues_in(registry_dir)) == []


def test_placeholder_match_id_is_never_stored(registry_dir: Path, edit: Edit) -> None:
    update_game(edit, "ns-week-40-na-finals-g1", match_id="-791232009000")
    code, _, line, message = only_error(registry_dir)
    assert (code, line) == (IssueCode.BAD_VALUE, 4)
    assert "placeholder" in message


@pytest.mark.parametrize("status", ["pending_api", "eligible", "eligible_no_sides"])
def test_statuses_that_need_a_match_id(registry_dir: Path, edit: Edit, status: str) -> None:
    update_game(edit, "ns-week-46-na-qualifier-g1", status=status)
    code, _, _, message = only_error(registry_dir)
    assert code is IssueCode.STATUS_FIELDS
    assert f"status {status} needs match_id" in message


@pytest.mark.parametrize("status", ["forfeit", "unavailable"])
def test_statuses_that_may_lack_a_match_id(registry_dir: Path, edit: Edit, status: str) -> None:
    update_game(edit, "ns-week-46-na-qualifier-g1", status=status)
    assert errors(issues_in(registry_dir)) == []


def test_forfeit_with_match_id_is_refused(registry_dir: Path, edit: Edit) -> None:
    update_game(edit, "ns-week-57-na-finals-g1", status="forfeit")
    assert only_error(registry_dir)[0] is IssueCode.STATUS_FIELDS


def test_eligible_needs_both_teams(registry_dir: Path, edit: Edit) -> None:
    update_game(edit, "open-1-on-stream-cloud9-abrahams-g1", status="eligible")
    assert "needs amber_team and sapphire_team" in only_error(registry_dir)[3]


def test_rejected_needs_a_reason(registry_dir: Path, edit: Edit) -> None:
    update_game(edit, G1, status="rejected")
    assert "needs a note" in only_error(registry_dir)[3]


@pytest.mark.parametrize("status", ["pending_api", "eligible_no_sides", "unavailable", "rejected"])
def test_ungrouped_games_allowed_statuses(registry_dir: Path, edit: Edit, status: str) -> None:
    update_game(edit, UNGROUPED, status=status)
    assert errors(issues_in(registry_dir)) == []


@pytest.mark.parametrize("status", ["eligible", "forfeit"])
def test_ungrouped_games_refused_statuses(registry_dir: Path, edit: Edit, status: str) -> None:
    update_game(edit, UNGROUPED, status=status, amber_team="lowkey-w", sapphire_team="floormen")
    assert IssueCode.UNGROUPED_GAME in error_codes(issues_in(registry_dir))


@pytest.mark.parametrize(
    ("cells", "fragment"),
    [
        ({"source_ref": ""}, "needs source_ref"),
        ({"game_number": "4"}, "game_number needs a series_id"),
    ],
)
def test_ungrouped_game_fields(
    registry_dir: Path, edit: Edit, cells: dict[str, str], fragment: str
) -> None:
    update_game(edit, UNGROUPED, **cells)
    assert any(fragment in i.message for i in errors(issues_in(registry_dir)))


def test_grouped_game_needs_number(registry_dir: Path, edit: Edit) -> None:
    update_game(edit, "open-1-m85822371", game_number="")
    assert "game_number is required" in only_error(registry_dir)[3]


def test_game_teams_must_play_the_series(registry_dir: Path, edit: Edit) -> None:
    update_game(edit, G1, amber_team="floormen")
    assert only_error(registry_dir)[0] is IssueCode.TEAM_NOT_IN_SERIES


def test_game_teams_both_or_neither(registry_dir: Path, edit: Edit) -> None:
    update_game(edit, G1, sapphire_team="")
    assert "both amber_team and sapphire_team" in only_error(registry_dir)[3]


def test_game_event_must_match_series_event(registry_dir: Path, edit: Edit) -> None:
    update_game(edit, "ns-week-57-na-finals-g2", event_id="ns-week-46")
    assert any("differs from the series" in i.message for i in errors(issues_in(registry_dir)))


def test_unknown_event_and_series(registry_dir: Path, edit: Edit) -> None:
    update_game(edit, G1, series_id="nope", game_key="nope-g1")
    edit("fetch_state.csv", lambda rows: rows.clear())
    assert "'nope' is not in series.csv" in only_error(registry_dir)[3]


def test_game_numbers_may_have_gaps(registry_dir: Path) -> None:
    """Lowkey W vs Floormen has only Game 3 (85835174): allowed, reported as a diagnostic."""
    issues = issues_in(registry_dir)
    assert errors(issues) == []
    [gap] = [i for i in issues if i.code is IssueCode.GAME_NUMBER_GAP]
    assert (gap.file, gap.line) == ("series.csv", 7)
    assert "game 1, 2" in gap.message


def test_game_number_beyond_format_is_a_diagnostic(registry_dir: Path, edit: Edit) -> None:
    update_game(edit, "ns-week-01-na-finals-g2", game_number="4", game_key="ns-week-01-m38788265")
    issues = issues_in(registry_dir)
    assert errors(issues) == []
    assert IssueCode.GAME_NUMBER_OVER_FORMAT in {i.code for i in issues}


def test_series_status_must_be_legal(registry_dir: Path, edit: Edit) -> None:
    edit("series.csv", lambda rows: rows[0].update(status="finished"))
    assert only_error(registry_dir)[:3] == (IssueCode.BAD_VALUE, "series.csv", 2)


def test_awarded_winner_must_be_a_series_team(registry_dir: Path, edit: Edit) -> None:
    edit("series.csv", lambda rows: rows[1].update(awarded_winner="pkp"))
    assert only_error(registry_dir)[0] is IssueCode.TEAM_NOT_IN_SERIES


def test_awarded_winner_clears_the_forfeit_diagnostic(registry_dir: Path, edit: Edit) -> None:
    edit("series.csv", lambda rows: rows[1].update(awarded_winner="floormen"))
    codes = {i.code for i in issues_in(registry_dir)}
    assert IssueCode.FORFEIT_WITHOUT_AWARD not in codes


def test_series_needs_two_different_teams(registry_dir: Path, edit: Edit) -> None:
    edit("series.csv", lambda rows: rows[0].update(team_b="hydra-nation"))
    assert IssueCode.SAME_TEAM_TWICE in error_codes(issues_in(registry_dir))


def test_series_region_must_belong_to_event(registry_dir: Path, edit: Edit) -> None:
    edit("series.csv", lambda rows: rows[0].update(region="APAC"))
    assert only_error(registry_dir)[0] is IssueCode.REGION_NOT_IN_EVENT


def test_fetch_state_must_reference_a_game(registry_dir: Path, edit: Edit) -> None:
    edit("fetch_state.csv", lambda rows: rows[0].update(game_key="ns-week-99-m1"))
    assert only_error(registry_dir)[:3] == (IssueCode.UNKNOWN_REFERENCE, "fetch_state.csv", 2)


def test_fetch_state_needs_a_fetchable_game(registry_dir: Path, edit: Edit) -> None:
    edit("fetch_state.csv", lambda rows: rows[0].update(game_key="ns-week-40-na-finals-g1"))
    assert only_error(registry_dir)[0] is IssueCode.BAD_FETCH_STATE


def test_duplicate_keys_in_lookup_tables(registry_dir: Path, edit: Edit) -> None:
    for name in ("events.csv", "teams.csv", "patches.csv", "fetch_state.csv"):
        edit(name, lambda rows: rows.append(dict(rows[0])))
    found = [(i.file, i.code) for i in errors(issues_in(registry_dir))]
    for name in ("events.csv", "teams.csv", "patches.csv", "fetch_state.csv"):
        assert (name, IssueCode.DUPLICATE_KEY) in found


def test_duplicate_player(registry_dir: Path) -> None:
    (registry_dir / "players.csv").write_text("account_id,handle\n1,a\n1,b\n")
    assert only_error(registry_dir)[:3] == (IssueCode.DUPLICATE_KEY, "players.csv", 3)


def test_errors_are_sorted_and_all_reported(registry_dir: Path, edit: Edit) -> None:
    edit("series.csv", lambda rows: rows[0].update(team_b="hydra-nation", awarded_winner="pkp"))
    update_game(edit, G1, status="rejected")
    found = errors(issues_in(registry_dir))
    assert len(found) >= 3
    assert found == sorted(found, key=lambda i: (i.file, i.line or 0, i.code, i.message))
