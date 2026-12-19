"""Add death probabilities to a cached scan from its top-bar strips (no video decode).

uv run python -m dlns_live.tools.enrich data/scans/kSoLtekXbKk
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np

from dlns_live.tools.labels import strip_layout
from dlns_live.vision.layout import PROFILES
from dlns_live.vision.portrait import DeadClassifier, portrait_features


def enrich(scan_dir: Path, layout_name: str = "dlns_2026") -> int:
    model = DeadClassifier.load_default()
    layout = strip_layout(PROFILES[layout_name])
    lines = (scan_dir / "obs.jsonl").read_text().splitlines()
    rows = [json.loads(line) for line in lines]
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
    with open(scan_dir / "obs_enriched.jsonl", "w") as fh:
        for o in rows:
            fh.write(json.dumps(o) + "\n")
    return n


if __name__ == "__main__":
    print(enrich(Path(sys.argv[1])))
