"""Writes a valid model trained on made-up games, for the Windows test of the package:

uv run python tests/ml/stand_in_model.py models/v6
"""

import sys
from pathlib import Path

from conftest import synthetic_frame

from dlns_live.ml.model import Bundle, calibrate, fit_logistic
from dlns_live.ml.splits import chrono_split

if __name__ == "__main__":
    split = chrono_split(synthetic_frame(), (0.6, 0.2))
    tiers = {
        t: calibrate(fit_logistic(split.train, split.val, t), split.val, False) for t in (1, 2, 3)
    }
    Bundle(tiers, 0.5, {"model_version": "stand-in"}).save(Path(sys.argv[1]))
