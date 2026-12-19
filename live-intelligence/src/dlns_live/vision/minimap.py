"""Which team structures are still standing, read from the broadcast minimap.

The minimap of the Night Shift broadcast is a fixed overlay: every structure icon is a diamond
at a fixed place (positions and sizes in `minimap_model.json`, measured on VOD kSoLtekXbKk).
An icon is drawn in its owner's colour (gold = amber, blue = sapphire); it drains to a dark
shade of the same hue as the structure loses health and disappears when it is destroyed.
Identity of every icon (tier and lane) was established against API destruction times, see
`docs/minimap.md`.

`MinimapReader.read` is stateless. For each structure it measures, inside the icon's diamond:

- `score`: fraction of pixels that have the owner's hue (bright or drained shade), after a
  morphological opening that removes lane lines;
- `busy`: fraction of pixels that are bright or saturated at all.

`present` is True when `score >= present_min`, False when `score <= absent_max` and the
diamond is quiet (`busy <= busy_max`: plain map background), and None otherwise: something
(a hero portrait, a ping, an ability effect) covers the spot, so this frame says nothing.
When the minimap itself is not on screen every structure is None.

`StructureTracker` turns the per-frame observations into destruction events by k-of-n
debouncing; it has no dependencies and is meant to be called by the engine.
"""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

MODEL_PATH = Path(__file__).with_name("minimap_model.json")


@dataclass(frozen=True)
class StructureObs:
    key: str  # "<owner>:<tier>:<lane|index>", e.g. "amber:guardian:left", "sapphire:patron"
    present: bool | None  # None = cannot tell this frame (occluded / minimap not visible)
    score: float  # fraction of the icon's diamond that has the owner's hue, 0..1
    busy: float = 0.0  # fraction of the diamond that is bright or saturated, 0..1
    dim: float = 0.0  # fraction with the owner's hue but too dark to count (drained icon)


class MinimapReader:
    def __init__(self, model: dict) -> None:
        self.model = model
        self.width, self.height = model["size"]
        t = model["thresholds"]
        self.present_min = float(t["present_min"])
        self.absent_max = float(t["absent_max"])
        self.busy_max = float(t["busy_max"])
        yy, xx = np.mgrid[0 : self.height, 0 : self.width]
        self.keys: list[str] = []
        self._owner: list[str] = []
        self._index: list[np.ndarray] = []  # flat pixel indices of each diamond
        for s in model["structures"]:
            inside = (np.abs(xx - s["cx"]) + np.abs(yy - s["cy"])) <= s["r"] - 1.0
            self.keys.append(s["key"])
            self._owner.append(s["key"].split(":")[0])
            self._index.append(np.flatnonzero(inside))
        self._arc: dict[str, np.ndarray] = {}
        for side, a in model["visibility"]["arcs"].items():
            dist = np.hypot(xx - a["cx"], yy - a["cy"])
            half = (yy < a["cy"] - 2) if a["half"] == "up" else (yy > a["cy"] + 2)
            self._arc[side] = np.flatnonzero((dist >= a["r_in"]) & (dist <= a["r_out"]) & half)
        self.arc_min = float(model["visibility"]["arc_min"])
        k = int(model["open_radius"])
        ky, kx = np.mgrid[-k : k + 1, -k : k + 1]
        self._kernel = ((np.abs(kx) + np.abs(ky)) <= k).astype(np.uint8)
        # Only the rows that hold icons or arcs are converted to HSV.
        used = np.concatenate([*self._index, *self._arc.values()])
        self._y0 = int(used.min() // self.width)
        self._y1 = int(used.max() // self.width) + 1
        shift = self._y0 * self.width
        self._index = [i - shift for i in self._index]
        self._arc = {k: v - shift for k, v in self._arc.items()}

    @classmethod
    def load_default(cls) -> MinimapReader:
        return cls(json.loads(MODEL_PATH.read_text()))

    # ------------------------------------------------------------------ pixels

    def _masks(
        self, minimap_bgr: np.ndarray
    ) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray], np.ndarray]:
        """Flat masks over the used rows: owner hue per side, its dim shade, and "busy"."""
        if minimap_bgr.shape[1] != self.width or minimap_bgr.shape[0] != self.height:
            shrink = minimap_bgr.shape[1] > self.width
            interp = cv2.INTER_AREA if shrink else cv2.INTER_LINEAR
            minimap_bgr = cv2.resize(minimap_bgr, (self.width, self.height), interpolation=interp)
        hsv = cv2.cvtColor(minimap_bgr[self._y0 : self._y1], cv2.COLOR_BGR2HSV)
        team, dim = {}, {}
        for side, c in self.model["colors"].items():
            lo = (c["h"][0], c["s_min"], c["v_min"])
            hi = (c["h"][1], 255, 255)
            bright = cv2.inRange(hsv, lo, hi)
            d = c["dim"]
            dark = np.zeros_like(bright)
            for h0, h1 in d["h"]:
                band = cv2.inRange(hsv, (h0, d["s_min"], d["v"][0]), (h1, 255, d["v"][1]))
                dark = cv2.bitwise_or(dark, band)
            dark = cv2.bitwise_and(dark, cv2.bitwise_not(bright))
            # Opening with a small diamond keeps icon-sized blobs and removes the lane lines
            # (up to 6 px wide) that run through the spot of a destroyed structure. The dim
            # shade takes part so that a drained icon stays one blob.
            solid = cv2.morphologyEx(cv2.bitwise_or(bright, dark), cv2.MORPH_OPEN, self._kernel)
            team[side] = cv2.bitwise_and(solid, bright).ravel()
            dim[side] = cv2.bitwise_and(solid, dark).ravel()
        b = self.model["busy"]
        bright = cv2.inRange(hsv, (0, 0, b["v_min"]), (180, 255, 255))
        vivid = cv2.inRange(hsv, (0, b["s_min"], b["s_v_min"]), (180, 255, 255))
        return team, dim, cv2.bitwise_or(bright, vivid).ravel()

    def _visible(self, team: dict[str, np.ndarray]) -> bool:
        # The two base arcs are the largest static shapes of the overlay; heroes only cover
        # their own one (at spawn), so one intact arc plus a trace of the other is required.
        fill = [float(np.count_nonzero(team[s][i])) / i.size for s, i in self._arc.items()]
        return max(fill) >= self.arc_min and min(fill) >= self.arc_min / 2

    # --------------------------------------------------------------------- API

    def is_minimap_visible(self, minimap_bgr: np.ndarray) -> bool:
        """False when the minimap is covered or absent (replay, caster camera, draft...)."""
        team, _, _ = self._masks(minimap_bgr)
        return self._visible(team)

    def read(self, minimap_bgr: np.ndarray) -> list[StructureObs]:
        team, dim_mask, busy_mask = self._masks(minimap_bgr)
        visible = self._visible(team)
        out = []
        for key, owner, index in zip(self.keys, self._owner, self._index, strict=True):
            score = float(np.count_nonzero(team[owner][index])) / index.size
            busy = float(np.count_nonzero(busy_mask[index])) / index.size
            dim = float(np.count_nonzero(dim_mask[owner][index])) / index.size
            present: bool | None
            if not visible:
                present = None
            elif score >= self.present_min:
                present = True
            elif score + dim <= self.absent_max and busy <= self.busy_max:
                present = False
            else:
                present = None
            out.append(StructureObs(key, present, score, busy, dim))
        return out


@dataclass(frozen=True)
class DestructionEvent:
    key: str
    time_s: float  # time of the first frame of the sustained absence (best estimate)
    declared_s: float  # time of the frame at which the tracker became sure

    def __iter__(self):
        """Unpacks as `(key, time_s)`, the pair the engine consumes."""
        yield self.key
        yield self.time_s


class StructureTracker:
    """k-of-n debouncing of `StructureObs` into one-way destruction events.

    A structure must first be seen present on `arm_frames` frames (so a minimap that comes up
    without icons, as before the game starts, destroys nothing). It is then declared destroyed
    when `absent_needed` of its last `window` informative observations (present True/False;
    None is ignored) are absent. Destroyed structures never come back. Defaults are the values
    measured at 1 fps (`minimap_model.json`); `fps` scales the frame counts for other rates.

    `time_s` may be any monotonic time (game clock or video time); the tracker only copies it.
    """

    def __init__(
        self,
        *,
        fps: float | None = None,
        arm_frames: int | None = None,
        window: int | None = None,
        absent_needed: int | None = None,
    ) -> None:
        defaults = json.loads(MODEL_PATH.read_text())["tracker"]
        scale = (fps or defaults["fps"]) / defaults["fps"]
        self.arm_frames = arm_frames or max(1, round(defaults["arm_frames"] * scale))
        self.window = window or max(1, round(defaults["window"] * scale))
        self.absent_needed = absent_needed or max(1, round(defaults["absent_needed"] * scale))
        if self.absent_needed > self.window:
            raise ValueError("absent_needed cannot exceed window")
        self._seen: dict[str, int] = {}
        self._recent: dict[str, deque[tuple[float, bool]]] = {}
        self.destroyed: dict[str, DestructionEvent] = {}

    def params(self) -> dict[str, int]:
        return {
            "arm_frames": self.arm_frames,
            "window": self.window,
            "absent_needed": self.absent_needed,
        }

    def is_standing(self, key: str) -> bool | None:
        """True/False once known; None while the structure has never been seen."""
        if key in self.destroyed:
            return False
        return True if self._seen.get(key, 0) >= self.arm_frames else None

    def lost_counts(self) -> dict[str, int]:
        """Destroyed structures per side as the contract's state features (docs/contracts.md §2):
        `<side>_guardians_lost`, `<side>_walkers_lost`, `<side>_base_lost` (base guardians +
        shrines). Counts what has been declared so far; never decreases."""
        out = {
            f"{side}_{name}": 0
            for side in ("amber", "sapphire")
            for name in ("guardians_lost", "walkers_lost", "base_lost")
        }
        names = {
            "guardian": "guardians_lost",
            "walker": "walkers_lost",
            "base_guardian": "base_lost",
            "shrine": "base_lost",
        }
        for key in self.destroyed:
            side, tier = key.split(":")[:2]
            if tier in names:
                out[f"{side}_{names[tier]}"] += 1
        return out

    def update(self, time_s, observations=None) -> list[DestructionEvent]:
        """Feed one frame. Accepts `update(time_s, observations)` or, as the pipeline calls it,
        `update(observations, time_s)`; an observation is a `StructureObs` or a dict with at
        least `key` and `present`. Each returned event unpacks as `(key, time_s)`."""
        if not isinstance(time_s, int | float):
            time_s, observations = observations, time_s
        events = []
        for item in observations:
            obs = (
                StructureObs(item["key"], item["present"], 0.0) if isinstance(item, dict) else item
            )
            if obs.present is None or obs.key in self.destroyed:
                continue
            seen = self._seen.get(obs.key, 0)
            if obs.present:
                self._seen[obs.key] = seen + 1
            elif seen < self.arm_frames:
                continue  # not armed: absence before the icon was ever seen means nothing
            recent = self._recent.setdefault(obs.key, deque(maxlen=self.window))
            recent.append((time_s, obs.present))
            absent = [t for t, present in recent if not present]
            if len(absent) >= self.absent_needed:
                event = DestructionEvent(obs.key, absent[0], time_s)
                self.destroyed[obs.key] = event
                events.append(event)
        return events
