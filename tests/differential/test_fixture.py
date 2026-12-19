"""The committed differential fixture is current, valid and covers the cases it claims to."""

from __future__ import annotations

import json
import math
import os
from collections.abc import Iterator
from typing import Any

import duckdb
import pytest
from db.conftest import M1, M2, M3

from dlns.contracts import Contracts

from .reference import FIXTURE_PATH, SCOPES, build_fixture, render_fixture
from .scenario import M5, M6, M7, build_database

#: Set to 1 to rewrite the committed fixture instead of comparing against it.
UPDATE_ENV = "DLNS_UPDATE_FIXTURES"


@pytest.fixture(scope="module")
def database() -> Iterator[duckdb.DuckDBPyConnection]:
    con = build_database()
    yield con
    con.close()


@pytest.fixture(scope="module")
def fixture(database: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    return build_fixture(database)


def _differences(actual: Any, expected: Any, path: str = "$") -> list[str]:
    """Paths where two JSON values differ; floats may differ by rounding noise only."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        if actual.keys() != expected.keys():
            return [f"{path}: keys {sorted(actual)} != {sorted(expected)}"]
        return [d for k in expected for d in _differences(actual[k], expected[k], f"{path}.{k}")]
    if isinstance(expected, list) and isinstance(actual, list):
        if len(actual) != len(expected):
            return [f"{path}: {len(actual)} items != {len(expected)}"]
        return [
            d
            for i, (a, e) in enumerate(zip(actual, expected, strict=True))
            for d in _differences(a, e, f"{path}[{i}]")
        ]
    if isinstance(expected, float) and isinstance(actual, float):
        same = math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-12)
    else:
        same = type(actual) is type(expected) and actual == expected
    return [] if same else [f"{path}: {actual!r} != {expected!r}"]


def test_committed_fixture_is_current(fixture: dict[str, Any]) -> None:
    """Fails when the SQL, the toy data or a fact view changed without refreshing the file."""
    if os.environ.get(UPDATE_ENV) == "1":
        FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)
        FIXTURE_PATH.write_text(render_fixture(fixture) + "\n", encoding="utf-8")
    assert FIXTURE_PATH.exists(), f"missing fixture; run with {UPDATE_ENV}=1"
    committed = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    # Compare through JSON so both sides have the same types (lists, not tuples).
    current = json.loads(render_fixture(fixture))
    differences = _differences(committed, current)
    assert not differences, (
        f"{FIXTURE_PATH.name} is stale; refresh with {UPDATE_ENV}=1 uv run pytest "
        f"tests/differential\n" + "\n".join(differences[:20])
    )


@pytest.mark.parametrize("kind", ["player_match", "team_match", "hero_match"])
def test_exported_facts_follow_their_contract(fixture: dict[str, Any], kind: str) -> None:
    validator = Contracts().validator(f"facts-{kind.replace('_', '-')}")
    document = json.loads(json.dumps(fixture["facts"][kind]))
    assert [e.message for e in validator.iter_errors(document)] == []


def test_scope_list_is_about_twenty_and_uniquely_named() -> None:
    names = [scope.name for scope in SCOPES]
    assert len(set(names)) == len(names)
    assert len(SCOPES) >= 20


def _expected(fixture: dict[str, Any], name: str) -> dict[str, Any]:
    (scope,) = [s for s in fixture["scopes"] if s["name"] == name]
    expected: dict[str, Any] = scope["expected"]
    return expected


def test_scenario_holds_the_edge_cases(database: duckdb.DuckDBPyConnection) -> None:
    """The cases the scope list relies on are really in the fact views."""

    def matches(sql: str) -> set[int]:
        return {row[0] for row in database.execute(sql).fetchall()}

    player, team = "v_player_match_facts", "v_team_match_facts"
    assert matches(f"SELECT match_id FROM {player} WHERE status = 'eligible_no_sides'") == {M3, M7}
    assert matches(f"SELECT match_id FROM {player} WHERE abandoned = 1") == {M2, M6}
    assert matches(f"SELECT match_id FROM {player} WHERE damage IS NULL") == {M2}
    assert matches(f"SELECT match_id FROM {player} WHERE healing IS NULL") == {M5}
    assert matches(f"SELECT match_id FROM {team} WHERE first_guardian_decided = 0") == {M5, M6}
    assert matches(f"SELECT match_id FROM {team} WHERE soul_lead_720 IS NULL") == {M5, M6}
    assert matches(f"SELECT match_id FROM {team} WHERE comeback_wins = 1") == {M2}
    # Winners whose snapshots cannot tell whether the win was a comeback.
    assert matches(f"SELECT match_id FROM {team} WHERE wins = 1 AND comeback_decided_wins = 0") == {
        M1,
        M6,
    }
    assert matches(f"SELECT match_id FROM {team} WHERE match_mid_boss_claims = 0") == {M2, M5}


def test_reference_agrees_with_hand_computed_values(fixture: dict[str, Any]) -> None:
    """Anchor the SQL itself: a few values worked out by hand from the scenario docstrings."""
    everything = _expected(fixture, "unfiltered")
    assert everything["scope_matches"] == 6
    assert everything["all_teams"]["games"] == 8
    # Amber won M2 and M5, sapphire won M1 and M6.
    assert everything["all_teams"]["side_split"]["amber"]["value"] == pytest.approx(0.5)
    # Comebacks: M2 is one, M5 is known not to be; M1 and M6 are undecided.
    assert everything["all_teams"]["comeback_rate"]["numerator"] == 1
    assert everything["all_teams"]["comeback_rate"]["denominator"] == 2
    # Wilson 95% interval for 1 of 2.
    assert everything["all_teams"]["comeback_rate"]["low"] == pytest.approx(0.0945312, abs=1e-6)
    assert everything["all_teams"]["comeback_rate"]["high"] == pytest.approx(0.9054688, abs=1e-6)

    # Bans: M1, M5 and M7 are drafted. 901 is banned in M1 and M5, so 2 of 3.
    heroes = {h["hero_id"]: h for h in everything["heroes"]}
    assert heroes[901]["picks"] == 0
    assert heroes[901]["ban_rate"]["numerator"] == 2
    assert heroes[901]["ban_rate"]["denominator"] == 3
    # Under side=sapphire M7 (no sides) leaves both terms: 2 drafted games, 903 banned once.
    sapphire = {h["hero_id"]: h for h in _expected(fixture, "side sapphire")["heroes"]}
    assert sapphire[903]["ban_rate"]["numerator"] == 1
    assert sapphire[903]["ban_rate"]["denominator"] == 2
    # A scope with a game but no draft: unavailable, not 0.
    undrafted = _expected(fixture, "event: only an eligible_no_sides game (no team rows)")
    assert undrafted["scope_matches"] == 1
    assert undrafted["heroes"]
    assert all(h["bans"] == 0 and h["ban_rate"]["value"] is None for h in undrafted["heroes"])

    empty = _expected(fixture, "region without games (every denominator is zero)")
    assert empty["scope_matches"] == 0
    assert empty["players"] == empty["teams"] == empty["heroes"] == []
    assert empty["all_players"]["win_rate"] == {
        "numerator": 0,
        "denominator": 0,
        "value": None,
        "low": None,
        "high": None,
        "low_sample": True,
    }
    assert empty["all_players"]["kda"] == {"value": None, "n": 0}

    amber = _expected(fixture, "side amber (eligible_no_sides games leave both terms)")
    assert amber["scope_matches"] == 4
    # Hero 25 was amber in M1, M5 and M6 and sapphire in M2 (sides swapped).
    (warden,) = [h for h in amber["heroes"] if h["hero_id"] == 25]
    assert (warden["pick_rate"]["numerator"], warden["pick_rate"]["denominator"]) == (3, 4)
