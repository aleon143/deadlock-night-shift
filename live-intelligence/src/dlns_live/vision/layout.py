"""Where things are on the broadcast HUD.

Coordinates are in a 1920x1080 reference frame; frames are scaled (letterboxed) to that size
before reading, so one profile serves every resolution of the same broadcast layout. Screen
position (`left`/`right`) is all a profile knows. Which faction or team sits on which side is
decided per game from evidence (bar colour, top-bar names, match ID), never from the profile.
"""

from __future__ import annotations

from dataclasses import dataclass, field

Box = tuple[int, int, int, int]  # x0, y0, x1, y1 (exclusive)


@dataclass(frozen=True)
class LayoutProfile:
    name: str
    clock: Box
    team_souls: dict[str, Box]  # screen side -> box of the "38k" text
    soul_bar: dict[str, Box]  # screen side -> patch of bar background (for colour checks)
    player_x: dict[str, tuple[int, ...]]  # screen side -> portrait centre x, in slot order
    player_souls_y: tuple[int, int]
    player_souls_half_w: int
    portrait_y: tuple[int, int]
    portrait_half_w: int
    team_name: dict[str, Box]
    match_id: Box
    minimap: Box
    extra: dict[str, Box] = field(default_factory=dict)

    def player_souls_box(self, screen: str, slot: int) -> Box:
        cx = self.player_x[screen][slot]
        y0, y1 = self.player_souls_y
        return (cx - self.player_souls_half_w, y0, cx + self.player_souls_half_w, y1)

    def portrait_box(self, screen: str, slot: int) -> Box:
        cx = self.player_x[screen][slot]
        y0, y1 = self.portrait_y
        return (cx - self.portrait_half_w, y0, cx + self.portrait_half_w, y1)


# Measured on Night Shift #59 NA finals (YouTube kSoLtekXbKk, 1080p), October 2026.
DLNS_2026 = LayoutProfile(
    name="dlns_2026",
    clock=(912, 70, 1008, 102),
    team_souls={"left": (848, 106, 924, 140), "right": (996, 106, 1078, 140)},
    soul_bar={"left": (856, 110, 876, 136), "right": (1046, 110, 1066, 136)},
    player_x={
        "left": (372, 460, 548, 636, 724, 812),
        "right": (1104, 1193, 1281, 1369, 1458, 1546),
    },
    player_souls_y=(154, 181),
    player_souls_half_w=28,
    portrait_y=(66, 152),
    portrait_half_w=40,
    team_name={"left": (330, 2, 720, 40), "right": (1230, 2, 1592, 40)},
    match_id=(1690, 1038, 1920, 1064),
    minimap=(1500, 630, 1900, 1060),
)

PROFILES = {DLNS_2026.name: DLNS_2026}


def crop(image, box: Box):
    x0, y0, x1, y1 = box
    return image[y0:y1, x0:x1]
