"""Which team structures are still standing, read from the broadcast minimap.

The minimap of the Night Shift broadcast is a fixed overlay: every structure icon is a diamond
at a fixed place (positions and sizes in `minimap_model.json`, measured on VOD kSoLtekXbKk).
An icon is drawn in its owner's colour (gold = amber, blue = sapphire); it drains to a dark
shade of the same hue as the structure loses health and disappears when it is destroyed.
Identity of every icon (tier and lane) was established against API destruction times, see
`docs/readers/minimap.md`.

`MinimapReader.read` is stateless. For each structure it measures, inside the icon's diamond:

- `score`: fraction of pixels that have the owner's hue (bright or drained shade), after a
  morphological opening that removes lane lines;
- `busy`: fraction of pixels that are bright or saturated at all.

`present` is True when `score >= present_min`, False when `score <= absent_max` and the
diamond is quiet (`busy <= busy_max`: plain map background), and None otherwise: something
(a hero portrait, a ping, an ability effect) covers the spot, so this frame says nothing.
When the minimap itself is not on screen every structure is None.

`StructureTracker` turns the per-frame observations into destruction events by debouncing
over elapsed time; it has no dependencies and is meant to be called by the engine.
"""

from __future__ import annotations

import json
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

MODEL_PATH = Path(__file__).with_name("minimap_model.json")
# The 2026 regular-season broadcasts (weeks 40, 52, 55) show a round minimap with the same
# structures in other places; the finals (weeks 58, 59) show the map of `MODEL_PATH`.
ROUND_MODEL_PATH = Path(__file__).with_name("minimap_model_round.json")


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
    def load_default(cls) -> MultiMinimapReader:
        """Both known minimaps: each frame is read with the one whose base arcs it shows."""
        return MultiMinimapReader(
            [cls(json.loads(p.read_text())) for p in (MODEL_PATH, ROUND_MODEL_PATH)]
        )

    def arc_fill(self, minimap_bgr: np.ndarray) -> float:
        """How well the frame shows this map's base arcs: the mean fill of the two. (A hero
        or a broadcast bar can cover one arc, so the lesser fill alone misleads.)"""
        team, _, _ = self._masks(minimap_bgr)
        return self._arc_fill(team)

    def _arc_fill(self, team: dict[str, np.ndarray]) -> float:
        fills = [float(np.count_nonzero(team[s][i])) / i.size for s, i in self._arc.items()]
        return sum(fills) / len(fills)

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

    last_fills: list[float] | None = None

    def commit(self, fills: list[float] | None = None) -> None:
        """One geometry: nothing to learn (same interface as `MultiMinimapReader`)."""

    def reset(self) -> None:
        """One geometry: nothing to forget."""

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
    declared_s: float  # time of the frame at which the tracker became sure (live latency)
    before_join: bool = False  # True: already gone when observation began; time_s is a bound

    def __iter__(self):
        """Unpacks as `(key, time_s)`, the pair the engine consumes."""
        yield self.key
        yield self.time_s


_LOSS_FEATURE = {
    "guardian": "guardians_lost",
    "walker": "walkers_lost",
    "base_guardian": "base_lost",
    "shrine": "base_lost",
}
_SIDES = ("amber", "sapphire")


class StructureTracker:
    """Debounces `StructureObs` into one-way destruction events, by elapsed time.

    Evidence is measured in seconds, not frames, so the result does not depend on the sampling
    rate or on dropped frames: every frame is worth the time since the previous `update`
    call, capped at `max_dt_s` (a frame after a gap proves nothing about the gap). `time_s`
    may be game clock or video time but must be the same clock on every call.

    - A structure is *armed* after `arm_s` seconds of present readings with no absent reading
      in between, so a minimap that comes up without icons (before the game starts) destroys
      nothing and a trooper wave on a destroyed spot is not taken for the icon.
    - An armed structure is declared destroyed when `absent_s` of the last `window_s` seconds
      of informative readings (present True/False; None is ignored and stops no clock) were
      absent. Destroyed structures never come back.
    - Late join: a structure that has never been seen present and has read absent for
      `late_absent_s` seconds without a single present reading is taken as lost before the
      tracker started (`lost_before_join`). No event is emitted for it unless
      `emit_late_join=True`, and it is withdrawn if the icon later shows up.

    Until every structure behind a count is armed, destroyed or lost-before-join, that count
    is unknown: `lost_counts()` gives None for it and `counts_known()` is False.

    Defaults are in `minimap_model.json`. `fps` is only a hint for the weight of the very
    first frame. `arm_frames`, `window` and `absent_needed` are the old names of the three
    durations (they were frame counts at 1 fps, that is, seconds).
    """

    def __init__(
        self,
        *,
        fps: float | None = None,
        arm_s: float | None = None,
        window_s: float | None = None,
        absent_s: float | None = None,
        late_absent_s: float | None = None,
        max_dt_s: float | None = None,
        emit_late_join: bool = False,
        arm_frames: float | None = None,
        window: float | None = None,
        absent_needed: float | None = None,
        keys: Iterable[str] | None = None,
    ) -> None:
        model = json.loads(MODEL_PATH.read_text())
        d = model["tracker"]
        self.arm_s = float(arm_s or arm_frames or d["arm_s"])
        self.window_s = float(window_s or window or d["window_s"])
        self.absent_s = float(absent_s or absent_needed or d["absent_s"])
        self.late_absent_s = float(late_absent_s or d["late_absent_s"])
        self.max_dt_s = float(max_dt_s or d["max_dt_s"])
        if self.absent_s > self.window_s:
            raise ValueError("absent_s cannot exceed window_s")
        self.emit_late_join = emit_late_join
        self.keys = list(keys) if keys is not None else [x["key"] for x in model["structures"]]
        self._first_dt = min(self.max_dt_s, 1.0 / fps if fps else 1.0)
        self._last_time: float | None = None
        self._present_s: dict[str, float] = {}  # seconds of present readings
        self._unseen_absent: dict[str, tuple[float, float]] = {}  # key -> (first time, seconds)
        self._recent: dict[str, deque[tuple[float, bool, float]]] = {}
        self.destroyed: dict[str, DestructionEvent] = {}
        self.lost_before_join: dict[str, DestructionEvent] = {}

    def params(self) -> dict[str, float]:
        return {
            "arm_s": self.arm_s,
            "window_s": self.window_s,
            "absent_s": self.absent_s,
            "late_absent_s": self.late_absent_s,
            "max_dt_s": self.max_dt_s,
        }

    def _armed(self, key: str) -> bool:
        return self._present_s.get(key, 0.0) >= self.arm_s - 1e-6

    def is_standing(self, key: str) -> bool | None:
        """True/False once known; None while the structure's state is unknown."""
        if key in self.destroyed or key in self.lost_before_join:
            return False
        return True if self._armed(key) else None

    def lost_counts(self) -> dict[str, int | None]:
        """Lost structures per side as the contract's state features
        (docs/how-it-works/contracts.md §2):
        `<side>_guardians_lost`, `<side>_walkers_lost`, `<side>_base_lost` (base guardians +
        shrines). A count is None until the state of every structure behind it is known;
        structures lost before the tracker joined are included."""
        lost = {f"{side}_{name}": 0 for side in _SIDES for name in set(_LOSS_FEATURE.values())}
        unknown = set()
        for key in self.keys:
            side, tier = key.split(":")[:2]
            if tier not in _LOSS_FEATURE:
                continue
            feature = f"{side}_{_LOSS_FEATURE[tier]}"
            standing = self.is_standing(key)
            if standing is None:
                unknown.add(feature)
            elif not standing:
                lost[feature] += 1
        return {k: (None if k in unknown else v) for k, v in sorted(lost.items())}

    def counts_known(self) -> bool:
        """True once every loss count is a number (see `lost_counts`)."""
        return all(v is not None for v in self.lost_counts().values())

    def update(self, time_s, observations=None) -> list[DestructionEvent]:
        """Feed one frame. Accepts `update(time_s, observations)` or, as the pipeline calls it,
        `update(observations, time_s)`; an observation is a `StructureObs` or a dict with at
        least `key` and `present`. Each returned event unpacks as `(key, time_s)`."""
        if not isinstance(time_s, int | float):
            time_s, observations = observations, time_s
        if self._last_time is None or time_s <= self._last_time:
            dt = self._first_dt if self._last_time is None else 0.0
        else:
            dt = min(time_s - self._last_time, self.max_dt_s)
        self._last_time = time_s if self._last_time is None else max(time_s, self._last_time)
        events = []
        for item in observations:
            obs = (
                StructureObs(item["key"], item["present"], 0.0) if isinstance(item, dict) else item
            )
            key = obs.key
            if obs.present is None or key in self.destroyed:
                continue
            if obs.present:
                self._present_s[key] = self._present_s.get(key, 0.0) + dt
                self._unseen_absent.pop(key, None)
                if self._armed(key):
                    self.lost_before_join.pop(key, None)  # the icon is there after all
            elif not self._armed(key):
                # Absence before the icon was armed: only the late-join rule may use it, and
                # the present readings so far were not the icon (trooper waves and portraits
                # make a destroyed spot read present now and then), so arming starts over.
                self._present_s[key] = 0.0
                if key not in self.lost_before_join:
                    first, total = self._unseen_absent.get(key, (time_s, 0.0))
                    total += dt
                    self._unseen_absent[key] = (first, total)
                    if total >= self.late_absent_s - 1e-6:
                        event = DestructionEvent(key, first, time_s, before_join=True)
                        self.lost_before_join[key] = event
                        if self.emit_late_join:
                            events.append(event)
                continue
            recent = self._recent.setdefault(key, deque())
            recent.append((time_s, obs.present, dt))
            total = sum(w for _, _, w in recent)
            while total - recent[0][2] >= self.window_s - 1e-6:
                total -= recent.popleft()[2]
            absent = [(t, w) for t, present, w in recent if not present]
            if sum(w for _, w in absent) >= self.absent_s - 1e-6:
                event = DestructionEvent(key, absent[0][0], time_s)
                self.destroyed[key] = event
                events.append(event)
        return events


class MultiMinimapReader:
    """Several minimap geometries with the same structure keys (the finals map and the
    round map). A broadcast keeps one map, so the choice is sticky: a running average of
    each geometry's arc fill over the live frames seen so far decides which geometry reads a
    frame. A single frame decides poorly (in about 1 % of round-map frames a hero or the
    broadcast's souls bar covers an arc and the other geometry scores higher, which read
    whole bases as destroyed).

    Reading does not change the evidence: the caller adds a frame's fills (`last_fills`,
    stored with the observation as `minimap_fills`) with `commit(fills)` once the engine has
    accepted the frame as live (Codex late r1 #1: replay frames of another map must not
    switch the geometry of the live game). Because the fills are stored, a rebuild from
    stored observations commits the same ones and restores the same choice (Codex late
    r2 #1)."""

    EVIDENCE_RATE = 0.05  # weight of each new frame in the running average (~20 frames)

    def __init__(self, readers: list[MinimapReader]) -> None:
        keys = readers[0].keys
        if any(sorted(r.keys) != sorted(keys) for r in readers):
            raise ValueError("minimap geometries must name the same structures")
        self.readers = readers
        self.keys = list(keys)
        self._evidence: list[float] | None = None
        self.last_fills: list[float] | None = None  # fills of the last frame read

    def pick(self, minimap_bgr: np.ndarray) -> MinimapReader:
        """The geometry to read this frame with: the best running average, or this frame's
        best fill while there is no evidence yet. Keeps the frame's fills in `last_fills`."""
        fills = [r.arc_fill(minimap_bgr) for r in self.readers]
        self.last_fills = fills
        score = self._evidence if self._evidence is not None else fills
        return self.readers[max(range(len(score)), key=score.__getitem__)]

    def commit(self, fills: list[float] | None = None) -> None:
        """Add a live frame's fills (default: the last frame read) to the evidence."""
        if fills is None:
            fills = self.last_fills
        if (
            fills is None
            or len(fills) != len(self.readers)
            or max(fills) < min(r.arc_min for r in self.readers)
        ):
            return
        if self._evidence is None:
            self._evidence = fills
        else:
            a = self.EVIDENCE_RATE
            self._evidence = [
                (1 - a) * e + a * f for e, f in zip(self._evidence, fills, strict=True)
            ]

    def reset(self) -> None:
        """Forget the evidence (a new broadcast may use the other map)."""
        self._evidence = None
        self.last_fills = None

    def learned(self) -> list[float] | None:
        """The evidence so far, for a checkpoint of the analyzer's state."""
        return self._evidence

    def relearn(self, evidence: list[float] | None) -> None:
        self._evidence = evidence

    def is_minimap_visible(self, minimap_bgr: np.ndarray) -> bool:
        return any(r.is_minimap_visible(minimap_bgr) for r in self.readers)

    def read(self, minimap_bgr: np.ndarray) -> list[StructureObs]:
        return self.pick(minimap_bgr).read(minimap_bgr)
