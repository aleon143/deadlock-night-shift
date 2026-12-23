"""The second-iteration readers (contract 6.3) as frame hooks for the pipeline and the scan
tool. Each hook takes (image, layout, obs) and fills one `HudObservation` field with plain
JSON-ready data. `build` leaves a reader out with a warning when its module or model is
missing; the launcher's check refuses to start then, unless the reader is switched off."""

from __future__ import annotations

import dataclasses
import os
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
    from dlns_live.vision.killfeed_compact import load_templates
    from dlns_live.vision.killfeed_style import FeedStyle

    load_templates()

    style = FeedStyle()  # a hook serves one recording, so one broadcast

    def hook(image, layout, obs):
        if obs.in_game:
            obs.killfeed = [_plain(e) for e in read_killfeed(image, layout, style=style)]
            banner = read_banner(image, layout)
            obs.banner = _plain(banner) if banner is not None else None

    return hook


DRAFT_EVERY_S = 5.0  # the panel stays up for minutes; a read costs seconds


def _draft() -> Hook:
    from dlns_live.vision.draft import default_matcher, read_draft

    matcher = default_matcher()
    last: list[float] = []

    def hook(image, layout, obs):
        if obs.in_game:
            return
        t = obs.video_time_s
        if last and 0 <= t - last[0] < DRAFT_EVERY_S:
            return
        last[:] = [t]
        d = read_draft(image, layout, matcher=matcher)
        obs.draft = _plain(d) if d is not None else None

    return hook


def _scene() -> Hook:
    from dlns_live.vision.scene import classify_scene, default_model

    model = default_model()

    def hook(image, layout, obs):
        label, conf = classify_scene(image, model)
        obs.scene = {"label": label, "confidence": round(float(conf), 4)}

    return hook


BUILDERS: dict[str, Callable[[], Hook]] = {
    "portraits": _portraits,
    "killfeed": _killfeed,
    "draft": _draft,
    "scene": _scene,
}


def draft_left_out() -> bool:
    """The package for the broadcast PC has no hero cards, so picks and bans are not read there.
    Nothing shown depends on them: heroes come from the portraits, and no model uses either."""
    from dlns_live.vision.draft import default_card_dir

    return "DLNS_HERO_CARDS" not in os.environ and not default_card_dir().is_dir()


def build(names: tuple[str, ...] | list[str] = ALL) -> list[Hook]:
    hooks = []
    for name in names:
        if name == "draft" and draft_left_out():
            continue
        try:
            hooks.append(BUILDERS[name]())
        except (ImportError, FileNotFoundError, OSError) as exc:
            print(f"reader {name!r} not available: {exc}", file=sys.stderr)
    return hooks
