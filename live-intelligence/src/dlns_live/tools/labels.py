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


MIN_SLOT_SNAPSHOTS = 2  # snapshot times at which all six boxes and all six API values exist


def match_frames(rows: list[dict], match_id: int, registry=None) -> list[tuple[dict, int, str]]:
    """The scan rows that belong to `match_id` with a trusted game clock, as
    (row, game time, amber screen). The engine decides: a frame of another game in the same
    scan, a replay or an unconfirmed clock is not returned."""
    from dlns_live.engine.engine import Engine
    from dlns_live.vision.hud import observation_from_dict

    engine = Engine("labels", registry or _OneMatch(match_id))
    seen = []
    for row in rows:
        tick = engine.process(observation_from_dict(row))
        if tick.match is not None and tick.clock.game_time_s is not None:
            seen.append((row, tick.clock.game_time_s, tick.match))
    # Filtered afterwards: a game's ID is confirmed some frames after its first one, and
    # the match object then carries it for those earlier frames too.
    return [
        (row, t, m.amber_screen)
        for row, t, m in seen
        if m.match_id == match_id
        and m.amber_screen is not None
        and row["bar_faction"].get(m.amber_screen) == "amber"
    ]


class _OneMatch:
    """A registry that knows one match ID and nothing about its teams."""

    def __init__(self, match_id: int) -> None:
        self.match_id = match_id

    def registry_game(self, match_id):
        if match_id != self.match_id:
            return None
        return {"amber_team": None, "sapphire_team": None, "series_id": None, "game_number": None}

    def team_for_name(self, name):
        return None

    def team_name(self, team_id):
        return None


def souls_at_snapshots(frames: list[tuple[dict, int, str]]) -> dict[int, dict[str, list]]:
    """Player souls shown at the API's early snapshot times, for `slot_map`."""
    by_t = {t: row for row, t, _ in frames}
    return {
        t: {s: [x["value"] for x in by_t[t]["player_souls"][s]] for s in ("left", "right")}
        for t in (180, 360, 540, 720, 900)
        if t in by_t and by_t[t].get("player_souls")
    }


def slot_map(
    match: dict,
    hud_souls_by_time: dict[int, dict[str, list[int | None]]],
    amber_screen: str | None,
) -> tuple[dict[str, list[int] | None], int]:
    """Which API `player_slot` sits in each HUD slot, found by matching player souls at the
    API's snapshot times. Returns ({screen: [player_slot x6] or None}, total absolute error).

    A screen's mapping is None (unresolved) when the faction on that screen is unknown, when
    fewer than `MIN_SLOT_SNAPSHOTS` snapshot times have all six boxes read and all six API
    values present (incomplete snapshots are not used at all), or when a second ordering
    fits equally well. Player-level labels must not be made from an unresolved mapping."""
    result: dict[str, list[int] | None] = {"left": None, "right": None}
    total = 0
    if amber_screen not in ("left", "right"):
        return result, total
    for team in (0, 1):
        screen = amber_screen if team == 0 else ("right" if amber_screen == "left" else "left")
        players = [p for p in match["players"] if p["team"] == team]
        best: tuple[int, tuple[int, ...]] | None = None
        second: int | None = None
        if len(players) != 6:
            continue
        # Only snapshot times where every box was read and every player has an API value.
        usable: dict[int, tuple[list[int], list[int]]] = {}
        for t, hud in hud_souls_by_time.items():
            shown = list(hud[screen])
            api = [
                next((s["net_worth"] for s in p["stats"] if s["time_stamp_s"] == t), None)
                for p in players
            ]
            if len(shown) == 6 and None not in shown and None not in api:
                usable[t] = (shown, api)
        if len(usable) < MIN_SLOT_SNAPSHOTS:
            continue
        for perm in itertools.permutations(range(6)):
            cost = 0
            for shown, api in usable.values():
                for i, pi in enumerate(perm):
                    a = api[pi]
                    floor = a // 1000 * 1000 if a >= 10000 else a // 100 * 100
                    cost += abs(shown[i] - floor)
            if best is None or cost < best[0]:
                second = best[0] if best is not None else None
                best = (cost, perm)
            elif second is None or cost < second:
                second = cost
        assert best is not None
        if second is not None and second == best[0]:
            continue  # two orderings fit equally: the evidence does not tell players apart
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
