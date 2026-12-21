"""Freeze a live-intelligence model bundle into the dashboard's win-probability model file.

    uv run python tools/freeze_winprob.py <research models dir>/v5/manifest.json \
        src/dlns/winprob/v5.json

The dashboard draws the chart after the match, when every input is known, so only the full
tier (3) is kept. The research manifest is plain JSON; nothing from the research project is
imported. To adopt a newer research model, freeze its manifest to a new file, point
``dlns.winprob.model.DEFAULT_MODEL`` at it, regenerate ``tests/fixtures/winprob/golden.json``
with ``tools/winprob_golden.py`` and run the tests (docs/winprob.md, "Updating the model").
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from dlns.winprob.model import (
    ADVANTAGE,
    FEATURES,
    FORMAT,
    MID_BOSS_CLAIM_DELAY_S,
    TIER,
    WINDOW_S,
    FrozenModel,
)

RESEARCH_SCHEMAS = ("dlns-live/model-manifest/3",)


def freeze(manifest: dict[str, Any]) -> dict[str, Any]:
    """The frozen model document for ``manifest``; raises ``ValueError`` if it cannot be."""
    if manifest.get("schema") not in RESEARCH_SCHEMAS:
        raise ValueError(f"unsupported research manifest schema {manifest.get('schema')!r}")
    if manifest.get("context") is not None:
        raise ValueError("a bundle with a pre-game context model is not supported")
    tier = manifest["tiers"][str(TIER)]
    if tier["kind"] != "logistic" or tier.get("head") is not None or tier.get("extras"):
        raise ValueError("only a logistic tier without extras or a context head can be frozen")
    if list(tier["features"]) != list(FEATURES):
        raise ValueError("the tier's input features differ from the dashboard's")
    if list(tier["derived_advantage"]) != list(ADVANTAGE):
        raise ValueError("the tier's derived features differ from the dashboard's")
    if tier["calibration"]["method"] != "platt":
        raise ValueError("only Platt calibration is supported")
    metrics = manifest.get("metrics", {})
    evaluation = {
        split: {
            key: metrics[split][str(TIER)][key]
            for key in ("log_loss", "brier", "ece", "auc", "n_matches", "n_rows")
        }
        for split in ("dlns_test", "dlns_val", "highrank_test")
        if str(TIER) in metrics.get(split, {})
    }
    return {
        "format": FORMAT,
        "name": manifest["name"],
        "model_version": manifest["model_version"],
        "source": {
            key: manifest.get(key)
            for key in ("recipe", "seed", "trained_at", "git_commit", "training_data_manifest_hash")
        },
        "tier": TIER,
        "features": list(FEATURES),
        "advantage": list(ADVANTAGE),
        "time_cap_min": tier["info"]["time_cap_min"],
        "window_s": WINDOW_S,
        "mid_boss_claim_delay_s": MID_BOSS_CLAIM_DELAY_S,
        "prior_amber": manifest["tier0"]["prior_amber"],
        "coef": tier["coef"],
        "scale": tier["scale"],
        "calibration": {"a": tier["calibration"]["a"], "b": tier["calibration"]["b"]},
        "evaluation": evaluation,
    }


def main(manifest_path: str, out: str) -> None:
    document = freeze(json.loads(Path(manifest_path).read_text()))
    Path(out).write_text(json.dumps(document, indent=1) + "\n")
    FrozenModel.load(Path(out))  # fails loudly if the written file is not a valid model


if __name__ == "__main__":
    main(*sys.argv[1:3])
