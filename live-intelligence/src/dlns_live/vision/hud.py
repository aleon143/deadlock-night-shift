"""Read one frame of the broadcast HUD into a `HudObservation`.

Nothing here keeps state between frames and nothing is corrected or smoothed: this layer
reports what one frame shows, with the raw text and the reader's confidence. Stabilisation
and all decisions about what is true happen in `dlns_live.engine`.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields

import numpy as np

from dlns_live.vision.layout import LayoutProfile, crop
from dlns_live.vision.parse import (
    parse_clock,
    parse_match_id,
    parse_player_souls,
    parse_team_souls,
)
from dlns_live.vision.portrait import portrait_features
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
    player_dead_p: dict[str, list[float | None]] = field(default_factory=dict)  # P(dead)
    match_id: FieldObs | None = None  # only on frames where static fields were read
    team_name: dict[str, FieldObs] = field(default_factory=dict)
    structures: list[dict] | None = None  # minimap reader output, when it ran
    # Arc fill of each minimap geometry on this frame (`MultiMinimapReader.last_fills`), so
    # a rebuild from stored observations restores the geometry choice (Codex late r2 #1).
    minimap_fills: list[float] | None = None
    postgame: dict | None = None  # scoreboard header, read on frames without the live HUD
    # Contract 6.3, stored as plain JSON-ready data (dataclasses converted with asdict).
    portraits: dict[str, list[dict]] | None = None  # hero, respawn countdown, rejuvenator
    killfeed: list[dict] | None = None  # feed entries visible on this frame
    banner: dict | None = None  # centre-screen announcement
    draft: dict | None = None  # pick/ban screen
    scene: dict | None = None  # {"label": ..., "confidence": ...}


def bar_faction(image: np.ndarray, layout: LayoutProfile) -> dict[str, str | None]:
    """Classify each soul bar patch by colour (amber orange, sapphire blue) under the layout's
    own colour rule; dlns_2026 keeps the rule it always had (vision.layout)."""
    from dlns_live.vision.layout import bar_faction as layout_bar_faction

    return layout_bar_faction(image, layout)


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
    dead_model=None,
) -> HudObservation:
    """Read the dynamic fields, plus match ID and team names when `read_static` is set."""
    factions = bar_faction(image, layout)
    obs = HudObservation(video_time_s, is_in_game(factions), factions)
    if not obs.in_game:
        return obs

    # `kinds` tells a reader what each crop is. The faction matters to a glyph reader: amber
    # fields are dark text on gold, sapphire fields are white text on blue.
    if dead_model is not None:
        feats = np.array(
            [portrait_features(image, layout, s, i) for s in SCREENS for i in range(6)]
        )
        probs = [round(float(p), 4) for p in dead_model.predict_many(feats)]
        obs.player_dead_p = {"left": probs[:6], "right": probs[6:]}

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


def observation_from_dict(d: dict) -> HudObservation:
    """Rebuild an observation stored as JSON (the inverse of `dataclasses.asdict`)."""

    def fo(x):
        return None if x is None else FieldObs(x["value"], x["text"], x["confidence"])

    known = {f.name for f in fields(HudObservation)}
    obs = HudObservation(d["video_time_s"], d["in_game"], d["bar_faction"])
    obs.clock = fo(d.get("clock"))
    obs.team_souls = {s: fo(v) for s, v in (d.get("team_souls") or {}).items()}
    obs.player_souls = {s: [fo(x) for x in v] for s, v in (d.get("player_souls") or {}).items()}
    obs.player_dead_p = d.get("player_dead_p") or {}
    obs.match_id = fo(d.get("match_id"))
    obs.team_name = {s: fo(v) for s, v in (d.get("team_name") or {}).items()}
    obs.structures = d.get("structures")
    obs.minimap_fills = d.get("minimap_fills")
    obs.postgame = d.get("postgame")
    for name in ("portraits", "killfeed", "banner", "draft", "scene"):
        setattr(obs, name, d.get(name))
    assert known  # keep `fields` imported for schema drift checks in tests
    return obs
