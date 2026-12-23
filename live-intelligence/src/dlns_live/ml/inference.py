"""Model interface of contract §3.

    from dlns_live.ml.inference import load_model, Prediction

    model = load_model(path)            # directory with model files + manifest.json
    pred = model.predict(features, context=None)   # §2/§6.2 mapping; optional §6.1 context
    pred.p_amber, pred.p_sapphire, pred.tier, pred.model_version, pred.missing, pred.used_context

``predict`` is deterministic, offline, and takes well under 5 ms on a CPU. It uses the highest
tier whose inputs are all present (not ``None``, finite). When even ``game_time_s`` is missing
it returns the prior with ``tier == -1``.

``context`` (contract §6.1) may be None, empty or partial. When the bundle has a context head
and the context yields at least one of its features (e.g. a known registry team and
``match_start_utc``), the head replaces the Platt calibration; ``used_context`` lists the
context keys that contributed. Otherwise the result is exactly the context-free prediction.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dlns_live.ml.features import MAX_TIER, TIER_KEYS
from dlns_live.ml.kills_unknown import KILL_KEYS, USE_ORDER
from dlns_live.ml.model import Bundle, BundleError, derive


@dataclass(frozen=True)
class Prediction:
    p_amber: float
    p_sapphire: float
    tier: int
    model_version: str
    missing: tuple[str, ...]
    used_context: tuple[str, ...] = ()
    # None when a tier model gave the probability. Otherwise the name of the kills-unknown
    # model that did (`ml.kills_unknown`): the cumulative kill count was absent, `tier` is
    # still the highest tier whose inputs are all present, and `missing` lists the kill keys.
    variant: str | None = None


def _present(features: Mapping[str, float | None], key: str) -> bool:
    value = features.get(key)
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


class WinProbabilityModel:
    def __init__(self, bundle: Bundle) -> None:
        self.bundle = bundle
        self.model_version = str(bundle.meta.get("model_version", "unknown"))
        self.max_tier = max(bundle.tiers) if bundle.tiers else 0

    def predict(
        self,
        features: Mapping[str, float | None],
        context: Mapping[str, Any] | None = None,
        max_tier: int | None = None,
    ) -> Prediction:
        """Win probability from a contract §2 feature mapping and optional §6.1 context.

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
        # A tier whose model also needs optional §6.2 inputs is used only when they are present.
        while tier > 0 and not all(
            _present(features, k) for k in self.bundle.tiers[tier].required_keys()
        ):
            tier -= 1
        used: list[str] = []
        variant = self._kills_unknown(features) if max_tier is None and tier == 1 else None
        if variant is not None:
            p_amber = self.bundle.kills_unknown[variant].predict_features(features)
        elif tier <= 0:
            p_amber = self.bundle.prior_amber
        else:
            model = self.bundle.tiers[tier]
            derived = derive(lambda key: float(features[key]), tier, model.extras)  # type: ignore[arg-type]
            context_features: dict[str, float] = {}
            if context and model.head is not None and self.bundle.context is not None:
                context_features, keys = self.bundle.context.features(context)
                context_features = {
                    k: v for k, v in context_features.items() if k in model.head.features
                }
                used = keys if context_features else []
            p_amber = float(model.predict(derived, context_features)[0])
        p_amber = min(max(p_amber, 0.0), 1.0)
        return Prediction(
            p_amber, 1.0 - p_amber, tier, self.model_version, tuple(missing), tuple(used), variant
        )

    def _kills_unknown(self, features: Mapping[str, float | None]) -> str | None:
        """The bundle's model for an incomplete kill count, if this is that state: neither
        side's cumulative kills are given and one of the models has all its inputs. A stated
        kill count is never set aside, so a game with complete kills is predicted as before."""
        models = self.bundle.kills_unknown
        if not models or any(_present(features, key) for key in KILL_KEYS):
            return None
        for name in USE_ORDER:
            model = models.get(name)
            if model is not None and all(_present(features, k) for k in model.required_keys()):
                return name
        return None


def load_model(path: str | Path) -> WinProbabilityModel:
    """Load a model directory written by ``dlns_live.ml.train``.

    Raises :class:`BundleError` when the manifest is malformed or incompatible."""
    return WinProbabilityModel(Bundle.load(Path(path)))


__all__ = ["BundleError", "Prediction", "WinProbabilityModel", "load_model"]
