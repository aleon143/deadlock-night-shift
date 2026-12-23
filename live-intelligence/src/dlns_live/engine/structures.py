"""Minimap structure readings -> the engine's objective state, shared by the live pipeline and
the scan replay (`eval.cv_eval.run_engine(minimap=True)`), so both run the same rules.

Two plausibility guards (D37). They were written when only the 2026 finals map was known; an
older map (weeks 40, 52 and 55 show a round minimap with structures elsewhere) put icons off
their expected spots, and they read as absent. The round map has its own geometry now (D45),
and the guards stay for a map not seen yet:

- A loss earlier than any loss of that kind in the API is impossible. The earliest losses
  over all 548 DLNS matches (label_source = api) are guardian 171 s, walker 411 s, base
  guardian or shrine 526 s, patron 615 s. A loss dated more than `FLOOR_MARGIN_S` before that
  means the geometry does not fit this broadcast: structure state is off for the match.
- Losses come in lane order: in the same matches a team's first walker loss follows a guardian
  loss (1025 of 1025 team-games) and its first base loss follows a walker loss (655 of 655).
  Counts that break the order are withheld while they do (an icon under a portrait can make
  them do so for a moment).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dlns_live.vision.hud import HudObservation

EARLIEST_LOSS_S = {"guardian": 171, "walker": 411, "base_guardian": 526, "shrine": 526}
EARLIEST_LOSS_S["patron"] = 615
FLOOR_MARGIN_S = 60
TIER_ORDER = (("guardian",), ("walker",), ("base_guardian", "shrine"), ("patron",))


def _kind(key: str) -> str:
    return key.split(":")[1]


def impossibly_early(kind: str, game_time_s: float) -> bool:
    floor = EARLIEST_LOSS_S.get(kind)
    return floor is not None and game_time_s < floor - FLOOR_MARGIN_S


def out_of_order(lost: dict[str, int]) -> bool:
    """True if a side has lost a structure while the tier in front of it stands."""
    counts = [sum(lost.get(k, 0) for k in tier) for tier in TIER_ORDER]
    return any(counts[i] > 0 and counts[i - 1] == 0 for i in range(1, len(counts)))


class StructureFeed:
    """One `StructureTracker` per match, fed from `obs.structures` on trusted live frames."""

    def __init__(self, tracker_factory: Callable[..., Any], fps: float) -> None:
        self.tracker_factory = tracker_factory
        self.fps = fps
        self.reset()

    def reset(self) -> None:
        self.tracker: Any = None
        self.match_key: str | None = None
        self.match: Any = None  # the match object the tracker belongs to
        self.late_lost: set[str] = set()
        self.first_game_t: float | None = None
        self.mismatch: str | None = None  # why structure state is off for this match

    def state(self) -> dict[str, Any]:
        """What `reset` clears, for a checkpoint of the analyzer's state."""
        return {k: v for k, v in vars(self).items() if k not in ("tracker_factory", "fps")}

    def restore(self, state: dict[str, Any]) -> None:
        vars(self).update(state)

    @staticmethod
    def live(obs: HudObservation, tick) -> bool:
        """True when the frame's minimap readings belong to the live game: a match, readings,
        and a trusted clock (a replay or an untrusted clock shows some other minimap)."""
        return (
            tick.match is not None
            and obs.structures is not None
            and tick.clock.game_time_s is not None
        )

    def apply(self, engine, obs: HudObservation, tick, reader=None) -> None:
        """Feed minimap readings to the structure tracker and record destructions. A
        `reader` given learns the frame's stored arc fills only when it is live (`commit`)."""
        if not self.live(obs, tick):
            return
        fills = getattr(obs, "minimap_fills", None)
        if reader is not None and fills is not None and hasattr(reader, "commit"):
            reader.commit(fills)
        t = tick.clock.game_time_s
        m = tick.match
        if self.match is not m:
            # Another match. The same match getting its confirmed ID changes only its key: the
            # tracker and the losses it counted stay (Codex late r5 #1: a reset there
            # counted the same structures again).
            self.reset()
            self.tracker = self.tracker_factory(fps=self.fps)
            self.match, self.first_game_t = m, t
        self.match_key = m.match_key
        if self.mismatch is not None:
            return
        was_known = m.objectives_observed
        destroyed = self.tracker.update(obs.structures, obs.video_time_s)
        late = set(self.tracker.lost_before_join)
        bad = [k for k in late if impossibly_early(_kind(k), self.first_game_t)]
        bad += [k for k, _ in destroyed if impossibly_early(_kind(k), t)]
        if bad:
            self._switch_off(engine, obs, tick, f"impossible loss {sorted(bad)} at {t}s")
            return
        # Structures already gone when the tracker first saw the map: counted, but no event,
        # since nobody saw them fall. Withdrawn if the icon shows up after all.
        changed = self._set_late(m, late)
        if destroyed:
            events = engine.apply_structure_events(destroyed, t)
            tick.new_events.extend(events)
        # Counts are stated only once every structure's state is known (late join), and only
        # while they are in lane order.
        m.objectives_observed = self.tracker.counts_known() and not any(
            out_of_order(lost) for lost in m.structures_lost.values()
        )
        if destroyed or changed or was_known != m.objectives_observed:
            self._refresh(engine, obs, tick)

    def _set_late(self, m, late: set[str]) -> bool:
        for key, step in [(k, 1) for k in late - self.late_lost] + [
            (k, -1) for k in self.late_lost - late
        ]:
            owner, kind = key.split(":")[0], _kind(key)
            m.structures_lost[owner][kind] = m.structures_lost[owner].get(kind, 0) + step
        changed = late != self.late_lost
        self.late_lost = late
        return changed

    def _switch_off(self, engine, obs, tick, reason: str) -> None:
        """The minimap does not fit this broadcast: no structure state for the match."""
        self.mismatch = reason
        self._set_late(tick.match, set())
        tick.match.objectives_observed = False
        self._refresh(engine, obs, tick)

    @staticmethod
    def _refresh(engine, obs, tick) -> None:
        t = tick.clock.game_time_s
        if tick.features is not None:  # the engine withheld them: stay withheld
            tick.features = engine.features(t)
        tick.state["sides"] = engine._state(obs, tick.phase, t)["sides"]
