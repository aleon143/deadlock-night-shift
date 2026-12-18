"""``source_notes.csv``: optional, typed, one note per match and source, known match ids only."""

from pathlib import Path

from registry_helpers import DATA_REGISTRY, error_codes, errors, issues_in

from dlns.registry import IssueCode, load_registry
from dlns.registry.enums import NoteSource
from dlns.registry.loader import SOURCE_NOTES

HEADER = "match_id,source,note\n"
REVERSED = (
    "dlns-stats shows these sides reversed; the six accounts on each side play for the teams"
    " shown here."
)

#: The 17 matches of docs/research/cross-check-full.md whose sides or teams differ on dlns-stats.
CROSS_CHECK_FULL = {
    39943414,
    40948993,
    43837373,
    48759374,
    57586402,
    57604636,
    57615842,
    85800473,
    85847276,
    85864001,
    86025639,
    86066035,
    111485877,
    111532711,
    111701120,
    112575268,
    112633589,
}


def write_notes(registry_dir: Path, *rows: str) -> None:
    (registry_dir / SOURCE_NOTES.filename).write_text(HEADER + "".join(f"{r}\n" for r in rows))


def test_file_is_optional(registry_dir: Path) -> None:
    (registry_dir / SOURCE_NOTES.filename).unlink(missing_ok=True)
    registry = load_registry(registry_dir)
    assert registry.source_notes == ()
    assert errors(issues_in(registry_dir)) == []


def test_rows_load_with_their_line(registry_dir: Path) -> None:
    write_notes(registry_dir, f"38787362,dlns-stats,{REVERSED}")
    [row] = load_registry(registry_dir).source_notes
    assert (row.line, row.value.match_id, row.value.source) == (2, 38787362, NoteSource.DLNS_STATS)
    assert row.value.note == REVERSED
    assert errors(issues_in(registry_dir)) == []


def test_unknown_source_and_blank_note_are_bad_values(registry_dir: Path) -> None:
    write_notes(registry_dir, "38787362,hltv,x", "38788265,dlns-stats,")
    found = errors(issues_in(registry_dir))
    assert {(i.code, i.line) for i in found} == {(IssueCode.BAD_VALUE, 2), (IssueCode.BAD_VALUE, 3)}
    assert any("note: a value is required" in i.message for i in found)


def test_duplicate_match_and_source_is_reported(registry_dir: Path) -> None:
    write_notes(registry_dir, "38787362,dlns-stats,first", "38787362,dlns-stats,second")
    [issue] = errors(issues_in(registry_dir))
    assert (issue.code, issue.file, issue.line) == (
        IssueCode.DUPLICATE_KEY,
        SOURCE_NOTES.filename,
        3,
    )


def test_match_id_must_belong_to_a_game(registry_dir: Path) -> None:
    write_notes(registry_dir, "999999999,dlns-stats,no such game")
    [issue] = errors(issues_in(registry_dir))
    assert (issue.code, issue.line) == (IssueCode.UNKNOWN_REFERENCE, 2)
    assert "999999999" in issue.message


def test_unknown_match_is_not_reported_when_games_failed_to_load(registry_dir: Path) -> None:
    write_notes(registry_dir, "999999999,dlns-stats,no such game")
    path = registry_dir / "games.csv"
    path.write_text(path.read_text().replace("game_key", "key", 1))
    assert IssueCode.UNKNOWN_REFERENCE not in error_codes(issues_in(registry_dir))


def test_committed_notes_cover_the_full_cross_check() -> None:
    notes = load_registry(DATA_REGISTRY).source_notes
    assert {row.value.match_id for row in notes} == CROSS_CHECK_FULL
    assert {row.value.source for row in notes} == {NoteSource.DLNS_STATS}
    named = {row.value.match_id for row in notes if row.value.note.startswith("dlns-stats names ")}
    # Team corrected by hand from the source (games.csv notes): dlns-stats names another team.
    assert named == {57604636, 57615842, 85800473}
    assert all(row.value.note == REVERSED for row in notes if row.value.match_id not in named)
