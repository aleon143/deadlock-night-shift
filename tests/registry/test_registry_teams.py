"""Team ids, date-bounded aliases (Melee Creeps -> Cloud9 from week 64) and alias rules."""

from datetime import date
from pathlib import Path

import pytest
from registry_helpers import Edit, Rows, errors, find, issues_in

from dlns.registry import IssueCode
from dlns.registry.models import Team, TeamAlias
from dlns.registry.teams import TeamResolver, normalize_name

WEEK_40 = date(2026, 5, 28)
WEEK_64 = date(2026, 11, 12)


@pytest.fixture
def resolver() -> TeamResolver:
    teams = [Team(team_id="cloud9", display_name="Cloud9"), Team(team_id="pkp", display_name="PKP")]
    aliases = [
        TeamAlias(alias="Melee Creeps", team_id="cloud9", valid_to=date(2026, 11, 11)),
        TeamAlias(alias="Cloud9", team_id="cloud9", valid_from=WEEK_64),
    ]
    return TeamResolver(teams, aliases)


def test_normalize_name() -> None:
    assert normalize_name("  MELEE   creeps ") == "melee creeps"


@pytest.mark.parametrize("name", ["Melee Creeps", "MELEE CREEPS", "melee  creeps"])
def test_old_name_resolves_before_the_rename(resolver: TeamResolver, name: str) -> None:
    assert resolver.resolve(name, WEEK_40) == "cloud9"


def test_old_name_stops_resolving_after_the_rename(resolver: TeamResolver) -> None:
    assert resolver.resolve("Melee Creeps", WEEK_64) is None
    assert resolver.resolve("Melee Creeps", date(2026, 11, 11)) == "cloud9"


def test_new_name_only_from_the_rename(resolver: TeamResolver) -> None:
    assert resolver.resolve("Cloud9", WEEK_64) == "cloud9"
    # "cloud9" is also the team id, which resolves on any date.
    assert resolver.resolve("CLOUD9", WEEK_40) == "cloud9"


def test_unknown_name(resolver: TeamResolver) -> None:
    assert resolver.resolve("Floormen", WEEK_40) is None
    assert not resolver.is_team("Cloud9")
    assert resolver.is_team("cloud9")


def test_unknown_team_suggests_the_alias_target(registry_dir: Path, edit: Edit) -> None:
    edit("series.csv", lambda rows: rows[1].update(team_b="Melee Creeps"))
    edit("games.csv", lambda rows: _rename_in_games(rows))
    found = errors(issues_in(registry_dir))
    assert {i.code for i in found} == {IssueCode.UNKNOWN_TEAM}
    assert [(i.file, i.line) for i in found] == [
        ("games.csv", 4),
        ("games.csv", 5),
        ("series.csv", 3),
    ]
    assert all("on 2026-05-28 this name means 'cloud9'" in i.message for i in found)


def _rename_in_games(rows: Rows) -> None:
    for key in ("ns-week-40-na-finals-g1", "ns-week-40-na-finals-g2"):
        find(rows, game_key=key)["sapphire_team"] = "Melee Creeps"


def test_alias_must_name_a_known_team(registry_dir: Path, edit: Edit) -> None:
    edit("team_aliases.csv", lambda rows: rows[0].update(team_id="hydra"))
    assert errors(issues_in(registry_dir))[0].code is IssueCode.UNKNOWN_TEAM


def test_alias_dates_must_be_ordered(registry_dir: Path, edit: Edit) -> None:
    edit(
        "team_aliases.csv",
        lambda rows: rows[0].update(valid_from="2026-01-02", valid_to="2026-01-01"),
    )
    assert errors(issues_in(registry_dir))[0].code is IssueCode.BAD_DATE_RANGE


def test_overlapping_aliases_are_refused(registry_dir: Path, edit: Edit) -> None:
    def overlap(rows: Rows) -> None:
        rows.append(
            {
                "alias": "melee creeps",
                "team_id": "floormen",
                "valid_from": "2026-11-01",
                "valid_to": "",
            }
        )

    edit("team_aliases.csv", overlap)
    [issue] = errors(issues_in(registry_dir))
    assert (issue.code, issue.line) == (IssueCode.ALIAS_OVERLAP, 12)


def test_back_to_back_aliases_do_not_overlap(registry_dir: Path, edit: Edit) -> None:
    def reuse(rows: Rows) -> None:
        rows.append(
            {
                "alias": "Melee Creeps",
                "team_id": "floormen",
                "valid_from": "2026-11-12",
                "valid_to": "",
            }
        )

    edit("team_aliases.csv", reuse)
    assert errors(issues_in(registry_dir)) == []


def test_alias_cannot_shadow_another_team_id(registry_dir: Path, edit: Edit) -> None:
    edit(
        "team_aliases.csv",
        lambda rows: rows.append(
            {"alias": "PKP", "team_id": "floormen", "valid_from": "", "valid_to": ""}
        ),
    )
    codes = {i.code for i in errors(issues_in(registry_dir))}
    assert IssueCode.ALIAS_SHADOWS_TEAM in codes
