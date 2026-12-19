"""Score the engine's output for one game against the API payload of that match.

Truth here is `label_source = api`: the match payload found through the on-screen match ID.
Nothing is hand-verified by this module; a manually checked subset is reported separately.

    uv run python -m dlns_live.eval.cv_eval data/scans/kSoLtekXbKk --match 112691800
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from dlns_live.engine.engine import Engine
from dlns_live.tools.labels import load_match, slot_map
from dlns_live.vision.hud import observation_from_dict

MATCH_TOL_S = 4  # a detected death counts if the API has that player dying within this


def run_engine(scan_dir: Path, registry=None, corrections=None):
    name = "obs_enriched.jsonl" if (scan_dir / "obs_enriched.jsonl").exists() else "obs.jsonl"
    engine = Engine(f"scan:{scan_dir.name}", registry, corrections)
    ticks = []
    for line in (scan_dir / name).read_text().splitlines():
        ticks.append(engine.process(observation_from_dict(json.loads(line))))
    return engine, ticks


def evaluate(scan_dir: Path, match_id: int, registry=None) -> dict:
    engine, ticks = run_engine(scan_dir, registry)
    match = load_match(match_id)
    live = [
        t
        for t in ticks
        if t.match is not None and t.match.match_id == match_id and t.clock.game_time_s is not None
    ]
    if not live:
        return {"match_id": match_id, "error": "match not identified in this scan"}
    m = live[-1].match
    out: dict = {
        "match_id": match_id,
        "label_source": "api",
        "frames_live": len(live),
        "amber_screen": m.amber_screen,
        "side_status": m.side_status,
        "names": m.names,
        "team_ids": m.team_ids,
        "kills_complete": m.kills_complete,
    }

    # Clock: fraction of in-game frames of this match with an accepted clock.
    in_game = [
        t
        for t in ticks
        if t.match is not None and t.match.match_id == match_id and t.phase != "unknown"
    ]
    out["clock_accept_rate"] = round(len(live) / max(len(in_game), 1), 4)
    out["clock_status"] = {
        s: sum(t.clock.status == s for t in in_game)
        for s in ("live", "paused", "replay", "pending", "no_reading")
    }

    # Team souls at the API snapshot times: HUD shows the total floored to thousands.
    by_t = {t.clock.game_time_s: t for t in live}
    souls_rows = []
    snap_times = sorted({s["time_stamp_s"] for p in match["players"] for s in p["stats"]})
    for ts in snap_times[:-1]:
        tick = by_t.get(ts)
        if tick is None:
            continue
        for team, faction in ((0, "amber"), (1, "sapphire")):
            api = sum(
                next(s["net_worth"] for s in p["stats"] if s["time_stamp_s"] == ts)
                for p in match["players"]
                if p["team"] == team
            )
            shown = tick.state["sides"][faction]["souls"]
            souls_rows.append(
                {
                    "t": ts,
                    "faction": faction,
                    "api": api,
                    "hud": shown,
                    "exact": shown == api // 1000 * 1000,
                }
            )
    out["team_souls"] = {
        "n": len(souls_rows),
        "exact_floor_k": sum(r["exact"] for r in souls_rows),
        "max_abs_err": max(
            (abs(r["hud"] - r["api"]) for r in souls_rows if r["hud"] is not None), default=None
        ),
        "rows": souls_rows,
    }

    # Deaths: match each detected death to an API death of the same player.
    amber_screen = m.amber_screen or "left"
    raw_by_v = {}
    for line in (scan_dir / "obs.jsonl").read_text().splitlines():
        row = json.loads(line)
        raw_by_v[round(row["video_time_s"], 2)] = row
    snaps = {}
    for ts in (180, 360, 540, 720, 900):
        tick = by_t.get(ts)
        raw = raw_by_v.get(round(tick.video_time_s, 2)) if tick is not None else None
        if raw is not None and raw.get("player_souls"):
            snaps[ts] = {s: [x["value"] for x in raw["player_souls"][s]] for s in ("left", "right")}
    slots, cost = slot_map(match, snaps, amber_screen)
    out["slot_map"], out["slot_map_cost"] = slots, cost
    api_deaths = [
        (d["game_time_s"], p["player_slot"], p["team"])
        for p in match["players"]
        for d in p["death_details"]
    ]
    detected = [e for e in m.events if e.type == "death" and e.status != "voided"]
    used: set[int] = set()
    errors, false_pos = [], []
    for e in detected:
        _, screen, idx = e.subject.split(":")
        player_slot = slots[screen][int(idx)]
        best = None
        for j, (t, ps, _team) in enumerate(api_deaths):
            if j in used or ps != player_slot:
                continue
            d = e.game_time_s - t
            if abs(d) <= MATCH_TOL_S and (best is None or abs(d) < abs(best[1])):
                best = (j, d)
        if best is None:
            false_pos.append(
                {"game_time_s": e.game_time_s, "subject": e.subject, "status": e.status}
            )
        else:
            used.add(best[0])
            errors.append(best[1])
    missed = [
        {"game_time_s": t, "player_slot": ps}
        for j, (t, ps, _) in enumerate(api_deaths)
        if j not in used
    ]
    tp = len(errors)
    out["deaths"] = {
        "api": len(api_deaths),
        "detected": len(detected),
        "matched": tp,
        "precision": round(tp / max(len(detected), 1), 4),
        "recall": round(tp / max(len(api_deaths), 1), 4),
        "f1": round(2 * tp / max(len(detected) + len(api_deaths), 1), 4),
        "timing_err_s": {
            "median": float(np.median(errors)) if errors else None,
            "p90_abs": float(np.percentile(np.abs(errors), 90)) if errors else None,
        },
        "duplicates": len(detected) - len({(e.subject, e.game_time_s) for e in detected}),
        "false_positives": false_pos,
        "missed": missed,
    }
    # Attribution: the benefiting side of each matched death must be the other API team.
    out["kills"] = {
        "engine": m.kills,
        "api": {
            "amber": sum(1 for _, _, team in api_deaths if team == 1),
            "sapphire": sum(1 for _, _, team in api_deaths if team == 0),
        },
    }
    out["winner_api"] = "amber" if match["winning_team"] == 0 else "sapphire"
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scan")
    ap.add_argument("--match", type=int, required=True)
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)
    result = evaluate(Path(args.scan), args.match)
    brief = {k: v for k, v in result.items() if k not in ("team_souls", "deaths")}
    print(json.dumps(brief, indent=1))
    if "deaths" in result:
        print("team_souls", {k: v for k, v in result["team_souls"].items() if k != "rows"})
        print("deaths", json.dumps(result["deaths"], indent=1))
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
