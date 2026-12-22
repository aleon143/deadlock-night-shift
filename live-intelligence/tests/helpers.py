"""Builders for synthetic observation streams and frames. Everything made here is
`label_source = synthetic`: it tests logic, it says nothing about real-footage accuracy."""

from __future__ import annotations

import numpy as np

from dlns_live.vision.hud import FieldObs, HudObservation
from dlns_live.vision.layout import DLNS_2026
from dlns_live.vision.reader import Reading


def obs(
    v,
    clock,
    *,
    souls=(10000, 12000),
    dead=(),
    match_id=112691800,
    names=None,
    left="amber",
    in_game=True,
    static=True,
    clock_text=None,
):
    """One in-game observation. `dead` is a set of (screen, slot)."""
    right = "sapphire" if left == "amber" else "amber"
    o = HudObservation(
        float(v), in_game, {"left": left if in_game else None, "right": right if in_game else None}
    )
    if not in_game:
        return o
    text = clock_text or (f"{clock // 60}:{clock % 60:02d}" if clock is not None else "")
    o.clock = FieldObs(clock, text, 1.0 if clock is not None else 0.0)
    o.team_souls = {
        "left": FieldObs(souls[0], str(souls[0]), 1.0),
        "right": FieldObs(souls[1], str(souls[1]), 1.0),
    }
    o.player_souls = {
        s: [FieldObs(souls[i] // 6, "", 1.0) for _ in range(6)]
        for i, s in enumerate(("left", "right"))
    }
    o.player_dead_p = {
        s: [0.99 if (s, i) in dead else 0.01 for i in range(6)] for s in ("left", "right")
    }
    if static:
        o.match_id = FieldObs(match_id, f"MATCH: {match_id}", 1.0)
        n = names or ("NEW LEGACY", "MELEE CREEPS")
        o.team_name = {"left": FieldObs(None, n[0], 1.0), "right": FieldObs(None, n[1], 1.0)}
    return o


def game(start_v, start_clock, seconds, **kw):
    """`seconds` consecutive live frames at 1 fps."""
    return [obs(start_v + i, start_clock + i, **kw) for i in range(seconds)]


class FakeRegistry:
    def __init__(self, games=None, aliases=None):
        self.games = games or {}
        self.aliases = aliases or {}

    def registry_game(self, match_id):
        return self.games.get(match_id)

    def team_for_name(self, name):
        return self.aliases.get(name.lower())

    def team_name(self, team_id):
        return team_id.upper() if team_id else None


REGISTRY = FakeRegistry(
    games={
        112691800: {
            "amber_team": "new-legacy",
            "sapphire_team": "cloud9",
            "series_id": "s59-na-finals",
            "game_number": 1,
        },
        112714806: {
            "amber_team": "cloud9",
            "sapphire_team": "new-legacy",
            "series_id": "s59-na-finals",
            "game_number": 2,
        },
    },
    aliases={"new legacy": "new-legacy", "melee creeps": "cloud9"},
)


def synthetic_frame(left="amber", in_game=True):
    """A 1080p frame whose soul-bar patches carry the faction colours and nothing else."""
    img = np.zeros((1080, 1920, 3), dtype=np.uint8)
    if in_game:
        colours = {"amber": (12, 150, 204), "sapphire": (191, 118, 82)}  # BGR
        right = "sapphire" if left == "amber" else "amber"
        for screen, faction in (("left", left), ("right", right)):
            x0, y0, x1, y1 = DLNS_2026.soul_bar[screen]
            img[y0:y1, x0:x1] = colours[faction]
    return img


class ScriptedReader:
    """Returns scripted text per field kind: a stand-in for OCR in pipeline tests."""

    name = "scripted"

    def __init__(self):
        self.clock = "0:00"
        self.souls = {"amber": "10k", "sapphire": "12k"}
        self.match = "MATCH: 112691800"
        self.names = ["NEW LEGACY", "MELEE CREEPS"]
        self.calls = 0

    def read(self, crops, kinds=None):
        self.calls += 1
        out, name_i = [], 0
        for kind in kinds:
            base, _, faction = kind.partition(":")
            if base == "clock":
                out.append(Reading(self.clock, 1.0))
            elif base == "team_souls":
                out.append(Reading(self.souls[faction], 1.0))
            elif base == "player_souls":
                out.append(Reading("1.6k", 1.0))
            elif base == "match_id":
                out.append(Reading(self.match, 1.0))
            else:
                out.append(Reading(self.names[name_i], 1.0))
                name_i += 1
        return out


def alive(pid):
    """Whether a process runs. (On Windows `os.kill(pid, 0)` would send it a Ctrl-C.)"""
    import subprocess
    import sys

    if sys.platform != "win32":
        return subprocess.run(["ps", "-p", str(pid)], capture_output=True).returncode == 0
    found = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True)
    return str(pid) in found.stdout
