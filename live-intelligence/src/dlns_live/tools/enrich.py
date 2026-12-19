"""Add death probabilities to a cached scan from its top-bar strips (no video decode), and
with `--portraits` the contract 6.3 portrait state (hero, respawn countdown, Rejuvenator
credits): the strips cover the portraits and the credit boxes.

uv run python -m dlns_live.tools.enrich data/scans/kSoLtekXbKk [--portraits]
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

from dlns_live.config import writable_path
from dlns_live.tools import scanio
from dlns_live.tools.labels import strip_layout
from dlns_live.vision.layout import PROFILES
from dlns_live.vision.portrait import DeadClassifier, portrait_features


def enrich(scan_dir: Path, layout_name: str = "dlns_2026", portraits: bool = False) -> int:
    model = DeadClassifier.load_default()
    layout = strip_layout(PROFILES[layout_name])
    portrait_reader = None
    if portraits:
        import dataclasses

        from dlns_live.tools.labels import STRIP_ORIGIN
        from dlns_live.vision.portrait_state import PortraitModel, read_portrait_state

        state_model = PortraitModel.load_default()
        full_layout = PROFILES[layout_name]
        canvas = np.zeros((1080, 1920, 3), np.uint8)
        ox, oy = STRIP_ORIGIN

        def portrait_reader(strip):
            # The readers work in frame coordinates: put the strip back where it was.
            canvas[:] = 0
            canvas[oy : oy + strip.shape[0], ox : ox + strip.shape[1]] = strip
            state = read_portrait_state(canvas, full_layout, state_model)
            return {k: [dataclasses.asdict(x) for x in v] for k, v in state.items()}

    scan_dir = writable_path(scan_dir)
    made_from = scanio.stamp(scan_dir)
    rows = scanio.read_rows(scan_dir / scanio.OBS)
    n = 0
    for o in rows:
        path = scan_dir / "top" / f"{o['video_time_s']:09.2f}.jpg"
        if not o["in_game"] or not path.exists():
            continue
        image = cv2.imread(str(path))
        feats = np.array(
            [portrait_features(image, layout, s, i) for s in ("left", "right") for i in range(6)]
        )
        probs = [round(float(p), 4) for p in model.predict_many(feats)]
        o["player_dead_p"] = {"left": probs[:6], "right": probs[6:]}
        if portrait_reader is not None:
            o["portraits"] = portrait_reader(image)
        n += 1
    if scanio.stamp(scan_dir) != made_from:
        raise SystemExit(f"{scan_dir / scanio.OBS} changed while it was being enriched; run again")
    scanio.write_rows(scan_dir / scanio.ENRICHED, rows)
    scanio.mark_enriched(scan_dir, made_from)  # ties this copy to the file it was made from
    return n


if __name__ == "__main__":
    print(enrich(Path(sys.argv[1]), portraits="--portraits" in sys.argv[2:]))
