"""Broadcast layouts: detect which one a recording shows, and scan a game with an older one.

    # share of sampled frames detected as each layout
    uv run python -m dlns_live.tools.measure_layout detect data/footage/vod/O6CLG-6Vufw.mp4 \\
        --start 0 --end 5900 --step 20
    # scan one game with a layout's own colour rule (same arguments as tools.scan)
    uv run python -m dlns_live.tools.measure_layout scan data/footage/vod/O6CLG-6Vufw.mp4 \\
        --fps 1 --start 760 --duration 1500 --layout dlns_2025_08 --out data/scans/O6CLG_g1

`scan` runs the project's scan tool unchanged except for the soul-bar colour rule: until
`vision.hud.bar_faction` reads the layout's `faction_hsv`, it is swapped for
`vision.layout.bar_faction` for the duration of the scan (identical for dlns_2026).
"""

from __future__ import annotations

import argparse
import json
from collections import Counter

import numpy as np

from dlns_live.tools.eval_draft import grab_many
from dlns_live.vision.layout import LAYOUTS, detect_layout


def detect(video: str, start: float, end: float, step: float) -> dict:
    times = list(np.arange(start, end, step))
    names: list[str] = []
    for i in range(0, len(times), 64):
        chunk = times[i : i + 64]
        for image in grab_many(video, chunk):
            if image is not None:
                names.append(str(detect_layout(image)[0]))
    return {"frames": len(names), "detected": dict(Counter(names))}


def scan(argv: list[str]) -> None:
    from dlns_live.tools import scan as scan_tool
    from dlns_live.vision import hud
    from dlns_live.vision import layout as lay

    original = hud.bar_faction
    hud.bar_faction = lay.bar_faction  # type: ignore[assignment]
    try:
        scan_tool.main(argv)
    finally:
        hud.bar_faction = original  # type: ignore[assignment]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("detect")
    d.add_argument("video")
    d.add_argument("--start", type=float, default=0.0)
    d.add_argument("--end", type=float, required=True)
    d.add_argument("--step", type=float, default=20.0)
    s = sub.add_parser("scan", add_help=False)
    s.add_argument("rest", nargs=argparse.REMAINDER)
    args, extra = ap.parse_known_args(argv)
    if args.cmd == "detect":
        print(json.dumps(detect(args.video, args.start, args.end, args.step)))
    else:
        rest = list(args.rest) + extra
        if "--layout" in rest and rest[rest.index("--layout") + 1] not in LAYOUTS:
            raise SystemExit(f"unknown layout; known: {sorted(LAYOUTS)}")
        scan(rest)


if __name__ == "__main__":
    main()
