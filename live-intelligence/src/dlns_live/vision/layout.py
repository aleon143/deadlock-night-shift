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
    # Colour rule for the soul-bar patches, per faction: (hue lo, hue hi, sat min, val min).
    # None means the rule `vision.hud.bar_faction` has always used (the dlns_2026 values).
    faction_hsv: dict[str, tuple[int, int, int, int]] | None = None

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
    # Second-iteration readers (docs/readers/portraits.md, docs/readers/killfeed.md): Rejuvenator
    # credit icons under each soul total, and the kill feed at the top left.
    extra={
        "rejuv_left": (848, 144, 934, 190),
        "rejuv_right": (986, 144, 1072, 190),
        "killfeed": (0, 200, 480, 700),
    },
)

# Night Shift #01 NA finals (YouTube O6CLG-6Vufw, uploaded 2025-08-14), measured on 1080p
# frames of game 1. The broadcast frame is the same as 2026 (team names and player handles
# along the top, match ID bottom right), but the game's spectator HUD is the 2025 one:
# small translucent soul totals either side of the clock and souls under each portrait.
DLNS_2025_08 = LayoutProfile(
    name="dlns_2025_08",
    clock=(926, 60, 992, 90),
    team_souls={"left": (886, 63, 924, 91), "right": (1012, 63, 1052, 91)},
    soul_bar={"left": (869, 66, 876, 88), "right": (1040, 66, 1048, 88)},
    player_x={
        "left": (354, 445, 536, 626, 714, 804),
        "right": (1117, 1204, 1296, 1386, 1476, 1566),
    },
    player_souls_y=(158, 182),
    player_souls_half_w=24,
    portrait_y=(64, 150),
    portrait_half_w=40,
    team_name={"left": (320, 2, 720, 40), "right": (1200, 2, 1600, 40)},
    match_id=(1690, 1038, 1920, 1064),
    minimap=(1500, 630, 1900, 1060),
    faction_hsv={"amber": (16, 30, 120, 100), "sapphire": (110, 128, 60, 110)},
)

# Night Shift #20 EU finals (YouTube 3AxyKVDgErI, uploaded 2026-01-08). Same soul totals
# as 2025, but each player's souls sit in a small box beside a level badge, higher up.
DLNS_2026_01 = LayoutProfile(
    name="dlns_2026_01",
    clock=(926, 60, 992, 90),
    team_souls={"left": (886, 63, 924, 91), "right": (1012, 63, 1052, 91)},
    soul_bar={"left": (869, 66, 876, 88), "right": (1040, 66, 1048, 88)},
    player_x={
        "left": (371, 463, 554, 643, 736, 829),
        "right": (1121, 1213, 1305, 1396, 1489, 1581),
    },
    player_souls_y=(138, 161),
    player_souls_half_w=21,
    portrait_y=(64, 140),
    portrait_half_w=40,
    team_name={"left": (320, 2, 720, 40), "right": (1200, 2, 1600, 40)},
    match_id=(1690, 1038, 1920, 1064),
    minimap=(1500, 630, 1900, 1060),
    faction_hsv={"amber": (16, 30, 120, 100), "sapphire": (108, 125, 70, 110)},
)

# Every measured layout by name. Night Shift #40 EU (dzTBAt8Ec7c, May 2026) already shows
# the dlns_2026 HUD (docs/readers/layouts.md).
LAYOUTS: dict[str, LayoutProfile] = {p.name: p for p in (DLNS_2026, DLNS_2025_08, DLNS_2026_01)}
PROFILES = LAYOUTS  # the name the scan tool and the pipeline already use

DEFAULT_FACTION_HSV = {"amber": (12, 27, 170, 140), "sapphire": (100, 122, 95, 130)}


def patch_faction(patch, layout: LayoutProfile) -> str | None:
    """Faction colour of a soul-bar patch under the layout's colour rule."""
    import cv2
    import numpy as np

    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    h, s, v = (float(x) for x in np.median(hsv.reshape(-1, 3), axis=0))
    for faction, (lo, hi, smin, vmin) in (layout.faction_hsv or DEFAULT_FACTION_HSV).items():
        if lo <= h <= hi and s >= smin and v >= vmin:
            return faction
    return None


def bar_faction(image, layout: LayoutProfile) -> dict[str, str | None]:
    """Layout-aware version of `vision.hud.bar_faction` (same result for dlns_2026)."""
    return {s: patch_faction(crop(image, layout.soul_bar[s]), layout) for s in ("left", "right")}


def detect_layout(image, candidates: dict[str, LayoutProfile] | None = None):
    """Which layout's live HUD this frame shows: (name, score) or (None, best score).

    A layout qualifies when its two soul-bar patches show the two faction colours under its
    own colour rule. Among those, the score is the share of its 12 player soul boxes that
    show the colour expected on their side (dead players' boxes turn grey, so it is rarely
    1). A frame without a live HUD qualifies for none."""
    best: tuple[str | None, float] = (None, 0.0)
    for name, lay in (candidates or LAYOUTS).items():
        bars = bar_faction(image, lay)
        if {bars["left"], bars["right"]} != {"amber", "sapphire"}:
            continue
        sc = _player_box_share(image, lay, bars)
        if sc > best[1]:
            best = (name, sc)
    return best if best[1] >= 0.5 else (None, best[1])


def _player_box_share(image, lay: LayoutProfile, bars: dict[str, str | None]) -> float:
    import cv2

    hits = 0
    for s in ("left", "right"):
        for i in range(6):
            hsv = cv2.cvtColor(crop(image, lay.player_souls_box(s, i)), cv2.COLOR_BGR2HSV)
            hsv = hsv.reshape(-1, 3).astype(int)
            h, sat, v = hsv[:, 0], hsv[:, 1], hsv[:, 2]
            if bars[s] == "amber":
                share = ((h >= 10) & (h <= 34) & (sat >= 90) & (v >= 80)).mean()
            else:
                share = ((h >= 98) & (h <= 128) & (sat >= 60) & (v >= 90)).mean()
            hits += bool(share >= 0.4)
    return hits / 12


def crop(image, box: Box):
    x0, y0, x1, y1 = box
    return image[y0:y1, x0:x1]
