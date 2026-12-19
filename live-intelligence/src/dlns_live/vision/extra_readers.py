"""The second-iteration readers (contract 6.3) as frame hooks for the pipeline and the scan
tool. Each hook takes (image, layout, obs) and fills one `HudObservation` field with plain
JSON-ready data. A reader whose module or model is missing is left out with a warning, so the
first-iteration system keeps working without it."""

from __future__ import annotations

import dataclasses
import sys
from collections.abc import Callable

import numpy as np

from dlns_live.vision.hud import HudObservation
from dlns_live.vision.layout import LayoutProfile

Hook = Callable[[np.ndarray, LayoutProfile, HudObservation], None]
ALL = ("portraits", "killfeed", "draft", "scene")


def _plain(x):
    return dataclasses.asdict(x) if dataclasses.is_dataclass(x) else x


def _portraits() -> Hook:
    from dlns_live.vision.portrait_state import PortraitModel, read_portrait_state

    model = PortraitModel.load_default()

    def hook(image, layout, obs):
        if obs.in_game:
            state = read_portrait_state(image, layout, model)
            obs.portraits = {s: [_plain(p) for p in v] for s, v in state.items()}

    return hook


def _killfeed() -> Hook:
    from dlns_live.vision.killfeed import read_banner, read_killfeed

    def hook(image, layout, obs):
        if obs.in_game:
            obs.killfeed = [_plain(e) for e in read_killfeed(image, layout)]
            banner = read_banner(image, layout)
            obs.banner = _plain(banner) if banner is not None else None

    return hook


def _draft() -> Hook:
    from dlns_live.vision.draft import read_draft

    def hook(image, layout, obs):
        if not obs.in_game:
            d = read_draft(image, layout)
            obs.draft = _plain(d) if d is not None else None

    return hook


def _scene() -> Hook:
    from dlns_live.vision.scene import classify_scene

    def hook(image, layout, obs):
        label, conf = classify_scene(image)
        obs.scene = {"label": label, "confidence": round(float(conf), 4)}

    return hook


BUILDERS: dict[str, Callable[[], Hook]] = {
    "portraits": _portraits,
    "killfeed": _killfeed,
    "draft": _draft,
    "scene": _scene,
}


def build(names: tuple[str, ...] | list[str] = ALL) -> list[Hook]:
    hooks = []
    for name in names:
        try:
            hooks.append(BUILDERS[name]())
        except (ImportError, FileNotFoundError, OSError) as exc:
            print(f"reader {name!r} not available: {exc}", file=sys.stderr)
    return hooks
