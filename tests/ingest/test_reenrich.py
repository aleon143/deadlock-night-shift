"""Offline re-enrichment end to end: a temporary registry and archive, no API at all.

The games are the two real maps of the Shift #06 APAC final (AUSKR on amber in both) and
copies of map 2 with other ids, start times and accounts.
"""

import csv
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from ingest_helpers import INGEST_REGISTRY, fixture_payload, modified_payload

from dlns.ingest.archive import Archive
from dlns.ingest.cli import main
from dlns.ingest.reenrich import Action, ReenrichReport, run_reenrich
from dlns.ingest.sync import InvalidRegistryError

MAP_1, MAP_2, MAP_3 = 152324662, 152343093, 152399999
G1, G2, G3 = (f"shift06-apac-finals-g{n}" for n in (1, 2, 3))
AMBER, SAPPHIRE = 0, 1


def set_games(registry_dir: Path, games: dict[str, dict[str, str]]) -> None:
    """Write ``games`` to games.csv: each fixture row (or a new game 3) with new cells."""
    path = registry_dir / "games.csv"
    with (INGEST_REGISTRY / "games.csv").open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames or []
        fixture = {row["game_key"]: row for row in reader}
    fixture[G3] = fixture[G2] | {"game_key": G3, "game_number": "3", "match_id": str(MAP_3)}
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(fixture[key] | cells for key, cells in games.items())


def games(registry_dir: Path) -> dict[str, dict[str, str]]:
    with (registry_dir / "games.csv").open(newline="", encoding="utf-8") as handle:
        return {row["game_key"]: row for row in csv.DictReader(handle)}


def sides(registry_dir: Path, game_key: str) -> tuple[str, str, str]:
    row = games(registry_dir)[game_key]
    return row["status"], row["amber_team"], row["sapphire_team"]


def accounts(team: int) -> list[int]:
    """Accounts on one side of map 2, in a fixed order."""
    players = json.loads(fixture_payload(MAP_2))["match_info"]["players"]
    return sorted(p["account_id"] for p in players if p["team"] == team)


def replacing(swaps: dict[int, int], **changes: Any) -> Callable[[dict[str, Any]], None]:
    """A change to ``match_info``: accounts replaced per ``swaps``, then fields overwritten."""

    def change(info: dict[str, Any]) -> None:
        for player in info["players"]:
            player["account_id"] = swaps.get(player["account_id"], player["account_id"])
        info.update(changes)

    return change


def strangers(replaced: list[int], first: int = 900001) -> dict[int, int]:
    """New account ids for ``replaced``, unknown to every other match."""
    return {account: first + n for n, account in enumerate(replaced)}


ELIGIBLE = {"status": "eligible"}
BLANK = {"status": "eligible_no_sides", "amber_team": "", "sapphire_team": ""}
REVERSED = {"status": "eligible", "amber_team": "team-focus", "sapphire_team": "auskr"}


@pytest.fixture
def final(registry_dir: Path, archive: Archive) -> Path:
    """Both real maps archived; game 1 eligible with its true sides, game 2 without sides."""
    archive.write(MAP_1, fixture_payload(MAP_1))
    archive.write(MAP_2, fixture_payload(MAP_2))
    set_games(registry_dir, {G1: ELIGIBLE, G2: BLANK})
    return registry_dir


def test_blank_sides_are_inferred_from_the_earlier_game(final: Path, archive: Archive) -> None:
    fetch_state = (final / "fetch_state.csv").read_bytes()

    report = run_reenrich(final, archive)

    assert sides(final, G2) == ("eligible", "auskr", "team-focus")
    assert games(final)[G2]["note"] == "sides inferred from rosters: 12 vs 0 known players"
    assert [(c.game_key, c.action, c.detail) for c in report.changes] == [
        (G2, Action.INFERRED, "12 vs 0 known players")
    ]
    assert report.visited == 2
    assert games(final)[G1]["note"] == ""
    assert (final / "fetch_state.csv").read_bytes() == fetch_state


def test_a_second_run_changes_nothing(final: Path, archive: Archive) -> None:
    run_reenrich(final, archive)
    after_first = (final / "games.csv").read_bytes()

    report = run_reenrich(final, archive)

    assert report.changes == ()
    assert (final / "games.csv").read_bytes() == after_first
    assert "Nothing changed." in report.to_markdown()


def test_the_inferred_side_follows_the_payload_not_the_series_order(
    final: Path, archive: Archive
) -> None:
    """The series lists AUSKR first; a map where AUSKR's six play sapphire still comes out right."""
    path = final / "series.csv"
    path.write_text(path.read_text().replace("auskr,team-focus", "team-focus,auskr"))

    run_reenrich(final, archive)

    assert sides(final, G2) == ("eligible", "auskr", "team-focus")


def test_only_earlier_games_are_evidence(final: Path, archive: Archive) -> None:
    """Game 2 has sides, game 1 does not: a later game never decides an earlier one."""
    set_games(final, {G1: BLANK, G2: ELIGIBLE})

    report = run_reenrich(final, archive)

    assert sides(final, G1) == ("eligible_no_sides", "", "")
    assert [(u.game_key, u.votes.stated, u.votes.reverse) for u in report.undecided] == [(G1, 0, 0)]
    assert report.changes == ()


def test_the_registry_row_order_does_not_matter(final: Path, archive: Archive) -> None:
    set_games(final, {G2: BLANK, G1: ELIGIBLE})

    run_reenrich(final, archive)

    assert list(games(final)) == [G2, G1]
    assert sides(final, G2) == ("eligible", "auskr", "team-focus")


def test_a_game_inferred_in_this_run_is_evidence_for_the_next(
    final: Path, archive: Archive
) -> None:
    """Game 3's AUSKR side is three players first seen in game 2, which itself had no sides."""
    newcomers = strangers(accounts(AMBER)[:3])
    archive_copy(archive, MAP_2, replacing(newcomers))
    keep_one = accounts(SAPPHIRE)[1:] + accounts(AMBER)[3:]
    game_3 = replacing(newcomers | strangers(keep_one, first=910001), match_id=MAP_3)
    archive_copy(archive, MAP_3, later(game_3))
    set_games(final, {G1: ELIGIBLE, G2: BLANK, G3: BLANK})

    report = run_reenrich(final, archive)

    assert [(c.game_key, c.detail) for c in report.changes] == [
        (G2, "9 vs 0 known players"),
        (G3, "4 vs 0 known players"),
    ]
    assert sides(final, G3) == ("eligible", "auskr", "team-focus")


def test_clearly_reversed_sides_are_swapped_with_a_note(final: Path, archive: Archive) -> None:
    set_games(final, {G1: ELIGIBLE, G2: REVERSED | {"note": "from the feed"}})

    report = run_reenrich(final, archive)

    assert sides(final, G2) == ("eligible", "auskr", "team-focus")
    assert games(final)[G2]["note"] == (
        "from the feed; sides swapped from source: 12 vs 0 known players"
    )
    assert [c.action for c in report.changes] == [Action.SWAPPED]
    assert report.side_flags == ()
    assert run_reenrich(final, archive).changes == ()


def test_weakly_reversed_sides_are_flagged_and_kept(final: Path, archive: Archive) -> None:
    """Four known players on the reverse sides: a majority, but not a side's worth."""
    unknown = strangers(accounts(AMBER)[2:] + accounts(SAPPHIRE)[2:])
    archive_copy(archive, MAP_2, replacing(unknown))
    set_games(final, {G1: ELIGIBLE, G2: REVERSED})
    before = (final / "games.csv").read_bytes()

    report = run_reenrich(final, archive)

    assert (final / "games.csv").read_bytes() == before
    assert report.changes == ()
    assert [(f.game_key, f.match_id) for f in report.side_flags] == [(G2, MAP_2)]
    assert "4 known players support auskr on amber" in report.side_flags[0].message
    assert "weak evidence" in report.side_flags[0].message


def test_sides_a_person_confirmed_are_left_alone(final: Path, archive: Archive) -> None:
    set_games(final, {G1: ELIGIBLE, G2: REVERSED | {"note": "sides confirmed on the VOD"}})

    report = run_reenrich(final, archive)

    assert sides(final, G2) == ("eligible", "team-focus", "auskr")
    assert report.changes == ()
    assert report.side_flags == ()


def test_sides_filled_in_by_discovery_promote_the_game(final: Path, archive: Archive) -> None:
    """Regression: discovery filled the teams, and the game stayed ``eligible_no_sides``."""
    set_games(final, {G1: ELIGIBLE, G2: {"status": "eligible_no_sides"}})

    report = run_reenrich(final, archive)

    assert sides(final, G2) == ("eligible", "auskr", "team-focus")
    assert games(final)[G2]["note"] == ""
    assert [(c.game_key, c.action) for c in report.changes] == [(G2, Action.PROMOTED)]


def test_filled_in_sides_are_promoted_without_any_history(final: Path, archive: Archive) -> None:
    set_games(final, {G2: {"status": "eligible_no_sides"}})

    run_reenrich(final, archive)

    assert sides(final, G2) == ("eligible", "auskr", "team-focus")


def test_a_named_team_that_fields_no_known_player_blocks_the_inference(
    final: Path, archive: Archive
) -> None:
    """Six AUSKR players against six strangers: 6 vs 0, but is the opponent Team Focus?"""
    archive_copy(archive, MAP_2, replacing(strangers(accounts(SAPPHIRE))))

    report = run_reenrich(final, archive)

    assert sides(final, G2) == ("eligible_no_sides", "", "")
    assert [(u.votes.stated, u.votes.reverse, u.absent) for u in report.undecided] == [
        (6, 0, ("team-focus",))
    ]
    assert "no recent player of team-focus is in this lobby" in report.to_markdown()


def test_a_stated_team_that_fields_no_known_player_is_flagged(
    final: Path, archive: Archive
) -> None:
    archive_copy(archive, MAP_2, replacing(strangers(accounts(SAPPHIRE))))
    set_games(final, {G1: ELIGIBLE, G2: ELIGIBLE})

    report = run_reenrich(final, archive)

    assert report.changes == ()
    assert [f.game_key for f in report.side_flags] == [G2]
    assert "no recent player of team-focus" in report.side_flags[0].message


def test_a_lineup_the_build_would_refuse_is_rejected(final: Path, archive: Archive) -> None:
    def duplicate_hero(info: dict[str, Any]) -> None:
        info["players"][1]["hero_id"] = info["players"][0]["hero_id"]

    archive_copy(archive, MAP_2, duplicate_hero)
    set_games(final, {G1: ELIGIBLE, G2: ELIGIBLE})
    fetch_state = (final / "fetch_state.csv").read_bytes()

    report = run_reenrich(final, archive)

    row = games(final)[G2]
    assert row["status"] == "rejected"
    assert row["note"].startswith("rejected: unusable lineup: duplicate hero id ")
    assert [c.action for c in report.changes] == [Action.REJECTED]
    assert (final / "fetch_state.csv").read_bytes() == fetch_state
    assert run_reenrich(final, archive).visited == 1, "a rejected game is not revisited"


def test_a_rejected_game_is_not_evidence(final: Path, archive: Archive) -> None:
    archive_copy(archive, MAP_1, lambda info: info.update(match_mode=1))

    report = run_reenrich(final, archive)

    assert games(final)[G1]["status"] == "rejected"
    assert sides(final, G2) == ("eligible_no_sides", "", "")
    assert [u.game_key for u in report.undecided] == [G2]


def test_unarchived_and_unreadable_games_are_skipped(final: Path, archive: Archive) -> None:
    archive.path_for(MAP_1).unlink()
    archive.path_for(MAP_2).write_bytes(b"not gzip")
    before = (final / "games.csv").read_bytes()

    report = run_reenrich(final, archive)

    assert (final / "games.csv").read_bytes() == before
    assert [(s.game_key, s.reason.split(":")[0]) for s in report.skipped] == [
        (G1, "match is not in the archive"),
        (G2, "archived payload is unreadable"),
    ]
    assert report.visited == 0


def test_games_sync_has_not_accepted_are_not_touched(final: Path, archive: Archive) -> None:
    set_games(final, {G1: {"status": "pending_api"}, G2: BLANK})

    report = run_reenrich(final, archive)

    assert games(final)[G1]["status"] == "pending_api"
    assert report.visited == 1


def test_invalid_registry_is_refused_untouched(final: Path, archive: Archive) -> None:
    set_games(final, {G1: ELIGIBLE, G2: BLANK | {"status": "eligible"}})
    before = (final / "games.csv").read_bytes()

    with pytest.raises(InvalidRegistryError):
        run_reenrich(final, archive)
    assert (final / "games.csv").read_bytes() == before


def test_command_line_prints_and_writes_the_summary(
    final: Path, archive: Archive, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    summary_path, step_path = tmp_path / "run.json", tmp_path / "step.md"
    outputs = ["--json", str(summary_path), "--step-summary", str(step_path)]
    code = main(["--registry", str(final), "reenrich", "--archive", str(archive.root), *outputs])

    assert code == 0
    printed = capsys.readouterr().out
    assert printed.startswith("## Ingest `reenrich`\n")
    assert "| 2 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |" in printed
    assert (
        f"| `{G2}` | {MAP_2} | sides inferred: amber auskr, sapphire team-focus "
        "(12 vs 0 known players) |"
    ) in printed
    assert step_path.read_text() == printed
    summary = json.loads(summary_path.read_text())
    assert summary["changed"] == 1
    assert summary["changes"][0] == {
        "game_key": G2,
        "match_id": MAP_2,
        "action": "sides inferred",
        "status": "eligible",
        "amber_team": "auskr",
        "sapphire_team": "team-focus",
        "detail": "12 vs 0 known players",
    }


def test_command_line_refuses_an_invalid_registry(
    final: Path, archive: Archive, capsys: pytest.CaptureFixture[str]
) -> None:
    set_games(final, {G1: ELIGIBLE, G2: BLANK | {"status": "eligible"}})
    assert main(["--registry", str(final), "reenrich", "--archive", str(archive.root)]) == 2
    assert "status eligible needs amber_team" in capsys.readouterr().err


def test_report_json_lists_what_is_left_open() -> None:
    report = ReenrichReport(visited=0)
    assert report.to_json() == {
        "visited": 0,
        "changed": 0,
        "changes": [],
        "side_flags": [],
        "undecided": [],
        "skipped": [],
    }


def later(change: Callable[[dict[str, Any]], None]) -> Callable[[dict[str, Any]], None]:
    """``change``, then a start one hour after map 2's."""

    def moved(info: dict[str, Any]) -> None:
        change(info)
        info["start_time"] += 3600

    return moved


def archive_copy(archive: Archive, match_id: int, change: Callable[[dict[str, Any]], None]) -> None:
    """Archive a changed copy of a real map under ``match_id``, replacing what is there."""
    source = MAP_1 if match_id == MAP_1 else MAP_2
    archive.path_for(match_id).unlink(missing_ok=True)
    archive.write(match_id, modified_payload(source, change))
