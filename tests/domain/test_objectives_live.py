"""Live re-verification of the objective table against the bulk endpoint's names.

Deselected in CI (``-m "not network"``); run with ``pytest -m network`` to re-check.
"""

from __future__ import annotations

from collections import defaultdict

import httpx
import pytest

from dlns.api import MatchMetadata
from dlns.domain.objectives import OBJECTIVE_SPECS

BULK_URL = "https://api.deadlock-api.com/v1/matches/metadata"


@pytest.mark.network
def test_numeric_ids_match_bulk_names(matches: dict[int, MatchMetadata]) -> None:
    params = {
        "match_ids": ",".join(str(m) for m in matches),
        "match_mode": "private_lobby",
        "include_objectives": "true",
    }
    response = httpx.get(BULK_URL, params=params, timeout=30.0)
    response.raise_for_status()
    candidates: dict[int, set[str]] = defaultdict(set)
    for row in response.json():
        named: dict[tuple[int, int, int, int], set[str]] = defaultdict(set)
        for o in row["objectives"]:
            key = (
                int(o["team"][-1]),
                o["destroyed_time_s"],
                o["first_damage_time_s"],
                o["player_damage"],
            )
            named[key].add(o["team_objective"])
        for o in matches[row["match_id"]].match_info.objectives:
            key = (o.team, o.destroyed_time_s, o.first_damage_time_s, o.player_damage)
            names = named[key]
            assert OBJECTIVE_SPECS[o.team_objective_id].name in names
            if len(names) == 1:
                candidates[o.team_objective_id] |= names
    assert candidates == {k: {s.name} for k, s in OBJECTIVE_SPECS.items()}
