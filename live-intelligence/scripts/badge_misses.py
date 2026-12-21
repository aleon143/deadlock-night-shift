"""How often a yellow status badge over a HUD portrait hides a death from the alive reader.

A status effect draws a bright yellow bar across the upper half of a portrait (seen in
109111762 at video 2749-2774, `docs/reports/alive-accuracy.md`). Under it the dead/alive
classifier and the respawn countdown can fail, so a dead player is read alive.

For every in-game second of the ten scanned games this script finds the badged portraits
(`vision.portrait_state.has_badge`) and compares the engine's alive count with the API's
(`label_source = api`, from the payload's `death_details`; DLNS match data originates from the
dlns-stats community project). A second is a **badge miss** when:

- the engine counts more players alive than the API did at any time in the last
  `LAG_S` seconds (the normal confirm lag is not counted),
- the second is outside the titan-loss window, where the API's respawn times are known to
  be late (`alive_accuracy.titan_uncertain`), and
- at least one portrait of that side carries the badge and is read alive.

Identity-free: the comparison is by count, so a badge miss is "an over-count while a badged
portrait is read alive", not a proven per-player error. The runs are listed with video
times for checking by eye.

Reproduce: `uv run python scripts/badge_misses.py` (deterministic; writes
`data/eval/badge_misses.json`, not in Git).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from dlns_live.vision.portrait_state import BADGE_MIN_SHARE, has_badge

LAG_S = 3
RUN_GAP_S = 2  # over-count seconds this close are one run

_spec = importlib.util.spec_from_file_location(
    "alive_accuracy", Path(__file__).parent / "alive_accuracy.py"
)
aa = importlib.util.module_from_spec(_spec)  # type: ignore[arg-type]
_spec.loader.exec_module(aa)  # type: ignore[union-attr]


def badges(strip: np.ndarray, layout, origin: tuple[int, int]) -> dict[str, list[bool]]:
    """Badge flags of the twelve portraits of one top-bar strip, by screen side."""
    ox, oy = origin
    out: dict[str, list[bool]] = {}
    for screen in ("left", "right"):
        flags = []
        for slot in range(6):
            x0, y0, x1, y1 = layout.portrait_box(screen, slot)
            crop = strip[y0 - oy : y1 - oy, x0 - ox : x1 - ox]
            flags.append(has_badge(crop))
        out[screen] = flags
    return out


def over_count(eng: int | None, api_recent: list[int]) -> bool:
    """The engine counts more alive than the API did at any time in the lag window."""
    return eng is not None and eng > max(api_recent)


def runs(seconds: list[int], gap: int = RUN_GAP_S) -> list[tuple[int, int]]:
    """Sorted seconds joined into (first, last) runs across gaps of up to `gap`."""
    out: list[tuple[int, int]] = []
    for t in sorted(seconds):
        if out and t - out[-1][1] <= gap:
            out[-1] = (out[-1][0], t)
        else:
            out.append((t, t))
    return out


def scan_game(match_id: int, scan: str, root: Path) -> dict[str, Any]:
    from dlns_live.engine.engine import Engine
    from dlns_live.ml.features import normalize_match
    from dlns_live.tools import scanio
    from dlns_live.tools.labels import STRIP_ORIGIN, load_match
    from dlns_live.vision.hud import observation_from_dict
    from dlns_live.vision.layout import DLNS_2026

    norm = normalize_match(load_match(match_id))
    titan = {
        team: aa.titan_uncertain(
            norm.deaths[team],
            [t for owner, kind, t in norm.objectives if owner == team and kind == "titan"],
        )
        for team in (0, 1)
    }
    engine = Engine(f"scan:{scan}")
    seen: set[tuple[str, int]] = set()
    badged = {"alive": 0, "dead": 0}
    badge_seconds: dict[str, set[int]] = {s: set() for s in aa.SIDES}
    over: dict[str, list[int]] = {s: [] for s in aa.SIDES}
    miss: dict[str, list[int]] = {s: [] for s in aa.SIDES}
    video_at: dict[int, float] = {}
    # After the API's end (`duration_s`) there is no API alive count; seconds there are kept
    # apart and described from the HUD only (Codex late r1 #8).
    end = norm.duration_s
    post_seen: set[tuple[str, int]] = set()
    post_badged = {"alive": 0, "dead": 0}
    post_badge_alive: dict[str, list[int]] = {s: [] for s in aa.SIDES}
    for row in scanio.observations(root / scan):
        obs = observation_from_dict(row)
        tick = engine.process(obs)
        m, g = tick.match, tick.clock.game_time_s
        if m is None or m.match_id != match_id or g is None or not m.amber_screen:
            continue
        g = int(g)
        path = root / scan / "top" / f"{obs.video_time_s:09.2f}.jpg"
        strip = cv2.imread(str(path)) if path.exists() else None
        if strip is None:
            continue
        flags = badges(strip, DLNS_2026, STRIP_ORIGIN)
        video_at.setdefault(g, obs.video_time_s)
        for team, side in enumerate(aa.SIDES):
            screen = m.amber_screen if side == "amber" else _other(m.amber_screen)
            dead = [engine.dead[screen][i].state for i in range(6)]
            if g >= end:
                if (side, g) in post_seen:
                    continue
                post_seen.add((side, g))
                hit = [i for i in range(6) if flags[screen][i]]
                for i in hit:
                    post_badged["dead" if dead[i] else "alive"] += 1
                if any(not dead[i] for i in hit):
                    post_badge_alive[side].append(g)
                continue
            if (side, g) in seen:
                continue
            seen.add((side, g))
            badged_alive = False
            for i in range(6):
                if flags[screen][i]:
                    badged["dead" if dead[i] else "alive"] += 1
                    badge_seconds[side].add(g)
                    badged_alive = badged_alive or not dead[i]
            eng = tick.state["sides"][side]["alive"]
            recent = [aa.api_alive_at(norm.deaths[team], g - d) for d in range(LAG_S + 1)]
            if g in titan[team] or not over_count(eng, recent):
                continue
            over[side].append(g)
            if badged_alive:
                miss[side].append(g)
    miss_runs = [
        {
            "side": side,
            "first_s": a,
            "last_s": b,
            "video_s": video_at.get(a),
            "seconds": sum(1 for t in miss[side] if a <= t <= b),
        }
        for side in aa.SIDES
        for a, b in runs(miss[side])
    ]
    return {
        "match_id": match_id,
        "scan": scan,
        "side_seconds": len(seen),
        "badged_portrait_seconds": badged,
        "side_seconds_with_badge": sum(len(v) for v in badge_seconds.values()),
        "over_count_seconds": sum(len(v) for v in over.values()),
        "badge_miss_seconds": sum(len(v) for v in miss.values()),
        "badge_miss_runs": miss_runs,
        "duration_s": end,
        "after_api_end": {
            # No API truth after the match ended: what the engine itself read (`weak`, contract
            # section 5). A badged portrait read alive is not verified dead (Codex late r2 #7).
            "label_source": "weak",
            "side_seconds": len(post_seen),
            "badged_portrait_seconds": post_badged,
            "side_seconds_with_a_badged_portrait_read_alive": sum(
                len(v) for v in post_badge_alive.values()
            ),
            "runs_with_a_badged_portrait_read_alive": [
                {"side": side, "first_s": a, "last_s": b}
                for side in aa.SIDES
                for a, b in runs(post_badge_alive[side])
            ],
        },
    }


def _other(screen: str) -> str:
    return "right" if screen == "left" else "left"


def main(argv: list[str] | None = None) -> None:
    from dlns_live.config import DATA_ROOT, writable_path

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", default=str(DATA_ROOT / "eval" / "badge_misses.json"))
    ap.add_argument(
        "--games",
        nargs="*",
        metavar="SCAN:MATCH",
        help="score these games instead of the ten scanned ones (e.g. an unseen broadcast)",
    )
    args = ap.parse_args(argv)
    if args.games:
        aa.SCANS.clear()
        aa.SCANS.update({int(g.split(":")[1]): g.split(":")[0] for g in args.games})
    root = DATA_ROOT / "scans"
    games = [scan_game(m, s, root) for m, s in aa.SCANS.items()]
    total: dict[str, Any] = {
        k: sum(g[k] for g in games)
        for k in ("side_seconds", "side_seconds_with_badge", "over_count_seconds")
    }
    total["badge_miss_seconds"] = sum(g["badge_miss_seconds"] for g in games)
    total["badged_portrait_seconds"] = {
        k: sum(g["badged_portrait_seconds"][k] for g in games) for k in ("alive", "dead")
    }
    total["badge_miss_runs"] = sum(len(g["badge_miss_runs"]) for g in games)
    total["after_api_end"] = {
        "label_source": "weak",
        "side_seconds": sum(g["after_api_end"]["side_seconds"] for g in games),
        "badged_portrait_seconds": {
            k: sum(g["after_api_end"]["badged_portrait_seconds"][k] for g in games)
            for k in ("alive", "dead")
        },
        "side_seconds_with_a_badged_portrait_read_alive": sum(
            g["after_api_end"]["side_seconds_with_a_badged_portrait_read_alive"] for g in games
        ),
    }
    result = {
        "label_source": "api",
        "badge_min_share": BADGE_MIN_SHARE,
        "lag_s": LAG_S,
        "all": total,
        "per_game": games,
    }
    path = writable_path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=1))
    print(json.dumps(total, indent=1))
    for g in games:
        print(
            g["match_id"],
            g["badged_portrait_seconds"],
            "over",
            g["over_count_seconds"],
            "miss",
            g["badge_miss_seconds"],
            [(r["side"], r["first_s"], r["last_s"], r["video_s"]) for r in g["badge_miss_runs"]],
            "| after API end",
            g["duration_s"],
            g["after_api_end"]["badged_portrait_seconds"],
            g["after_api_end"]["side_seconds_with_a_badged_portrait_read_alive"],
        )
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
