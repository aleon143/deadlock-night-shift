"""Loading files: headers, bad cells with file:line, no stop on the first error, seed data."""

from pathlib import Path

from registry_helpers import DATA_REGISTRY, Edit, error_codes, errors, issues_in

from dlns.domain.sides import Side
from dlns.registry import IssueCode, load_registry
from dlns.registry.enums import GameStatus
from dlns.registry.loader import (
    DRAFTS,
    EVENTS,
    FETCH_STATE,
    GAMES,
    PATCHES,
    PLAYERS,
    SERIES,
    SOURCE_NOTES,
    TEAM_ALIASES,
    TEAMS,
)

ALL_TABLES = (
    EVENTS,
    SERIES,
    GAMES,
    TEAMS,
    TEAM_ALIASES,
    PLAYERS,
    PATCHES,
    FETCH_STATE,
    SOURCE_NOTES,
    DRAFTS,
)


def test_committed_files_have_the_documented_headers() -> None:
    for spec in ALL_TABLES:
        header = (DATA_REGISTRY / spec.filename).read_text(encoding="utf-8").splitlines()[0]
        assert header.split(",") == list(spec.model.columns()), spec.filename


def test_committed_registry_is_valid() -> None:
    # Diagnostics (numbering gaps, forfeits without an official winner) are allowed.
    assert errors(issues_in(DATA_REGISTRY)) == []


def test_seed_holds_the_shift06_apac_final() -> None:
    registry = load_registry(DATA_REGISTRY)
    games = {
        row.value.match_id: row.value
        for row in registry.games
        if row.value.series_id == "shift06-apac-finals"
    }
    assert set(games) == {152324662, 152343093}
    for number, match_id in enumerate((152324662, 152343093), start=1):
        game = games[match_id]
        assert game.game_key == f"shift06-apac-finals-g{number}"
        assert game.game_number == number
        assert (game.amber_team, game.sapphire_team) == ("auskr", "team-focus")
        assert game.reported_winner is Side.SAPPHIRE
        # Fetched by the 2026-12-16 backfill: both teams known, so fully eligible.
        assert game.status is GameStatus.ELIGIBLE
    [event] = [row for row in registry.events if row.value.event_id == "shift06-apac"]
    assert (event.value.event_id, event.value.regions) == ("shift06-apac", ("APAC",))
    assert str(event.value.start_date) == "2026-12-11"


def test_missing_file_is_reported(registry_dir: Path) -> None:
    (registry_dir / "players.csv").unlink()
    [issue] = errors(issues_in(registry_dir))
    assert (issue.code, issue.file, issue.line) == (IssueCode.MISSING_FILE, "players.csv", None)


def test_misspelled_column_is_reported_on_line_1(registry_dir: Path) -> None:
    path = registry_dir / "teams.csv"
    path.write_text(path.read_text().replace("display_name", "displayname", 1))
    [issue] = errors(issues_in(registry_dir))
    assert (issue.code, issue.file, issue.line) == (IssueCode.BAD_HEADER, "teams.csv", 1)
    assert "missing columns display_name" in issue.message
    assert "unknown columns displayname" in issue.message


def test_broken_file_does_not_cascade(registry_dir: Path) -> None:
    """Rows pointing into a file that failed to load are not reported as unknown again."""
    path = registry_dir / "events.csv"
    path.write_text(path.read_text().replace("event_id", "event", 1))
    assert [i.code for i in errors(issues_in(registry_dir))] == [IssueCode.BAD_HEADER]


def test_columns_may_be_reordered(registry_dir: Path) -> None:
    (registry_dir / "teams.csv").write_text("display_name,team_id\nAUSKR,auskr\n")
    registry = load_registry(registry_dir)
    assert [row.value.team_id for row in registry.teams] == ["auskr"]


def test_every_bad_cell_is_reported_with_its_line(registry_dir: Path, edit: Edit) -> None:
    def break_rows(rows: list[dict[str, str]]) -> None:
        rows[0]["status"] = "done"
        rows[2]["match_id"] = "-791232009000"
        rows[3]["game_number"] = "two"

    edit("games.csv", break_rows)
    found = [(i.file, i.line, i.code) for i in errors(issues_in(registry_dir))]
    assert ("games.csv", 2, IssueCode.BAD_VALUE) in found
    assert ("games.csv", 4, IssueCode.BAD_VALUE) in found
    assert ("games.csv", 5, IssueCode.BAD_VALUE) in found


def test_required_cell_message_is_plain(registry_dir: Path, edit: Edit) -> None:
    edit("teams.csv", lambda rows: rows[0].update(display_name=""))
    [issue] = errors(issues_in(registry_dir))
    assert str(issue) == "teams.csv:2: error: display_name: a value is required [bad-value]"


def test_row_with_extra_cells(registry_dir: Path) -> None:
    with (registry_dir / "teams.csv").open("a") as handle:
        handle.write("extra,Extra,oops\n")
    assert error_codes(issues_in(registry_dir)) == {IssueCode.BAD_VALUE}
