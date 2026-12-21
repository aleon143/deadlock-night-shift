"""Reference win probabilities for the match fixtures, computed by the research code.

Run it inside the live-intelligence research project (it imports ``dlns_live``), not from this
project's environment:

    cd <research worktree>/live-intelligence
    uv run python <this repo>/tools/winprob_golden.py models/v5 \
        <this repo>/tests/fixtures/matches <this repo>/tests/fixtures/winprob/golden.json

For every fixture payload it writes the tier-3 features and the calibrated p(amber) of every
snapshot the research code emits, so ``tests/winprob`` can check that the dashboard's frozen
model and its features from the database reproduce the research model exactly.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Research-only imports: this script runs in the live-intelligence environment.
from dlns_live.ml.features import (  # type: ignore[import-not-found]
    normalize_match,
    snapshot_indices,
    state_at,
    tier_feature_keys,
)
from dlns_live.ml.inference import load_model  # type: ignore[import-not-found]
from dlns_live.ml.model import Bundle, derive  # type: ignore[import-not-found]

TIER = 3


def main(bundle_dir: str, fixtures: str, out: str) -> None:
    bundle = Bundle.load(Path(bundle_dir))
    model = bundle.tiers[TIER]
    keys = tier_feature_keys(TIER)
    public = load_model(Path(bundle_dir))
    matches = {}
    for path in sorted(Path(fixtures).glob("*.json")):
        match = normalize_match(json.loads(path.read_text()))
        rows = []
        for index in snapshot_indices(match):
            state = state_at(match, index)
            features = {key: state[key] for key in keys}
            derived = derive(lambda key, f=features: f[key], TIER)
            p = float(model.predict({k: float(v) for k, v in derived.items()}).reshape(-1)[0])
            # The public interface must agree: it picks tier 3 when every input is present.
            prediction = public.predict(features)
            assert prediction.tier == TIER
            assert abs(prediction.p_amber - p) < 1e-12
            rows.append({"features": features, "p_amber": p})
        matches[str(match.match_id)] = rows
    document = {"model_version": bundle.meta["model_version"], "tier": TIER, "matches": matches}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(document, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:4])
