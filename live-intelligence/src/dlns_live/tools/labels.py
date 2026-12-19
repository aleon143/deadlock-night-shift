"""API-derived labels for a scanned game: who is in which HUD slot, and when each died.

The broadcast shows the match ID, so the match payload (from the dashboard archive, read
only) gives ground truth aligned by game clock. Labels made here carry `label_source = api`.
"""

from __future__ import annotations

import dataclasses
import gzip
import itertools
import json
from pathlib import Path

from dlns_live.config import dashboard_archive_dir
from dlns_live.vision.layout import LayoutProfile

STRIP_ORIGIN = (320, 56)  # top-left of the cached top-bar strips in frame coordinates


def load_match(match_id: int, archive_dir: Path | None = None) -> dict:
    path = (archive_dir or dashboard_archive_dir()) / f"{match_id}.json.gz"
    with gzip.open(path) as fh:
        return json.load(fh)["match_info"]


def strip_layout(layout: LayoutProfile) -> LayoutProfile:
    """The layout shifted into the coordinates of a cached top-bar strip."""
    ox, oy = STRIP_ORIGIN
    return dataclasses.replace(
        layout,
        player_x={k: tuple(x - ox for x in v) for k, v in layout.player_x.items()},
        portrait_y=(layout.portrait_y[0] - oy, layout.portrait_y[1] - oy),
        player_souls_y=(layout.player_souls_y[0] - oy, layout.player_souls_y[1] - oy),
    )


def slot_map(
    match: dict,
    hud_souls_by_time: dict[int, dict[str, list[int | None]]],
    amber_screen: str = "left",
) -> tuple[dict[str, list[int]], int]:
    """Which API `player_slot` sits in each HUD slot, found by matching player souls at the
    API's snapshot times. Returns ({screen: [player_slot x6]}, total absolute error)."""
    result: dict[str, list[int]] = {}
    total = 0
    for team in (0, 1):
        screen = amber_screen if team == 0 else ("right" if amber_screen == "left" else "left")
        players = [p for p in match["players"] if p["team"] == team]
        best: tuple[int, tuple[int, ...]] | None = None
        for perm in itertools.permutations(range(6)):
            cost = 0
            for t, hud in hud_souls_by_time.items():
                for i, pi in enumerate(perm):
                    api = next(
                        (s["net_worth"] for s in players[pi]["stats"] if s["time_stamp_s"] == t),
                        None,
                    )
                    shown = hud[screen][i]
                    if api is not None and shown is not None:
                        floor = api // 1000 * 1000 if api >= 10000 else api // 100 * 100
                        cost += abs(shown - floor)
            if best is None or cost < best[0]:
                best = (cost, perm)
        assert best is not None
        result[screen] = [players[i]["player_slot"] for i in best[1]]
        total += best[0]
    return result, total


def death_intervals(match: dict) -> dict[int, list[tuple[int, int]]]:
    """player_slot -> [(death game time, respawn game time)]."""
    return {
        p["player_slot"]: [
            (d["game_time_s"], d["game_time_s"] + d["death_duration_s"]) for d in p["death_details"]
        ]
        for p in match["players"]
    }
