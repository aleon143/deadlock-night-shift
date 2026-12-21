"""Score the engine's output for one game against the API payload of that match.

Truth here is `label_source = api`: the match payload found through the on-screen match ID.
Nothing is hand-verified by this module; a manually checked subset is reported separately.

    uv run python -m dlns_live.eval.cv_eval data/scans/kSoLtekXbKk --match 112691800
"""

from __future__ import annotations

import argparse
import dataclasses
import json
from pathlib import Path

import cv2
import numpy as np

from dlns_live.config import writable_path
from dlns_live.engine.engine import Engine
from dlns_live.engine.structures import StructureFeed
from dlns_live.tools import scanio
from dlns_live.tools.labels import load_match, slot_map
from dlns_live.vision.hud import observation_from_dict

MATCH_TOL_S = 4  # a detected death counts if the API has that player dying within this


def run_engine(scan_dir: Path, registry=None, corrections=None, *, minimap=False, fps=1.0):
    """Replay a scan through the engine. With `minimap`, the saved minimap crops
    (`map/<video time>.jpg`) are read as the live pipeline reads them, and the same
    `StructureFeed` turns them into objective state (tier 3); otherwise the replay has no
    structure readings at all."""
    engine = Engine(f"scan:{scan_dir.name}", registry, corrections)
    feed, reader = None, None
    if minimap:
        from dlns_live.vision.minimap import MinimapReader, StructureTracker

        reader = MinimapReader.load_default()
        feed = StructureFeed(StructureTracker, fps)
    ticks = []
    for row in scanio.observations(scan_dir):
        obs = observation_from_dict(row)
        if reader is not None and obs.structures is None:
            obs.structures, obs.minimap_fills = _read_map(reader, scan_dir, obs.video_time_s)
        tick = engine.process(obs)
        if feed is not None:
            feed.apply(engine, obs, tick, reader)
        ticks.append(tick)
    # The recording has ended: deaths still waiting for a kill line are decided on what was
    # seen (Codex week-52 r2 E), on a final tick of its own without a clock, with the state
    # and features after them (Codex week-52 r3 #6, #7). Earlier ticks are untouched.
    final = engine.finish_tick()
    if final is not None:
        ticks.append(final)
    return engine, ticks


def _read_map(
    reader, scan_dir: Path, video_time_s: float
) -> tuple[list[dict] | None, list[float] | None]:
    """The structures read off the saved crop and the geometries' arc fills, as the live
    pipeline stores them; (None, None) when there is no crop or no minimap on it."""
    path = scan_dir / "map" / f"{video_time_s:09.2f}.jpg"
    if not path.exists():
        return None, None
    img = cv2.imread(str(path))
    if img is None or not reader.is_minimap_visible(img):
        return None, None
    structures = [dataclasses.asdict(s) for s in reader.read(img)]
    return structures, getattr(reader, "last_fills", None)


def _portraits_read(row: dict | None) -> bool:
    probs = (row or {}).get("player_dead_p") or {}
    return all(len(probs.get(s) or []) == 6 and None not in probs[s] for s in ("left", "right"))


def _pairs(detected, api_deaths, slots) -> dict:
    """API death index -> the detected event paired with it (same rule as `match_deaths`)."""
    used: dict = {}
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
        if best is not None:
            used[best[0]] = e
    return used


def match_deaths(detected, api_deaths, slots):
    """Pair detected deaths with API deaths of the same player within `MATCH_TOL_S`.

    `api_deaths` is [(game time, player_slot, team)], API team 0 being amber. Returns the
    indexes of the API deaths used, the timing errors, the detections with no API death, and
    the paired detections whose victim side or credited side is wrong."""
    used: set[int] = set()
    errors, false_pos, misattributed = [], [], []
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
            continue
        used.add(best[0])
        errors.append(best[1])
        victim = "amber" if api_deaths[best[0]][2] == 0 else "sapphire"
        killer = "sapphire" if victim == "amber" else "amber"
        if (e.affected_side, e.side) != (victim, killer):
            misattributed.append(
                {
                    "game_time_s": e.game_time_s,
                    "subject": e.subject,
                    "engine": [e.affected_side, e.side],
                    "api": [victim, killer],
                }
            )
    return used, errors, false_pos, misattributed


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
        if t.match is not None
        and t.match.match_id == match_id
        and t.phase not in ("unknown", "finished")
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
    raw_by_v = {
        round(row["video_time_s"], 2): row for row in scanio.observations(scan_dir, enriched=False)
    }
    snaps = {}
    for ts in (180, 360, 540, 720, 900):
        tick = by_t.get(ts)
        raw = raw_by_v.get(round(tick.video_time_s, 2)) if tick is not None else None
        if raw is not None and raw.get("player_souls"):
            snaps[ts] = {s: [x["value"] for x in raw["player_souls"][s]] for s in ("left", "right")}
    slots, cost = slot_map(match, snaps, m.amber_screen)
    out["slot_map"], out["slot_map_cost"] = slots, cost
    if None in slots.values():
        # No evidence for who sits where: nothing may be scored per player.
        out["deaths"] = {"error": "HUD slots could not be mapped to players", "api": None}
        out["winner_api"] = "amber" if match["winning_team"] == 0 else "sapphire"
        return out
    api_deaths = [
        (d["game_time_s"], p["player_slot"], p["team"])
        for p in match["players"]
        for d in p["death_details"]
    ]
    detected = [e for e in m.events if e.type == "death" and e.status != "voided"]
    used, errors, false_pos, misattributed = match_deaths(detected, api_deaths, slots)
    paired = _pairs(detected, api_deaths, slots)
    missed = [
        {"game_time_s": t, "player_slot": ps}
        for j, (t, ps, _) in enumerate(api_deaths)
        if j not in used
    ]
    # A death is counted correct only if player, time and both sides are right.
    tp = len(errors) - len(misattributed)
    # Recall over the part of the game this scan saw, next to recall over the whole match.
    seen_t = np.array(sorted(by_t))
    # A death was observable only if its portrait transition was watched: all portraits
    # read on a trusted frame shortly before the death and again shortly after it.
    rows_by_v = {round(r["video_time_s"], 2): r for r in scanio.observations(scan_dir)}
    covered = {
        tk.clock.game_time_s
        for tk in live
        if tk.features is not None  # the engine used this frame's portraits
        and _portraits_read(rows_by_v.get(round(tk.video_time_s, 2)))
    }
    observed = [
        j
        for j, (t, _, _) in enumerate(api_deaths)
        if any(t - k in covered for k in (1, 2, 3)) and any(t + k in covered for k in (0, 1, 2, 3))
    ]
    wrong = {(w["game_time_s"], w["subject"]) for w in misattributed}
    correct_api = {j for j, e in paired.items() if (e.game_time_s, e.subject) not in wrong}
    tp_observed = len(correct_api & set(observed))
    out["coverage"] = {
        "game_seconds_seen": len(by_t),
        "match_duration_s": match["duration_s"],
        "share": round(len(by_t) / max(match["duration_s"], 1), 4),
        "first_game_time_s": int(seen_t[0]),
        "last_game_time_s": int(seen_t[-1]),
    }
    out["deaths"] = {
        "api": len(api_deaths),
        "api_in_observed_time": len(observed),
        "detected": len(detected),
        "matched": len(errors),
        "attribution_correct": len(errors) - len(misattributed),
        "misattributed": misattributed,
        "precision": round(tp / max(len(detected), 1), 4),
        "recall": round(tp / max(len(api_deaths), 1), 4),
        "recall_observed": round(tp_observed / len(observed), 4) if observed else None,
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
        writable_path(args.json).write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
