"""Minimap structure readings -> the engine's objective state, shared by the live pipeline and
the scan replay (`eval.cv_eval.run_engine(minimap=True)`), so both run the same rules."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dlns_live.vision.hud import HudObservation


class StructureFeed:
    """One `StructureTracker` per match, fed from `obs.structures` on trusted live frames."""

    def __init__(self, tracker_factory: Callable[..., Any], fps: float) -> None:
        self.tracker_factory = tracker_factory
        self.fps = fps
        self.tracker: Any = None
        self.match_key: str | None = None
        self.late_lost: set[str] = set()

    def reset(self) -> None:
        self.tracker, self.match_key, self.late_lost = None, None, set()

    def apply(self, engine, obs: HudObservation, tick) -> None:
        """Feed minimap readings to the structure tracker and record destructions."""
        if tick.match is None or obs.structures is None:
            return
        if tick.clock.game_time_s is None:
            return  # replay or untrusted clock: the minimap shown is not the live one
        m = tick.match
        if self.match_key != m.match_key:
            self.tracker = self.tracker_factory(fps=self.fps)
            self.match_key, self.late_lost = m.match_key, set()
        was_known = m.objectives_observed
        destroyed = self.tracker.update(obs.structures, obs.video_time_s)
        # Structures already gone when the tracker first saw the map: counted, but no event,
        # since nobody saw them fall. Withdrawn if the icon shows up after all.
        late = set(self.tracker.lost_before_join)
        for key, step in [(k, 1) for k in late - self.late_lost] + [
            (k, -1) for k in self.late_lost - late
        ]:
            owner, kind = key.split(":")[0], key.split(":")[1]
            m.structures_lost[owner][kind] = m.structures_lost[owner].get(kind, 0) + step
        changed = late != self.late_lost
        self.late_lost = late
        # Counts are stated only once every structure's state is known (late join).
        m.objectives_observed = self.tracker.counts_known()
        if destroyed:
            events = engine.apply_structure_events(destroyed, tick.clock.game_time_s)
            tick.new_events.extend(events)
        if destroyed or changed or was_known != m.objectives_observed:
            if tick.features is not None:  # the engine withheld them: stay withheld
                tick.features = engine.features(tick.clock.game_time_s)
            tick.state["sides"] = engine._state(obs, tick.phase, tick.clock.game_time_s)["sides"]
