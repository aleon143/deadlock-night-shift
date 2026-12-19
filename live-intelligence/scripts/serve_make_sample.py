"""Generate the SYNTHETIC demo file ``overlay/sample/state_sample.jsonl``.

Nothing in the output comes from a real match: team names, match id, souls, kills, events and
probabilities are invented by a seeded random walk so that the overlay can be demonstrated with
no broadcast and no model. Deterministic: running it twice gives the same bytes.

    uv run python scripts/serve_make_sample.py
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path
from typing import Any

SCHEMA_ID = "dlns-live/state/1"
SOURCE_ID = "synthetic:serve-sample"
MATCH_ID = 999000001  # not a real match id
STEP_S = 2.0
GAME_LENGTH_S = 420
TEAMS = {
    "amber": {"team_name": "DEMO LANTERNS", "team_id": "demo-lanterns", "screen": "left"},
    "sapphire": {"team_name": "DEMO HARBOR", "team_id": "demo-harbor", "screen": "right"},
}


def _sides(souls: dict[str, int] | None, kills: dict[str, int], alive: dict[str, int]) -> Any:
    out = {}
    for side, team in TEAMS.items():
        out[side] = {
            **team,
            "souls": None if souls is None else souls[side],
            "kills": None if souls is None else kills[side],
            "alive": None if souls is None else alive[side],
        }
    return out


def _idle(reason: str) -> dict[str, Any]:
    return {"status": "idle", "stale_s": 0.3, "fps": 4.0, "reason": reason}


def _snapshot(video_time: float, **fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "schema": SCHEMA_ID,
        "source_id": SOURCE_ID,
        "video_time_s": round(video_time, 1),
        "wall_time": "2026-01-01T00:00:00Z",
        "phase": "unknown",
        "match_id": None,
        "game_time_s": None,
        "sides": _sides(None, {}, {}),
        "win_probability": None,
        "confidence": {"clock": None, "souls": None, "match_id": None},
        "health": {"status": "idle", "stale_s": 0.3, "fps": 4.0, "reason": None},
        "recent_events": [],
    }
    base.update(fields)
    return base


def generate(seed: int = 59) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    out: list[dict[str, Any]] = []
    vt = 0.0

    for _ in range(4):  # analyst desk
        out.append(
            _snapshot(
                vt,
                phase="desk",
                health=_idle("no game on screen"),
            )
        )
        vt += STEP_S
    for _ in range(4):  # hero draft
        out.append(
            _snapshot(
                vt,
                phase="draft",
                match_id=MATCH_ID,
                confidence={"clock": None, "souls": None, "match_id": 0.98},
                health=_idle("draft in progress"),
            )
        )
        vt += STEP_S

    souls = {"amber": 3600.0, "sapphire": 3600.0}
    kills = {"amber": 0, "sapphire": 0}
    respawn: dict[str, list[float]] = {"amber": [], "sapphire": []}
    events: list[dict[str, Any]] = []
    objectives = {
        180: ("guardian", "sapphire"),
        300: ("walker", "amber"),
        384: ("mid_boss", "amber"),
    }
    momentum = 0.0
    game_time = 0.0
    event_no = 0
    while game_time <= GAME_LENGTH_S:
        # A slow random walk decides who is ahead; sapphire leads early, amber comes back.
        momentum = 0.9 * momentum + rng.gauss(0.0, 0.5)
        drift = -0.9 if game_time < 200 else 1.6
        for side, sign in (("amber", 1.0), ("sapphire", -1.0)):
            rate = 42.0 + 0.05 * game_time + sign * (drift + momentum) * 4.0
            souls[side] += max(10.0, rate) * STEP_S
        for side in respawn:
            respawn[side] = [t for t in respawn[side] if t > game_time]
        if game_time > 40 and rng.random() < 0.11:
            edge = (souls["amber"] - souls["sapphire"]) / 4000.0
            killer = "amber" if rng.random() < 1 / (1 + math.exp(-edge)) else "sapphire"
            victim = "sapphire" if killer == "amber" else "amber"
            if len(respawn[victim]) < 6:
                kills[killer] += 1
                souls[killer] += 350
                respawn[victim].append(game_time + 12 + game_time / 30)
                event_no += 1
                events.append(
                    {
                        "event_id": f"synthetic-{event_no:03d}",
                        "type": "kill",
                        "game_time_s": int(game_time),
                        "side": killer,
                        "victim_side": victim,
                        "confidence": round(rng.uniform(0.78, 0.99), 2),
                    }
                )
        if int(game_time) in objectives:
            kind, side = objectives[int(game_time)]
            victim = "sapphire" if side == "amber" else "amber"
            souls[side] += 1500
            event_no += 1
            events.append(
                {
                    "event_id": f"synthetic-{event_no:03d}",
                    "type": kind,
                    "game_time_s": int(game_time),
                    "side": side,
                    "victim_side": None if kind == "mid_boss" else victim,
                    "confidence": round(rng.uniform(0.7, 0.95), 2),
                }
            )

        alive = {side: 6 - len(respawn[side]) for side in respawn}
        lead = (souls["amber"] - souls["sapphire"]) / (souls["amber"] + souls["sapphire"])
        logit = 9.0 * lead + 0.12 * (kills["amber"] - kills["sapphire"])
        logit += 0.15 * (alive["amber"] - alive["sapphire"])
        p_amber = round(min(0.98, max(0.02, 1 / (1 + math.exp(-logit)))), 3)

        phase = "in_game"
        health = {"status": "live", "stale_s": round(rng.uniform(0.2, 0.5), 2), "fps": 4.0}
        health["reason"] = None
        win_probability: dict[str, Any] | None = {
            "amber": p_amber,
            "sapphire": round(1 - p_amber, 3),
            "tier": 2,
            "model_version": "synthetic-demo",
        }
        confidence: dict[str, Any] = {
            "clock": round(rng.uniform(0.95, 0.99), 2),
            "souls": round(rng.uniform(0.9, 0.98), 2),
            "match_id": 1.0,
        }
        if 120 <= game_time < 132:  # broadcast instant replay: state is held, no probability
            phase, win_probability = "replay", None
        elif 330 <= game_time < 342:  # the engine distrusts its own reading
            health = {"status": "unreliable", "stale_s": 0.4, "fps": 4.0}
            health["reason"] = "soul totals failed the consistency check"
            win_probability = None
            confidence["souls"] = 0.31

        skip = 228 <= game_time < 258  # no snapshots at all: the service must declare `stale`
        if not skip:
            out.append(
                _snapshot(
                    vt,
                    phase=phase,
                    match_id=MATCH_ID,
                    game_time_s=int(game_time),
                    sides=_sides(
                        {side: int(round(value, -2)) for side, value in souls.items()}, kills, alive
                    ),
                    win_probability=win_probability,
                    confidence=confidence,
                    health=health,
                    recent_events=[dict(e) for e in events[-5:]],
                )
            )
        vt += STEP_S
        game_time += STEP_S

    for _ in range(4):  # post-game screen
        out.append(
            _snapshot(
                vt,
                phase="post_game",
                match_id=MATCH_ID,
                confidence={"clock": None, "souls": None, "match_id": 1.0},
                health=_idle("game over"),
                recent_events=[dict(e) for e in events[-5:]],
            )
        )
        vt += STEP_S
    return out


def main() -> None:
    default = Path(__file__).resolve().parents[1] / "overlay" / "sample" / "state_sample.jsonl"
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=default)
    parser.add_argument("--seed", type=int, default=59)
    args = parser.parse_args()
    snapshots = generate(args.seed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as handle:
        for snapshot in snapshots:
            handle.write(json.dumps(snapshot, separators=(",", ":")) + "\n")
    print(f"wrote {len(snapshots)} synthetic snapshots to {args.out}")


if __name__ == "__main__":
    main()
