"""Model interface of contract §3.

    from dlns_live.ml.inference import load_model, Prediction

    model = load_model(path)            # directory with model files + manifest.json
    pred = model.predict(features)      # contract §2 mapping, None = not observed
    pred.p_amber, pred.p_sapphire, pred.tier, pred.model_version, pred.missing

``predict`` is deterministic, offline, and takes well under 5 ms on a CPU. It uses the highest
tier whose inputs are all present (not ``None``, finite). When even ``game_time_s`` is missing
it returns the prior with ``tier == -1``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dlns_live.ml.features import MAX_TIER, TIER_KEYS
from dlns_live.ml.model import Bundle, BundleError, derive


@dataclass(frozen=True)
class Prediction:
    p_amber: float
    p_sapphire: float
    tier: int
    model_version: str
    missing: tuple[str, ...]


def _present(features: Mapping[str, float | None], key: str) -> bool:
    value = features.get(key)
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


class WinProbabilityModel:
    def __init__(self, bundle: Bundle) -> None:
        self.bundle = bundle
        self.model_version = str(bundle.meta.get("model_version", "unknown"))
        self.max_tier = max(bundle.tiers) if bundle.tiers else 0

    def predict(
        self, features: Mapping[str, float | None], max_tier: int | None = None
    ) -> Prediction:
        """Win probability from a contract §2 feature mapping.

        ``max_tier`` caps the tier (for evaluation); by default the best available is used.
        """
        limit = self.max_tier if max_tier is None else min(max_tier, self.max_tier)
        tier = -1
        missing: list[str] = []
        for candidate in range(MAX_TIER + 1):
            absent = [key for key in TIER_KEYS[candidate] if not _present(features, key)]
            if absent:
                missing.extend(absent)
                # Report what blocks every higher tier too, so the caller sees the full gap.
                for higher in range(candidate + 1, MAX_TIER + 1):
                    missing.extend(k for k in TIER_KEYS[higher] if not _present(features, k))
                break
            tier = candidate
        tier = min(tier, limit)
        if tier <= 0:
            p_amber = self.bundle.prior_amber
        else:
            derived = derive(lambda key: float(features[key]), tier)  # type: ignore[arg-type]
            p_amber = float(self.bundle.tiers[tier].predict(derived)[0])
        p_amber = min(max(p_amber, 0.0), 1.0)
        return Prediction(p_amber, 1.0 - p_amber, tier, self.model_version, tuple(missing))


def load_model(path: str | Path) -> WinProbabilityModel:
    """Load a model directory written by ``dlns_live.ml.train``.

    Raises :class:`BundleError` when the manifest is malformed or incompatible."""
    return WinProbabilityModel(Bundle.load(Path(path)))


__all__ = ["BundleError", "Prediction", "WinProbabilityModel", "load_model"]
