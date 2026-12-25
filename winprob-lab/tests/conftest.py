"""A small synthetic match in both payload shapes, and access to the real data when present."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

import pytest

from winprob_lab.paths import archive_dir

TIMES = (180, 360, 540, 600)  # the last sample is the end of the match
BULK_OBJECTIVE = {
    1: "Tier1Lane1", 3: "Tier1Lane3", 5: "Tier2Lane1", 10: "BarrackBossLane1",
    14: "TitanShieldGenerator1", 9: "Titan", 0: "Core",
}  # fmt: skip


def _stats(slot: int, team: int) -> list[dict[str, int]]:
    out = []
    for i, t in enumerate(TIMES):
        # Amber (team 0) earns a little more; values differ per player and per sample.
        out.append(
            {
                "time_stamp_s": t,
                "net_worth": 1000 * (i + 1) + 10 * slot + (200 * (i + 1) if team == 0 else 0),
                "level": 3 * (i + 1) + (1 if team == 0 else 0),
                "max_health": 700 + 100 * i + slot,
                "boss_damage": 50 * i * (2 if team == 0 else 1),
                "player_damage": 400 * (i + 1) + slot,
                "player_damage_taken": 300 * (i + 1),
                "player_healing": 20 * i,
                "creep_kills": 10 * (i + 1),
                "neutral_kills": i,
                "denies": i,
                "assists": i,
            }
        )
    return out


def synthetic(shape: str = "match") -> dict[str, Any]:
    """Amber wins. Events: sapphire slot 7 dies at 100 (10 s), again at 350 (30 s, so dead at
    360); amber slot 1 dies to creeps at 500 (60 s, dead at 540). Amber loses its lane-1
    guardian at 200; sapphire loses guardians at 150 and 300, a walker at 400, a base guardian
    at 450, a shrine at 520 and the Patron's first phase at 535. Mid Boss: amber claims at 345
    (visible from 355), sapphire at 535 (visible from 545, after the last usable sample)."""
    bulk = shape == "bulk"
    team = (lambda n: f"Team{n}") if bulk else (lambda n: n)
    players = []
    for slot in range(1, 13):
        side = 0 if slot <= 6 else 1
        deaths: list[dict[str, int]] = []
        if slot == 7:
            deaths = [
                {"game_time_s": 100, "death_duration_s": 10, "killer_player_slot": 2},
                {"game_time_s": 350, "death_duration_s": 30, "killer_player_slot": 3},
            ]
        if slot == 1:
            deaths = [{"game_time_s": 500, "death_duration_s": 60, "killer_player_slot": 0}]
        players.append(
            {
                "account_id": 1000 + slot,  # must never reach a stored file or an input
                "player_slot": slot,
                "team": team(side),
                "hero_id": slot,
                "abandon_match_time_s": 0,
                "net_worth": 99999,
                "stats": _stats(slot, side),
                "death_details": deaths,
                "items": [{"game_time_s": 30, "item_id": 5, "sold_time_s": 0}],
            }
        )
    objectives = []
    for owner, oid, destroyed in (
        (0, 1, 200), (0, 3, 0),
        (1, 1, 150), (1, 3, 300), (1, 5, 400), (1, 10, 450), (1, 14, 520), (1, 9, 535),
        (1, 0, 600),
    ):  # fmt: skip
        row: dict[str, Any] = {"team": team(owner), "destroyed_time_s": destroyed}
        row |= {"team_objective": BULK_OBJECTIVE[oid]} if bulk else {"team_objective_id": oid}
        row |= {"player_damage": 4000, "first_damage_time_s": 60}
        objectives.append(row)
    info = {
        "match_id": 42,
        "start_time": "2026-12-01 00:00:00" if bulk else 1796083200,
        "duration_s": 600,
        "winning_team": team(0),
        "players": players,
        "objectives": objectives,
        "mid_boss": [
            {"team_killed": team(0), "team_claimed": team(0), "destroyed_time_s": 345},
            {"team_killed": team(1), "team_claimed": team(1), "destroyed_time_s": 535},
        ],
    }
    return info if bulk else {"match_info": info}


@pytest.fixture
def match_payload() -> dict[str, Any]:
    return synthetic("match")


@pytest.fixture
def bulk_payload() -> dict[str, Any]:
    return synthetic("bulk")


def archive_payloads(limit: int) -> list[dict[str, Any]]:
    """Every ``len // limit``-th payload of the Night Shift archive (empty when it is absent)."""
    paths = sorted(Path(archive_dir()).glob("*.json.gz"))
    step = max(1, len(paths) // limit)
    out = []
    for path in paths[::step][:limit]:
        with gzip.open(path, "rt") as fh:
            out.append(json.load(fh))
    return out
