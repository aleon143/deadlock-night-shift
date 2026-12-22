"""In-process hub between the analysis pipeline (any thread) and the HTTP service (asyncio).

The pipeline calls :meth:`StateBus.publish` with a contract §4 snapshot. The bus keeps the latest
snapshot, a bounded probability history for the current match, and fans the snapshot out to
asyncio subscribers. ``publish`` never blocks: a slow subscriber loses its oldest queued snapshot.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

SCHEMA_ID = "dlns-live/state/1"

# `finished`: the last state of a recording, after the deaths decided at its end (D40c).
PHASES = frozenset(
    {"in_game", "draft", "desk", "post_game", "replay", "paused", "unknown", "finished"}
)
HEALTH_STATUSES = frozenset({"live", "stale", "unreliable", "idle"})


class SchemaError(ValueError):
    """The published object is not a contract §4 snapshot."""


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_snapshot(snapshot: Any) -> None:
    """Reject objects that are not usable snapshots.

    Deliberately shallow: the contract allows any field to be ``null``, so only the schema id and
    the *types* of the fields the service itself reads are checked.
    """
    if not isinstance(snapshot, dict):
        raise SchemaError(f"snapshot must be a dict, got {type(snapshot).__name__}")
    schema = snapshot.get("schema")
    if schema != SCHEMA_ID:
        raise SchemaError(f"unsupported schema {schema!r}; expected {SCHEMA_ID!r}")
    for key in ("sides", "win_probability", "confidence", "health"):
        value = snapshot.get(key)
        if value is not None and not isinstance(value, dict):
            raise SchemaError(f"{key!r} must be an object or null")
    events = snapshot.get("recent_events")
    if events is not None and not isinstance(events, list):
        raise SchemaError("'recent_events' must be a list or null")
    phase = snapshot.get("phase")
    if phase is not None and phase not in PHASES:
        raise SchemaError(f"unknown phase {phase!r}")
    health = snapshot.get("health")
    if health is not None:
        status = health.get("status")
        if status is not None and status not in HEALTH_STATUSES:
            raise SchemaError(f"unknown health.status {status!r}")
    wp = snapshot.get("win_probability")
    if wp is not None:
        for side in ("amber", "sapphire"):
            p = wp.get(side)
            if p is not None and not (_is_number(p) and 0.0 <= p <= 1.0):
                raise SchemaError(f"win_probability.{side} must be within [0, 1] or null")
        a, b = wp.get("amber"), wp.get("sapphire")
        if a is not None and b is not None and abs(a + b - 1.0) > 0.011:
            raise SchemaError("win_probability.amber and .sapphire must add up to 1")
    # The snapshot is served as JSON: anything that cannot be written (NaN, infinity, an
    # object) is refused here, before it replaces the last good state.
    try:
        json.dumps(snapshot, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise SchemaError(f"snapshot is not valid JSON: {exc}") from exc


def snapshot_is_live(snapshot: dict[str, Any]) -> bool:
    health = snapshot.get("health") or {}
    return health.get("status") == "live"


class Subscription:
    """One asyncio consumer. Create with :meth:`StateBus.subscribe` from inside the loop."""

    def __init__(self, bus: StateBus, loop: asyncio.AbstractEventLoop, maxsize: int) -> None:
        self._bus = bus
        self._loop = loop
        self._queue: asyncio.Queue[tuple[int, dict[str, Any]]] = asyncio.Queue(maxsize=maxsize)
        self.dropped = 0
        self.closed = False

    def _offer(self, item: tuple[int, dict[str, Any]]) -> None:
        # Runs in the subscriber's loop thread.
        if self.closed:
            return
        while self._queue.full():
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:  # pragma: no cover - full() and empty cannot both hold
                break
            self.dropped += 1
        self._queue.put_nowait(item)

    def _offer_threadsafe(self, item: tuple[int, dict[str, Any]]) -> None:
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self._loop:
            self._offer(item)
            return
        # The loop may have been closed by a server shutdown; the publisher must not care.
        with contextlib.suppress(RuntimeError):
            self._loop.call_soon_threadsafe(self._offer, item)

    async def get(self) -> tuple[int, dict[str, Any]]:
        """Next ``(seq, snapshot)``; waits until one is published."""
        return await self._queue.get()

    def qsize(self) -> int:
        return self._queue.qsize()

    def close(self) -> None:
        self.closed = True
        self._bus._remove(self)

    def __enter__(self) -> Subscription:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


@dataclass(frozen=True)
class BusView:
    """Consistent read of the bus at one instant."""

    seq: int
    snapshot: dict[str, Any] | None
    age_s: float | None  # seconds since the latest publish, by the bus clock
    match_id: Any
    history: list[tuple[float, float]]  # (game_time_s, p_amber)


class StateBus:
    """Thread-safe latest-value hub with history and asyncio fan-out."""

    def __init__(
        self,
        *,
        history_max: int = 3600,
        queue_max: int = 32,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if history_max < 1 or queue_max < 1:
            raise ValueError("history_max and queue_max must be >= 1")
        self._lock = threading.Lock()
        self._clock = clock
        self._queue_max = queue_max
        self._latest: dict[str, Any] | None = None
        self._received_at: float | None = None
        self._seq = 0
        self._rejected = 0
        self._history: deque[tuple[float, float]] = deque(maxlen=history_max)
        self._history_match: Any = None
        self._subs: list[Subscription] = []

    # ── publisher side (any thread) ───────────────────────────────────────
    def publish(self, snapshot: dict[str, Any]) -> int:
        """Store and fan out one snapshot. Returns its sequence number.

        Raises :class:`SchemaError` (a ``ValueError``) when the object is not a contract §4
        snapshot; nothing is stored in that case. Never blocks on subscribers. The dict is kept
        by reference: do not mutate it after publishing.
        """
        try:
            validate_snapshot(snapshot)
        except SchemaError:
            with self._lock:
                self._rejected += 1
            raise
        # Contract section 4: a probability exists only in live play with live health. One
        # sent in any other state is dropped here rather than shown.
        if snapshot.get("win_probability") is not None and not (
            snapshot.get("phase") == "in_game" and snapshot_is_live(snapshot)
        ):
            snapshot = {**snapshot, "win_probability": None}
        with self._lock:
            self._seq += 1
            seq = self._seq
            self._latest = snapshot
            self._received_at = self._clock()
            self._record_history(snapshot)
            subs = list(self._subs)
        for sub in subs:
            sub._offer_threadsafe((seq, snapshot))
        return seq

    # Set by the pipeline while it reads a frame without a game (a draft panel, a scoreboard),
    # which may take seconds on a slow machine: the launcher then waits longer for a new state.
    slow_read = False

    def restore(self, snapshot: dict[str, Any]) -> None:
        """Add a snapshot that an earlier process published to the probability history: it
        does not become the latest state and is sent to nobody. For a pipeline that rebuilds a
        resumed session, so the graph of the running match is whole again after a restart."""
        validate_snapshot(snapshot)
        with self._lock:
            self._record_history(snapshot)

    def _record_history(self, snapshot: dict[str, Any]) -> None:
        match_id = snapshot.get("match_id")
        if match_id is not None and match_id != self._history_match:
            # A new match: the graph starts again. A null match id (not read yet) keeps the
            # current series instead of wiping it on every unreadable frame.
            self._history.clear()
            self._history_match = match_id
        wp = snapshot.get("win_probability")
        t = snapshot.get("game_time_s")
        if not wp or not _is_number(t) or not snapshot_is_live(snapshot):
            return
        if snapshot.get("phase") != "in_game":
            return
        p = wp.get("amber")
        if not _is_number(p):
            return
        t = float(t)
        # Keep game time strictly increasing: a re-read of the same second replaces the point,
        # and a clock that jumped back (corrected misread) discards the points it overtakes.
        while self._history and self._history[-1][0] >= t:
            self._history.pop()
        self._history.append((t, float(p)))

    # ── consumer side ────────────────────────────────────────────────────
    def view(self) -> BusView:
        with self._lock:
            age = None if self._received_at is None else max(0.0, self._clock() - self._received_at)
            return BusView(
                seq=self._seq,
                snapshot=self._latest,
                age_s=age,
                match_id=self._history_match,
                history=list(self._history),
            )

    def latest(self) -> dict[str, Any] | None:
        with self._lock:
            return self._latest

    def history(self) -> list[tuple[float, float]]:
        with self._lock:
            return list(self._history)

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "published": self._seq,
                "slow_read": self.slow_read,
                "rejected": self._rejected,
                "subscribers": len(self._subs),
                "dropped": sum(s.dropped for s in self._subs),
                "history_points": len(self._history),
            }

    def subscribe(self, *, maxsize: int | None = None) -> Subscription:
        """Subscribe from inside a running event loop. Close the subscription when done."""
        loop = asyncio.get_running_loop()
        sub = Subscription(self, loop, maxsize or self._queue_max)
        with self._lock:
            self._subs.append(sub)
        return sub

    def _remove(self, sub: Subscription) -> None:
        with self._lock, contextlib.suppress(ValueError):
            self._subs.remove(sub)
