"""Add death probabilities to a cached scan from its top-bar strips (no video decode).

uv run python -m dlns_live.tools.enrich data/scans/kSoLtekXbKk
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


def enrich(scan_dir: Path, layout_name: str = "dlns_2026") -> int:
    model = DeadClassifier.load_default()
    layout = strip_layout(PROFILES[layout_name])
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
        n += 1
    if scanio.stamp(scan_dir) != made_from:
        raise SystemExit(f"{scan_dir / scanio.OBS} changed while it was being enriched; run again")
    scanio.write_rows(scan_dir / scanio.ENRICHED, rows)
    scanio.mark_enriched(scan_dir, made_from)  # ties this copy to the file it was made from
    return n


if __name__ == "__main__":
    print(enrich(Path(sys.argv[1])))
