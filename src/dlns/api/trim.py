"""Reproducibly shrink a raw match metadata payload into a small test fixture.

Usage::

    uv run python -m dlns.api.trim RAW.json OUT.json

The trim removes bulky sections the pipeline does not use and truncates position trails to
the laning window, keeping every field that ``dlns.api`` models (see
``tests/fixtures/matches/README.md``). Fixtures must be produced by this module, never edited
by hand.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

PATH_SAMPLES_KEPT = 300
"""Position samples kept per player (about the first 5 minutes at 1 sample per second)."""

SNAPSHOT_LAST_EARLY_S = 900
"""Stats snapshots up to this time are kept, plus the final (end-of-match) snapshot."""

DROPPED_MATCH_KEYS = frozenset({"damage_matrix", "custom_user_stats"})
DROPPED_PLAYER_KEYS = frozenset(
    {"items", "pings", "stats_type_stat", "accolades", "power_up_buffs", "hero_xp_rewards"}
)
DROPPED_SNAPSHOT_KEYS = frozenset({"gold_sources", "custom_user_stats"})
KEPT_PATH_ARRAYS = ("x_pos", "y_pos")
DROPPED_PATH_ARRAYS = frozenset({"health", "combat_type", "move_type"})


def _without(obj: dict[str, Any], keys: frozenset[str]) -> dict[str, Any]:
    return {k: v for k, v in obj.items() if k not in keys}


def _trim_player(player: dict[str, Any]) -> dict[str, Any]:
    trimmed = _without(player, DROPPED_PLAYER_KEYS)
    snapshots = player["stats"]
    kept = [s for s in snapshots[:-1] if s["time_stamp_s"] <= SNAPSHOT_LAST_EARLY_S]
    kept.extend(snapshots[-1:])
    trimmed["stats"] = [_without(s, DROPPED_SNAPSHOT_KEYS) for s in kept]
    return trimmed


def _trim_path(path: dict[str, Any]) -> dict[str, Any]:
    # x_min/x_max stay those of the full trail: quantized values are relative to them.
    trimmed = _without(path, DROPPED_PATH_ARRAYS)
    for key in KEPT_PATH_ARRAYS:
        trimmed[key] = path[key][:PATH_SAMPLES_KEPT]
    return trimmed


def trim_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """Return a trimmed copy of a ``/v1/matches/{id}/metadata`` payload (input is not mutated)."""
    info = _without(raw["match_info"], DROPPED_MATCH_KEYS)
    info["players"] = [_trim_player(p) for p in info["players"]]
    paths = info.get("match_paths")
    if paths is not None:
        info["match_paths"] = {**paths, "paths": [_trim_path(p) for p in paths["paths"]]}
    return {**raw, "match_info": info}


def main(argv: list[str]) -> int:
    """CLI: ``trim RAW.json OUT.json``; writes compact JSON with sorted keys."""
    if len(argv) != 2:
        print("usage: python -m dlns.api.trim RAW.json OUT.json", file=sys.stderr)
        return 2
    source, target = (Path(a) for a in argv)
    trimmed = trim_payload(json.loads(source.read_bytes()))
    text = json.dumps(trimmed, sort_keys=True, separators=(",", ":"))
    target.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
