"""Build rules: what stops a build, patch boundaries, determinism and offline operation."""

from __future__ import annotations

import socket
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from dlns.build import BuildError, MissingArchiveError, main, patch_of_match
from dlns.db import TABLES
from dlns.registry.models import Draft, Patch

from .conftest import M1, M2, WEEK1, Workspace, finals_game, load_payload

M1_START = datetime(2026, 12, 11, 10, 31, 37, tzinfo=UTC)


def patch(patch_id: str, effective: datetime, *, is_gameplay: bool = True) -> Patch:
    return Patch(
        patch_id=patch_id, label=patch_id, effective_utc=effective, is_gameplay=is_gameplay
    )


def table_contents(space: Workspace) -> dict[str, list[tuple[Any, ...]]]:
    with space.connect() as con:
        return {
            table: sorted(con.execute(f"SELECT * FROM {table}").fetchall(), key=repr)
            for table in TABLES
        }


def match_patches(space: Workspace) -> dict[int, str | None]:
    with space.connect() as con:
        return dict(con.execute("SELECT match_id, patch_id FROM match").fetchall())


def draft_rows(match_id: int, amber: list[int], sapphire: list[int]) -> list[Draft]:
    rows = [
        Draft(match_id=match_id, side="amber", kind="ban", hero_id=1),
        Draft(match_id=match_id, side="sapphire", kind="ban", hero_id=2),
    ]
    for side, heroes in (("amber", amber), ("sapphire", sapphire)):
        rows += [Draft(match_id=match_id, side=side, kind="pick", hero_id=h) for h in heroes]
    return rows


def side_heroes(workspace: Workspace, match_id: int) -> dict[str, list[int]]:
    workspace.build()
    with workspace.connect() as con:
        rows = con.execute(
            "SELECT side, hero_id FROM player_match WHERE match_id = ? ORDER BY hero_id",
            [match_id],
        ).fetchall()
    return {s: [h for side, h in rows if side == s] for s in ("amber", "sapphire")}


def test_draft_picks_must_match_match_heroes(workspace: Workspace) -> None:
    heroes = side_heroes(workspace, M1)
    spare = next(h for h in range(1, 400) if h not in {1, 2, *heroes["amber"], *heroes["sapphire"]})
    amber = [*heroes["amber"][:5], spare]
    workspace.drafts = draft_rows(M1, amber, heroes["sapphire"])
    with pytest.raises(BuildError, match=str(M1)):
        workspace.build()


def test_matching_draft_builds(workspace: Workspace) -> None:
    heroes = side_heroes(workspace, M1)
    workspace.drafts = draft_rows(M1, heroes["amber"], heroes["sapphire"])
    workspace.build()
    with workspace.connect() as con:
        assert con.execute("SELECT SUM(drafted) FROM v_match_scope").fetchone() == (1,)


def test_draft_of_a_game_that_does_not_count_is_a_registry_error(workspace: Workspace) -> None:
    heroes = side_heroes(workspace, M1)
    workspace.games.append(finals_game(3, 900000003, status="rejected", note="wrong mode"))
    workspace.drafts = draft_rows(900000003, heroes["amber"], heroes["sapphire"])
    with pytest.raises(BuildError, match="does not count") as caught:
        workspace.build()
    assert "disagree with the match data" not in str(caught.value)


def test_draft_of_a_pending_game_is_not_checked_against_match_heroes(workspace: Workspace) -> None:
    heroes = side_heroes(workspace, M1)
    workspace.games[1] = finals_game(2, M2, status="pending_api")
    (workspace.archive_dir / f"{M2}.json.gz").unlink()
    workspace.drafts = draft_rows(M2, heroes["amber"], heroes["sapphire"])
    workspace.build()
    with workspace.connect() as con:
        assert con.execute("SELECT SUM(drafted) FROM v_match_scope").fetchone() == (0,)


def test_draft_hero_must_be_a_known_hero(workspace: Workspace) -> None:
    heroes = side_heroes(workspace, M1)
    rows = draft_rows(M1, heroes["amber"], heroes["sapphire"])
    rows[0] = Draft(match_id=M1, side="amber", kind="ban", hero_id=987654)
    workspace.drafts = rows
    with pytest.raises(BuildError, match=rf"{M1}.*987654"):
        workspace.build()


# --- failures -----------------------------------------------------------------------------


def test_missing_archive_fails_and_keeps_the_previous_database(workspace: Workspace) -> None:
    workspace.build()
    before = workspace.output.read_bytes()
    (workspace.archive_dir / f"{M2}.json.gz").unlink()
    with pytest.raises(MissingArchiveError, match=rf"shift06-apac-finals-g2.*{M2}\.json\.gz"):
        workspace.build()
    assert workspace.output.read_bytes() == before
    assert [p.name for p in workspace.output.parent.iterdir()] == [workspace.output.name]


def test_missing_archive_of_a_game_without_sides_fails_too(workspace: Workspace) -> None:
    (workspace.archive_dir / f"{WEEK1}.json.gz").unlink()
    with pytest.raises(MissingArchiveError, match=f"ns-week-01-m{WEEK1}"):
        workspace.build()
    assert not workspace.output.exists()


def test_duplicate_hero_fails_with_the_game_and_hero(workspace: Workspace) -> None:
    payload = load_payload(M1)
    players = payload["match_info"]["players"]
    players[1]["hero_id"] = players[0]["hero_id"]
    workspace.archive(payload)
    with pytest.raises(
        BuildError, match=rf"shift06-apac-finals-g1 \(match {M1}\): duplicate hero id"
    ):
        workspace.build()
    assert not workspace.output.exists()


def test_uneven_sides_fail(workspace: Workspace) -> None:
    payload = load_payload(M1)
    amber_player = next(p for p in payload["match_info"]["players"] if p["team"] == 0)
    amber_player["team"] = 1
    workspace.archive(payload)
    with pytest.raises(BuildError, match="expected 6 players per side, found 5 amber and 7"):
        workspace.build()


def test_repeated_account_fails(workspace: Workspace) -> None:
    payload = load_payload(M1)
    players = payload["match_info"]["players"]
    players[1]["account_id"] = players[0]["account_id"]
    workspace.archive(payload)
    with pytest.raises(BuildError, match=f"duplicate account id {players[0]['account_id']}"):
        workspace.build()


def test_every_shape_problem_is_named(workspace: Workspace) -> None:
    payload = load_payload(M1)
    players = payload["match_info"]["players"]
    players[1]["hero_id"] = players[0]["hero_id"]
    next(p for p in players if p["team"] == 0)["team"] = 1
    workspace.archive(payload)
    with pytest.raises(BuildError, match="found 5 amber and 7 sapphire; duplicate hero id"):
        workspace.build()


def test_archive_file_holding_another_match_fails(workspace: Workspace) -> None:
    workspace.archive(load_payload(M2), match_id=M1)
    with pytest.raises(BuildError, match=f"holds match {M2}, expected {M1}"):
        workspace.build()


def test_corrupt_archive_file_fails(workspace: Workspace) -> None:
    (workspace.archive_dir / f"{M1}.json.gz").write_bytes(b"not gzip")
    with pytest.raises(BuildError, match="cannot read"):
        workspace.build()


def test_hero_missing_from_the_pinned_file_fails(workspace: Workspace) -> None:
    payload = load_payload(M1)
    payload["match_info"]["players"][0]["hero_id"] = 99999
    workspace.archive(payload)
    with pytest.raises(BuildError, match=r"hero id 99999 is not in .*heroes\.json"):
        workspace.build()


def test_unknown_objective_id_fails(workspace: Workspace) -> None:
    payload = load_payload(M1)
    payload["match_info"]["objectives"][0]["team_objective_id"] = 2
    workspace.archive(payload)
    with pytest.raises(BuildError, match="unknown team_objective_id 2"):
        workspace.build()


def test_registry_errors_stop_the_build(workspace: Workspace) -> None:
    workspace.games.append(finals_game(3, M1))
    with pytest.raises(BuildError, match="duplicate-match-id"):
        workspace.build()


def test_games_that_do_not_count_are_not_read(workspace: Workspace) -> None:
    workspace.games[1] = finals_game(2, M2, status="pending_api")
    workspace.games.append(finals_game(3, 900000003, status="rejected", note="wrong mode"))
    (workspace.archive_dir / f"{M2}.json.gz").unlink()
    report = workspace.build()
    assert report.matches == 2
    assert set(match_patches(workspace)) == {M1, WEEK1}


# --- field rules on edited payloads ---------------------------------------------------------


def test_abandon_time_and_missing_samples(workspace: Workspace) -> None:
    payload = load_payload(M1)
    by_slot = {p["player_slot"]: p for p in payload["match_info"]["players"]}
    by_slot[3]["abandon_match_time_s"] = 600
    by_slot[4]["stats"] = []
    payload["match_info"]["match_paths"] = None
    workspace.archive(payload)
    report = workspace.build()
    with workspace.connect() as con:
        rows = con.execute(
            "SELECT player_slot, abandoned_s, damage, healing, net_worth FROM player_match"
            " WHERE match_id = ? AND player_slot IN (3, 4) ORDER BY player_slot",
            [M1],
        ).fetchall()
        facts = con.execute(
            "SELECT SUM(abandoned), COUNT(damage), COUNT(*) FROM v_player_match_facts"
            " WHERE match_id = ?",
            [M1],
        ).fetchall()
        team_damage = con.execute(
            "SELECT side, damage IS NULL FROM v_team_match_facts WHERE match_id = ? ORDER BY side",
            [M1],
        ).fetchall()
    assert rows == [(3, 600, 42863, 15726, 54646), (4, None, None, None, 39200)]
    assert facts == [(1, 11, 12)]
    # A side with a player without damage has no team damage: a partial sum is not a total.
    assert team_damage == [("amber", True), ("sapphire", False)]
    # Without position trails no lane can be observed for this match.
    assert report.null_lanes == 12


def test_roster_spell_ends_when_a_player_changes_team(workspace: Workspace) -> None:
    # The same twelve players three times; in the middle game the registry has the teams on
    # the other sides, so every player goes A, B, A: three spells, never one of two games.
    third = load_payload(M1)
    third["match_info"]["match_id"] = 900000009
    third["match_info"]["start_time"] += 86_400
    workspace.archive(third)
    workspace.games[1] = finals_game(2, M2, amber="team-focus")
    workspace.games.append(finals_game(3, 900000009))
    workspace.build()
    with workspace.connect() as con:
        spells = con.execute(
            "SELECT team_id, first_match_id, last_match_id, games FROM roster_spell"
            " WHERE account_id = 446919781 ORDER BY first_start"
        ).fetchall()
        total = con.execute("SELECT COUNT(*), SUM(games) FROM roster_spell").fetchall()
    assert spells == [
        ("auskr", M1, M1, 1),
        ("team-focus", M2, M2, 1),
        ("auskr", 900000009, 900000009, 1),
    ]
    assert total == [(36, 36)]


# --- patches ------------------------------------------------------------------------------


def test_patch_of_match_boundaries() -> None:
    second = timedelta(seconds=1)
    old = patch("old", M1_START - timedelta(days=30))
    assert patch_of_match(M1_START, []) is None
    assert patch_of_match(M1_START, [patch("new", M1_START + second), old]) == "old"
    assert patch_of_match(M1_START, [patch("new", M1_START), old]) == "new"
    assert patch_of_match(M1_START, [patch("new", M1_START - second), old]) == "new"
    assert patch_of_match(M1_START, [patch("future", M1_START + second)]) is None


def test_patch_of_match_ignores_non_gameplay_patches_and_row_order() -> None:
    old = patch("old", M1_START - timedelta(days=30))
    event = patch("event", M1_START - timedelta(days=1), is_gameplay=False)
    assert patch_of_match(M1_START, [old, event]) == "old"
    assert patch_of_match(M1_START, [event]) is None
    twins = [patch("b", M1_START), patch("a", M1_START)]
    assert patch_of_match(M1_START, twins) == patch_of_match(M1_START, twins[::-1]) == "b"


def test_build_assigns_patches_across_a_boundary(workspace: Workspace) -> None:
    m2_start = datetime.fromtimestamp(load_payload(M2)["match_info"]["start_time"], tz=UTC)
    workspace.patches = [
        patch("autumn", datetime(2026, 11, 30, 15, 16, 39, tzinfo=UTC)),
        patch("holiday-event", M1_START - timedelta(hours=1), is_gameplay=False),
        # Goes live in the very second M2 starts: M1 (74 minutes earlier) keeps the old patch.
        patch("between-maps", m2_start),
    ]
    workspace.build()
    assert match_patches(workspace) == {M1: "autumn", M2: "between-maps", WEEK1: None}
    with workspace.connect() as con:
        facts = con.execute(
            "SELECT DISTINCT match_id, patch_id FROM v_team_match_facts ORDER BY match_id"
        ).fetchall()
    assert facts == [(M1, "autumn"), (M2, "between-maps")]


def test_patch_one_second_after_the_start_does_not_apply(workspace: Workspace) -> None:
    workspace.patches = [patch("late", M1_START + timedelta(seconds=1))]
    workspace.build()
    assert match_patches(workspace) == {M1: None, M2: "late", WEEK1: None}


# --- determinism and isolation ------------------------------------------------------------


def test_two_builds_give_identical_tables(workspace: Workspace, tmp_path: Path) -> None:
    workspace.patches = [patch("autumn", datetime(2026, 11, 30, 15, 16, 39, tzinfo=UTC))]
    workspace.build()
    first = table_contents(workspace)
    workspace.build()
    assert table_contents(workspace) == first
    assert all(first[table] for table in TABLES if table not in {"team_alias", "player", "draft"})


def test_build_never_opens_a_socket(workspace: Workspace, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("the build tried to use the network")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    assert workspace.build().matches == 3


def test_build_package_does_not_load_an_http_client() -> None:
    code = "import sys, dlns.build; sys.exit('httpx' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


# --- report and command line --------------------------------------------------------------


def test_report_counts_null_lanes(workspace: Workspace) -> None:
    report = workspace.build()
    assert (report.matches, report.player_rows, report.null_lanes) == (3, 36, 0)
    assert "3 matches, 36 player rows, 0 without an observed lane" in report.summary


def test_main_builds_and_reports(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    workspace.write_registry()
    args = [
        "--registry",
        str(workspace.registry_dir),
        "--archive",
        str(workspace.archive_dir),
        "--heroes",
        str(workspace.heroes_path),
        "--out",
        str(workspace.output),
    ]
    assert main(args) == 0
    assert "3 matches" in capsys.readouterr().out
    (workspace.archive_dir / f"{M1}.json.gz").unlink()
    assert main(args) == 1
    assert "build failed: game shift06-apac-finals-g1" in capsys.readouterr().err
