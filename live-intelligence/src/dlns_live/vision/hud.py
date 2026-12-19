"""Read one frame of the broadcast HUD into a `HudObservation`.

Nothing here keeps state between frames and nothing is corrected or smoothed: this layer
reports what one frame shows, with the raw text and the reader's confidence. Stabilisation
and all decisions about what is true happen in `dlns_live.engine`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from dlns_live.vision.layout import LayoutProfile, crop
from dlns_live.vision.parse import (
    parse_clock,
    parse_match_id,
    parse_player_souls,
    parse_team_souls,
)
from dlns_live.vision.reader import Reading

SCREENS = ("left", "right")


@dataclass
class FieldObs:
    value: int | None
    text: str
    confidence: float


@dataclass
class HudObservation:
    video_time_s: float
    in_game: bool
    # Faction colour of each screen side's soul bar: "amber", "sapphire" or None.
    bar_faction: dict[str, str | None]
    clock: FieldObs | None = None
    team_souls: dict[str, FieldObs] = field(default_factory=dict)  # by screen side
    player_souls: dict[str, list[FieldObs]] = field(default_factory=dict)
    player_dead: dict[str, list[bool | None]] = field(default_factory=dict)
    match_id: FieldObs | None = None  # only on frames where static fields were read
    team_name: dict[str, FieldObs] = field(default_factory=dict)
    objectives: dict[str, dict[str, bool | None]] = field(default_factory=dict)


def bar_faction(image: np.ndarray, layout: LayoutProfile) -> dict[str, str | None]:
    """Classify each soul bar patch by colour. Amber is orange, sapphire is blue."""
    out: dict[str, str | None] = {}
    for screen in SCREENS:
        hsv = cv2.cvtColor(crop(image, layout.soul_bar[screen]), cv2.COLOR_BGR2HSV)
        h, s, v = (float(x) for x in np.median(hsv.reshape(-1, 3), axis=0))
        if 12 <= h <= 27 and s >= 170 and v >= 140:
            out[screen] = "amber"
        elif 100 <= h <= 122 and s >= 95 and v >= 130:
            out[screen] = "sapphire"
        else:
            out[screen] = None
    return out


def is_in_game(factions: dict[str, str | None]) -> bool:
    """The live HUD is up when the two bars show the two different faction colours."""
    return {factions["left"], factions["right"]} == {"amber", "sapphire"}


def read_hud(
    image: np.ndarray,
    video_time_s: float,
    layout: LayoutProfile,
    reader,
    *,
    read_static: bool = False,
) -> HudObservation:
    """Read the dynamic fields, plus match ID and team names when `read_static` is set."""
    factions = bar_faction(image, layout)
    obs = HudObservation(video_time_s, is_in_game(factions), factions)
    if not obs.in_game:
        return obs

    # `kinds` tells a reader what each crop is. The faction matters to a glyph reader: amber
    # fields are dark text on gold, sapphire fields are white text on blue.
    crops = [crop(image, layout.clock)]
    kinds = ["clock"]
    crops += [crop(image, layout.team_souls[s]) for s in SCREENS]
    kinds += [f"team_souls:{factions[s]}" for s in SCREENS]
    crops += [crop(image, layout.player_souls_box(s, i)) for s in SCREENS for i in range(6)]
    kinds += [f"player_souls:{factions[s]}" for s in SCREENS for _ in range(6)]
    if read_static:
        crops += [crop(image, layout.match_id)]
        crops += [crop(image, layout.team_name[s]) for s in SCREENS]
        kinds += ["match_id", "team_name", "team_name"]
    readings: list[Reading] = reader.read(crops, kinds)

    r = readings[0]
    obs.clock = FieldObs(parse_clock(r.text), r.text, r.confidence)
    for i, screen in enumerate(SCREENS):
        r = readings[1 + i]
        obs.team_souls[screen] = FieldObs(parse_team_souls(r.text), r.text, r.confidence)
        obs.player_souls[screen] = [
            FieldObs(parse_player_souls(q.text), q.text, q.confidence)
            for q in readings[3 + 6 * i : 9 + 6 * i]
        ]
    if read_static:
        r = readings[15]
        obs.match_id = FieldObs(parse_match_id(r.text), r.text, r.confidence)
        for i, screen in enumerate(SCREENS):
            r = readings[16 + i]
            obs.team_name[screen] = FieldObs(None, r.text, r.confidence)
    return obs
