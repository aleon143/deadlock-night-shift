"""Synthetic fixtures: payloads in both API shapes and a learnable snapshot dataset."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

OBJECTIVE_NAMES = {1: "Tier1Lane1", 3: "Tier1Lane3", 5: "Tier2Lane1", 12: "BarrackBossLane1",
                   10: "TitanShieldGenerator1", 9: "Titan", 0: "Core"}  # fmt: skip


def make_payload(shape: str = "per_match") -> dict:
    """A 20-minute match. Amber (team 0) wins. Snapshots at 180, 360, 540 and the end (600)."""
    times = [180, 360, 540, 600]
    players = []
    for slot in range(1, 13):
        team = 0 if slot <= 6 else 1
        base = 1000 if team == 0 else 900
        players.append(
            {
                "account_id": slot,
                "player_slot": slot,
                "team": team,
                "kills": 99,  # deliberately wrong: features must not use top-level K/D/A
                "stats": [
                    {"time_stamp_s": t, "net_worth": base * (i + 1) + slot, "kills": 99}
                    for i, t in enumerate(times)
                ],
                "death_details": [],
            }
        )
    by_slot = {p["player_slot"]: p for p in players}
    # Sapphire slot 7 dies at 100 (20 s), again at 350 (30 s: dead at t=360) and at 560.
    by_slot[7]["death_details"] = [
        {"game_time_s": 100, "death_duration_s": 20, "killer_player_slot": 1},
        {"game_time_s": 350, "death_duration_s": 30, "killer_player_slot": 1},
        {"game_time_s": 355, "death_duration_s": 30, "killer_player_slot": 1},  # overlapping
        {"game_time_s": 560, "death_duration_s": 40, "killer_player_slot": 2},
    ]
    # Amber slot 2 dies at 360 exactly (10 s) and at 545.
    by_slot[2]["death_details"] = [
        {"game_time_s": 360, "death_duration_s": 10, "killer_player_slot": 8},
        {"game_time_s": 545, "death_duration_s": 20, "killer_player_slot": 8},
    ]
    objectives = [
        {"team": 1, "team_objective_id": 1, "destroyed_time_s": 300},
        {"team": 1, "team_objective_id": 3, "destroyed_time_s": 541},
        {"team": 1, "team_objective_id": 5, "destroyed_time_s": 500},
        {"team": 1, "team_objective_id": 12, "destroyed_time_s": 580},
        {"team": 1, "team_objective_id": 10, "destroyed_time_s": 590},
        {"team": 1, "team_objective_id": 9, "destroyed_time_s": 595},
        {"team": 1, "team_objective_id": 0, "destroyed_time_s": 600},
        {"team": 0, "team_objective_id": 1, "destroyed_time_s": 360},
        {"team": 0, "team_objective_id": 5, "destroyed_time_s": 0},
    ]
    mid_boss = [
        {"team_killed": 1, "team_claimed": 0, "destroyed_time_s": 400},
        {"team_killed": 0, "team_claimed": 0, "destroyed_time_s": 590},
    ]
    info = {
        "match_id": 4242,
        "start_time": 1796985097,
        "duration_s": 600,
        "winning_team": 0,
        "players": players,
        "objectives": objectives,
        "mid_boss": mid_boss,
    }
    if shape == "per_match":
        return {"match_info": info}
    team_name = {0: "Team0", 1: "Team1"}
    for player in players:
        player["team"] = team_name[player["team"]]
    for objective in objectives:
        objective["team"] = team_name[objective["team"]]
        objective["team_objective"] = OBJECTIVE_NAMES[objective.pop("team_objective_id")]
    for entry in mid_boss:
        entry["team_killed"] = team_name[entry["team_killed"]]
        entry["team_claimed"] = team_name[entry["team_claimed"]]
    info["winning_team"] = "Team0"
    info["start_time"] = "2026-12-11 10:31:37"
    info["average_badge"] = 112
    return info


def synthetic_frame(n_matches: int = 300, seed: int = 0, first_start: int = 1_700_000_000):
    """Snapshot rows where the winner is driven by a drifting soul lead (learnable signal)."""
    rng = np.random.default_rng(seed)
    rows = []
    for m in range(n_matches):
        strength = rng.normal(0, 1)
        amber_wins = int(strength + rng.normal(0, 1.0) > 0)
        a_prev = s_prev = 0.0
        t_prev = 0
        for t in (180, 360, 540, 720, 900, 1200, 1500):
            lead = strength * 0.04 * (t / 600) + rng.normal(0, 0.02)
            total = 14000 * (t / 180) ** 1.2
            a, s = total * (0.5 + lead / 2), total * (0.5 - lead / 2)
            kills = (
                rng.poisson(t / 120, 2) + np.array([max(strength, 0), max(-strength, 0)]).round()
            )
            rows.append(
                {
                    "match_id": 1000 + m,
                    "group": f"series-{m // 2}",
                    "start_time": first_start + m * 3600,
                    "duration_s": 1600,
                    "label": amber_wins,
                    "source": "synthetic",
                    "label_source": "api",
                    "game_time_s": float(t),
                    "amber_souls": a,
                    "sapphire_souls": s,
                    "amber_souls_180s": (a - a_prev) * 180 / (t - t_prev),
                    "sapphire_souls_180s": (s - s_prev) * 180 / (t - t_prev),
                    "amber_kills": float(kills[0]),
                    "sapphire_kills": float(kills[1]),
                    "amber_kills_180s": float(min(kills[0], 2)),
                    "sapphire_kills_180s": float(min(kills[1], 2)),
                    "amber_alive": float(6 - rng.integers(0, 2)),
                    "sapphire_alive": float(6 - rng.integers(0, 2)),
                    "amber_guardians_lost": float(
                        min(3, rng.poisson(max(0.01, t / 900 * (1.2 - lead * 8))))
                    ),
                    "sapphire_guardians_lost": float(
                        min(3, rng.poisson(max(0.01, t / 900 * (1.2 + lead * 8))))
                    ),
                    "amber_walkers_lost": 0.0,
                    "sapphire_walkers_lost": 0.0,
                    "amber_base_lost": 0.0,
                    "sapphire_base_lost": 0.0,
                    "amber_mid_boss": float(t > 1000 and strength > 0.5),
                    "sapphire_mid_boss": float(t > 1000 and strength < -0.5),
                }
            )
            a_prev, s_prev, t_prev = a, s, t
    return pd.DataFrame(rows)


@pytest.fixture(scope="session")
def frame() -> pd.DataFrame:
    return synthetic_frame()
