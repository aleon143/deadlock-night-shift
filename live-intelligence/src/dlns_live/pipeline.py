"""The live pipeline: frames -> observations -> engine -> store -> model -> state bus.

One `Pipeline` handles one source. For a live source a reader thread keeps only the newest
frame (a bounded queue of one), so a slow tick drops frames instead of falling behind. For a
file every sampled frame is processed. On start, observations already stored for the source
are replayed through a fresh engine, which rebuilds the state without re-reading video.
"""

from __future__ import annotations

import contextlib
import dataclasses
import itertools
import json
import queue
import threading
import time
import uuid
from collections import deque
from datetime import UTC, datetime
from typing import Any

import cv2
import numpy as np

from dlns_live import checkpoint
from dlns_live.db.store import Store, now_iso
from dlns_live.engine.engine import FACTIONS, Engine, Tick
from dlns_live.engine.structures import StructureFeed
from dlns_live.ml.team_shadow import first_kickoffs, results_of_evening
from dlns_live.video.source import Frame, capture_clock
from dlns_live.vision.hud import HudObservation, observation_from_dict, read_hud
from dlns_live.vision.layout import LayoutProfile, crop

STALE_AFTER_S = 5.0  # contract section 4: no trusted frame for longer than this is stale
IDLE_AFTER_S = 5.0


def _event_row(e, run_id: str) -> dict[str, Any]:
    row = dataclasses.asdict(e)
    row["run_id"] = run_id
    return row


def _archived_start(match_id: int | None) -> int | None:
    """The start time of an archived match (read only), or None."""
    if match_id is None:
        return None
    try:
        from dlns_live.ml.features import _start_epoch
        from dlns_live.tools.labels import load_match

        return _start_epoch(load_match(match_id)["start_time"])
    except Exception:  # not archived or no usable start time
        return None


CHECKPOINT_EVERY = 20  # frames of a live session between two saved states


class Rejoin:
    """Places the first frames of a resumed stream on the stored timeline. A segmented stream
    starts again some segments back, with a delay that may differ from the last run's, so
    clocks say only roughly what its frames show. Stored again as new, seconds already stored
    set the game clock back, and the engine takes the rest of the game for a replay (Claude r1
    #1). The game clock on screen decides instead: frames up to the last stored game second
    are left out, and the first one past it comes after that second by the game time between
    them.

    One reading, or two, can be wrong for seconds on end (a 5 read as a 6), and a highlight
    shows another clock (Claude r2 A). So a reading counts only while most of the recent ones
    run along with it, and one that is behind, or further ahead than the time that passed
    allows, is not believed before the stream is past its first `BACK_S`. What the picture
    cannot say (no game, another game, a stop of the clock) is left to the estimate."""

    BACK_S = 30.0  # how far back a stream may start, and how wrong the estimate may be
    OTHER_GAME_S = 120  # further behind than this is another game
    HOLD_MAX_S = 120.0  # frames left out before giving up
    UNREADABLE_MAX_S = 30.0  # of those, in a row and in game without a clock
    CLOCK_SHORT_S = 90.0  # more real time than this beyond the game time: not one stretch
    AGREE = 3  # readings that must run together, and more than half of the last `RECENT`
    RECENT = 10

    def __init__(self, game_t: int | None, game_v: float, last_v: float, period_s: float) -> None:
        self.game_t, self.game_v = game_t, game_v  # the last trusted game second, and when
        self.last_v, self.period_s = last_v, period_s  # the last stored frame
        self.shift: float | None = None  # set once the frames are placed
        self._began: float | None = None
        self._held = self._unreadable = 0.0  # seconds
        self._read: deque[tuple[float, int]] = deque(maxlen=self.RECENT)

    def place(self, v: float, in_game: bool, clock: int | None) -> float | None:
        """The session time of a frame estimated at `v`, or None to leave it out."""
        if self.shift is not None:
            return v + self.shift
        if self._began is None:
            self._began = v
        nearest = self.last_v + self.period_s  # never on or before a stored frame
        if self.game_t is None:  # no game was running: nothing to line up with
            self.shift = max(v, nearest) - v
            return v + self.shift
        if not in_game:
            self.last_v = max(v, nearest)
            return self.last_v
        self._held += self.period_s
        if clock is None:
            self._unreadable += self.period_s
            at = None
        else:
            self._unreadable = 0.0
            self._read.append((v, clock))
            at = self._by_clock(v, clock)
        waited = self._held > self.HOLD_MAX_S or self._unreadable > self.UNREADABLE_MAX_S
        if at is None and not waited:
            return None
        at = max(v if at is None else at, nearest)
        self.shift = at - v
        return at

    def _by_clock(self, v: float, clock: int) -> float | None:
        assert self.game_t is not None and self._began is not None
        together = sum(abs((c - clock) - (w - v)) <= 1.5 for w, c in self._read)
        # In a pause the clock stands still instead of running with the frames.
        still = sum(c == clock for _, c in self._read)
        agree = max(together, still)
        if agree < self.AGREE or 2 * agree <= len(self._read):
            return None
        gain, passed = clock - self.game_t, v - self.game_v
        early = v - self._began < self.BACK_S
        if gain < 0 or (gain == 0 and still < agree):
            other = gain < -self.OTHER_GAME_S and not early
            return v if other or passed > self.OTHER_GAME_S else None
        if gain > passed + self.BACK_S and early:
            return None
        return v if passed - gain > self.CLOCK_SHORT_S else self.game_v + gain


class Pipeline:
    def __init__(
        self,
        source_id: str,
        store: Store,
        layout: LayoutProfile,
        reader,
        *,
        dead_model=None,
        minimap=None,
        postgame=None,
        model=None,
        shadow=None,
        bus=None,
        run_id: str | None = None,
        static_every: int = 10,
        fps: float = 2.0,
        commit_every: int = 20,
        live_capture: bool = False,
        keep_capture_clock: bool = False,
        extra_readers=(),
    ) -> None:
        # A device or stream session: the clocks at each frame's capture are stored, so a
        # process that resumes the session can measure the gap (docs/reports/live-resume.md).
        self.keep_capture_clock = keep_capture_clock
        self.extra_readers = list(extra_readers)  # contract 6.3 hooks, vision/extra_readers.py
        # True only for a capture of a game being played now (device, declared live stream).
        self.live_capture = live_capture
        self.source_id = source_id
        self.store = store
        self.layout = layout
        self.reader = reader
        self.dead_model = dead_model
        self.minimap = minimap  # (MinimapReader, StructureTracker factory) or None
        self.postgame = postgame  # PostGameReader or None
        self.postgame_every = max(int(round(fps * 2)), 1)  # idle frames between scoreboard reads
        self.model = model
        # ml/team_shadow.py: a second probability, stored and never published.
        self.shadow = shadow
        self._shadow_gap: tuple[tuple, float] | None = None  # rating gap of the current match
        self._pregame: dict = {}  # the context of the last live prediction
        self.bus = bus
        self.fps = fps
        self.static_every = static_every
        self.commit_every = commit_every
        self.run_id = run_id or (
            f"run-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}"
        )
        self.engine = Engine(source_id, store, store.corrections(source_id))
        self._structure_feed = (
            StructureFeed(self.minimap[1], self.fps) if self.minimap is not None else None
        )
        self._n = 0
        # The match last written and the key it was written under. The object is held, not
        # its id(): a finished match is freed and its id() can be handed to a later one.
        self._stored: tuple[object, str] | None = None
        self._rebuilding = False
        self._state_key: str | None = None  # what a saved state depends on, computed once
        self._rejoin: Rejoin | None = None  # placing the frames of a resumed stream
        self._left_out = False  # the last frame showed what is stored and was not kept
        self._no_checkpoints = False  # saving the state failed once
        # A finished recording resumed to continue: its end is undone only when a new frame
        # actually arrives (Codex late r1 #3).
        self._continuing_finished = False
        # A continuation's first frame is published, and its debug image shown, only once it
        # is committed (Codex late r5 #3): a rejected frame never reaches the bus, its history
        # or the debug view. `_settled_snapshot` is the state to fall back on.
        self._settled_snapshot: dict | None = None
        self._held_debug: tuple | None = None
        self._last_trusted_v: float | None = None
        self._last_in_game_v: float | None = None
        self._latency = deque(maxlen=50)
        self._debug_jpeg: bytes | None = None
        self.last_snapshot: dict | None = None
        model_version = getattr(model, "model_version", None) if model else None
        store.add_source(source_id, "unknown", None)  # no-op when the caller registered it
        store.add_run(
            self.run_id,
            source_id,
            layout=layout.name,
            reader=getattr(reader, "name", type(reader).__name__),
            model_version=model_version,
            params={"fps": fps},
        )
        store.commit()

    # --- recovery -------------------------------------------------------------------------

    def resume(self, *, continuing: bool = False) -> float | None:
        """Rebuild engine state and every derived row from the stored observations, in one
        transaction: if it fails, the database is as it was. Returns the last video time.
        A source whose recording had ended is settled again, unless `continuing`: more of it
        may follow, so the engine is left unfinalized (Codex week-52 r4 F). The source stays
        marked ended until `run` gets a new frame; a continuation that brings none settles
        it again (Codex late r1 #3)."""
        self.store.commit()
        if continuing:
            self._settled_snapshot = self.last_snapshot
        # Start from nothing each time, so a second attempt after a failure is a clean one.
        self.engine = Engine(self.source_id, self.store, self.store.corrections(self.source_id))
        self._stored, self._n = None, 0
        if self._structure_feed is not None:
            self._structure_feed.reset()
        if self.minimap is not None and hasattr(self.minimap[0], "reset"):
            self.minimap[0].reset()  # relearned from the stored fills (Codex late r2 #1)
        self._last_trusted_v = self._last_in_game_v = None
        rows = self.store.conn.execute(
            "SELECT payload FROM observations WHERE source_id=? ORDER BY video_time_ms",
            (self.source_id,),
        ).fetchall()
        last = None
        self._rebuilding = True
        try:
            self.store.clear_derived(self.source_id)
            for r in rows:
                obs = observation_from_dict(json.loads(r["payload"]))
                self._advance(obs, persist_obs=False, publish=False)
                self._n += 1  # keeps the static-field schedule of an uninterrupted run
                last = obs.video_time_s
            self._continuing_finished = False
            if continuing:
                self._continuing_finished = self.store.finished(self.source_id)
            elif self.store.finished(self.source_id):
                # A recording that had ended is settled again; an interrupted one is left
                # waiting, so it can go on (Codex week-52 r3 #7).
                self.finish(publish=False)
        except BaseException:
            self.store.conn.rollback()
            raise
        finally:
            self._rebuilding = False
        if not self._continuing_finished:
            self.store.commit()
        # Else the rebuild stays uncommitted: the stored, settled recording is replaced only
        # once a new frame has been processed; until then a failure or an empty continuation
        # rolls it back (`_restore_finished`, Codex late r2 #3).
        return last

    def _checkpoint_key(self) -> str:
        reader = self.minimap[0] if self.minimap is not None else None
        return checkpoint.fingerprint(
            self.store,
            self.engine.corrections,
            fps=self.fps,
            model=getattr(self.model, "model_version", None),
            minimap=type(reader).__name__ if reader is not None else None,
        )

    def _save_checkpoint(self, obs: HudObservation, snapshot: dict) -> None:
        """Save the state after this frame, in the frame's own transaction. Objects shared
        between the parts (the match) are pickled together, so they stay shared."""
        reader = self.minimap[0] if self.minimap is not None else None
        if self._no_checkpoints or (reader is not None and not hasattr(reader, "learned")):
            return  # state that cannot be saved: a resume replays the session
        state = {
            "engine": self.engine,
            "n": self._n + 1,  # the frame counts once it is stored
            "stored": self._stored,
            "last_snapshot": snapshot,
            "last_trusted_v": self._last_trusted_v,
            "last_in_game_v": self._last_in_game_v,
            "feed": self._structure_feed.state() if self._structure_feed is not None else None,
            "learned": reader.learned() if reader is not None else None,
        }
        try:
            if self._state_key is None:
                self._state_key = self._checkpoint_key()
            blob = checkpoint.dumps(state, self.store)
        except Exception as exc:  # a shortcut must not stop a live run
            self._no_checkpoints = True
            self.store.drop_checkpoint(self.source_id)
            print(f"state not saved from here on ({type(exc).__name__}: {exc})", flush=True)
            return
        self.store.put_checkpoint(
            self.source_id, round(obs.video_time_s * 1000), self._state_key, blob
        )

    def resume_from_checkpoint(self) -> bool:
        """Continue a live session from its last saved state and the frames stored after it,
        instead of replaying all of it. Every frame was committed together with the rows
        derived from it, so those rows are already right and nothing is written. False, with
        nothing changed that `resume` does not reset, when there is no state saved under the
        same code, registry, corrections and settings, or when the session had ended (its
        settled end must be undone, which a full rebuild does)."""
        self.store.commit()
        if self.store.finished(self.source_id):
            return False
        try:
            found = self.store.checkpoint(self.source_id, self._checkpoint_key())
            if found is None:
                return False
            at_ms, blob = found
            state = checkpoint.loads(blob, self.store)
            self.engine = state["engine"]
            self._n, self._stored = state["n"], state["stored"]
            self.last_snapshot = state["last_snapshot"]
            self._last_trusted_v = state["last_trusted_v"]
            self._last_in_game_v = state["last_in_game_v"]
            if self._structure_feed is not None:
                self._structure_feed.restore(state["feed"])
            if self.minimap is not None:
                self.minimap[0].relearn(state["learned"])
            for r in self.store.conn.execute(
                "SELECT payload FROM observations WHERE source_id=? AND video_time_ms>? "
                "ORDER BY video_time_ms",
                (self.source_id, at_ms),
            ).fetchall():
                self._replay_stored(observation_from_dict(json.loads(r["payload"])))
        except Exception as exc:  # any doubt: the full rebuild is always right
            print(f"saved state not used ({type(exc).__name__}: {exc})", flush=True)
            return False
        if self.engine.match is not None and hasattr(self.bus, "restore"):
            for snapshot in self.store.snapshots_of(self.engine.match.match_key):
                self.bus.restore(snapshot)  # the graph, sent to nobody
        return True

    def rejoin(self, last_v: float) -> None:
        """The next frames come from a stream that may start again with what is stored."""
        live = self.engine.last_live
        m = self.engine.match
        if live is not None and m is not None and m.winner is None:
            self._rejoin = Rejoin(live[0], live[1], last_v, 1.0 / self.fps)
        else:
            self._rejoin = Rejoin(None, last_v, last_v, 1.0 / self.fps)

    def _replay_stored(self, obs: HudObservation) -> None:
        """Advance the state over a frame whose derived rows are stored: `_advance` without
        its writes."""
        tick = self.engine.process(obs)
        self._structures(obs, tick)
        m = tick.match
        if m is not None and (obs.in_game or tick.new_events):
            self._stored = (m, m.match_key)
        self.last_snapshot = {
            **tick.state,
            "wall_time": now_iso(),
            "health": self._health(obs, tick, None),
            "win_probability": None,
        }
        self._n += 1

    def _restore_finished(self, *, publish: bool = False, quiet: bool = False) -> None:
        """Undo an unconfirmed continuation of a finished recording: the database returns to
        the settled recording, and the engine is rebuilt and settled from it. With
        `publish`, its final state is published again (Codex late r3 #3). A rejected frame
        was never published (Codex late r5 #3). With `quiet`, the caller is already raising
        the error that matters: a failure here, of the rebuild's commit or of the publish, is
        rolled back and ignored rather than raised over it (Codex late r5 #4)."""
        self._continuing_finished = False
        self._held_debug = None
        self.last_snapshot = self._settled_snapshot
        try:
            self.store.conn.rollback()
            self.resume()
        except Exception:
            if not quiet:
                raise
            with contextlib.suppress(Exception):
                self.store.conn.rollback()
            self.last_snapshot = self._settled_snapshot
            return
        if publish and self.bus is not None and self.last_snapshot is not None:
            try:
                self.bus.publish(self.last_snapshot)
            except Exception:
                if not quiet:
                    raise

    # --- one frame ------------------------------------------------------------------------

    def process_frame(self, frame: Frame) -> dict:
        started = time.perf_counter()
        static = self._n % self.static_every == 0 or self.engine.wants_identity(frame.video_time_s)
        obs = read_hud(
            frame.image,
            frame.video_time_s,
            self.layout,
            self.reader,
            read_static=static,
            dead_model=self.dead_model,
        )
        if self._rejoin is not None:
            at = self._rejoin.place(
                obs.video_time_s, obs.in_game, obs.clock.value if obs.clock else None
            )
            self._left_out = at is None
            if at is None:
                return self._wait_for_new_seconds()
            obs.video_time_s = at
        if self.bus is not None:
            self.bus.slow_read = not obs.in_game
        try:
            self._read_more(frame, obs)
            snapshot = self._advance(
                obs, persist_obs=True, publish=True, started=started, captured=frame.captured
            )
        finally:  # only once the new state is out: the launcher sees one or the other
            if self.bus is not None:
                self.bus.slow_read = False
        self._n += 1
        if self._n % 2 == 0:
            if self._continuing_finished:
                self._held_debug = (frame.image, snapshot)
            else:
                self._debug_jpeg = self._annotate(frame.image, snapshot)
        return snapshot

    def _read_more(self, frame: Frame, obs: HudObservation) -> None:
        """What is on the frame besides the HUD numbers."""
        for hook in self.extra_readers:
            hook(frame.image, self.layout, obs)
        if obs.in_game and self.minimap is not None:
            reader = self.minimap[0]
            mm = crop(frame.image, self.layout.minimap)
            if reader.is_minimap_visible(mm):
                obs.structures = [dataclasses.asdict(s) for s in reader.read(mm)]
                obs.minimap_fills = getattr(reader, "last_fills", None)
        if (
            not obs.in_game
            and self.postgame is not None
            and self.engine.match is not None
            and self.engine.match.winner is None
            and self._n % self.postgame_every == 0
        ):
            obs.postgame = self.postgame.read(frame.image)

    def _wait_for_new_seconds(self) -> dict:
        """A resumed stream still shows what is stored: nothing is written, and the service
        hears that the analyzer is at work, without a probability."""
        state = dict(self.last_snapshot or {})
        if state and self.bus is not None and not self._continuing_finished:
            health = {**(state.get("health") or {}), "status": "idle"}
            health["reason"] = "the stream shows seconds already seen"
            state |= {"wall_time": now_iso(), "health": health, "win_probability": None}
            self.bus.publish(state)
        return state

    def _release_held(self) -> None:
        """The continuation's first frame is committed: show what was held back."""
        held, self._held_debug = self._held_debug, None
        if held is not None:
            self._debug_jpeg = self._annotate(*held)
        if self.bus is not None and self.last_snapshot is not None:
            self.bus.publish(self.last_snapshot)

    def _advance(
        self,
        obs: HudObservation,
        *,
        persist_obs: bool,
        publish: bool,
        started: float | None = None,
        captured: tuple[float, float] | None = None,
    ) -> dict:
        # A new frame's rows are kept all together or not at all: a resume from a saved state
        # relies on it, and an interrupted run commits what it has (Claude r1 #2).
        with self.store.whole_frame() if persist_obs else contextlib.nullcontext():
            snapshot = self._write_frame(obs, persist_obs, started, captured)
        # No periodic commit while a finished recording's continuation is unconfirmed: the
        # first new frame commits it explicitly (Codex late r3 #2).
        if (
            self._n % self.commit_every == 0
            and not self._rebuilding
            and not self._continuing_finished
        ):
            self.store.commit()
        self.last_snapshot = snapshot
        if publish and self.bus is not None and not self._continuing_finished:
            self.bus.publish(snapshot)
        elif self._rebuilding and hasattr(self.bus, "restore"):
            self.bus.restore(snapshot)  # the graph of a resumed session, sent to nobody
        return snapshot

    def _write_frame(
        self,
        obs: HudObservation,
        persist_obs: bool,
        started: float | None,
        captured: tuple[float, float] | None,
    ) -> dict:
        """Advance the engine by one frame and write its rows, uncommitted; the snapshot."""
        tick = self.engine.process(obs)
        self._structures(obs, tick)
        m = tick.match
        if not persist_obs:
            # A rebuild: the raw reading stays, what was concluded about it is rewritten.
            self.store.update_observation_meta(
                self.source_id,
                round(obs.video_time_s * 1000),
                self._frame_key(obs, tick),
                tick.clock.status,
                tick.clock.game_time_s,
            )
        else:
            self.store.put_observation(
                {
                    "source_id": self.source_id,
                    "video_time_ms": round(obs.video_time_s * 1000),
                    "run_id": self.run_id,
                    "processed_at": now_iso(),
                    "match_key": self._frame_key(obs, tick),
                    "in_game": int(obs.in_game),
                    "clock_status": tick.clock.status,
                    "game_time_s": tick.clock.game_time_s,
                    "payload": json.dumps(dataclasses.asdict(obs)),
                }
            )
            if self.keep_capture_clock:
                self.store.put_capture_clock(
                    self.source_id, obs.video_time_s, *(captured or capture_clock())
                )
        snapshot = dict(tick.state)
        prediction = None
        if m is not None and (obs.in_game or tick.new_events):
            self._persist_match(m)
            for e in tick.new_events:
                self.store.put_event(_event_row(e, self.run_id))
                if e.type == "match_end" and e.status == "confirmed" and m.match_id is not None:
                    self.store.put_outcome(m.match_id, e.side, m.final_game_time_s, "broadcast")
        if m is not None and tick.phase == "in_game" and tick.features is not None and self.model:
            pred = self._predict(tick.features, m, tick.clock.game_time_s)
            prediction = {
                "amber": round(pred.p_amber, 4),
                "sapphire": round(pred.p_sapphire, 4),
                "tier": pred.tier,
                "model_version": pred.model_version,
                "missing": list(pred.missing),
            }
            # Only when the kill count is incomplete and the model has a variant for that:
            # its name says which inputs gave the probability (docs/reports/kill-gap.md).
            if getattr(pred, "variant", None) is not None:
                prediction["variant"] = pred.variant
            self.store.put_prediction(
                m.match_key,
                round(obs.video_time_s * 1000),
                pred.model_version,
                pred.tier,
                pred.p_amber,
            )
            self._predict_in_background(tick.features, m, pred, round(obs.video_time_s * 1000))
        health = self._health(obs, tick, started)
        snapshot["wall_time"] = now_iso()
        snapshot["health"] = health
        snapshot["win_probability"] = prediction if health["status"] == "live" else None
        if m is not None and obs.in_game and tick.features is not None:
            self.store.put_snapshot(
                m.match_key,
                round(obs.video_time_s * 1000),
                self.run_id,
                tick.clock.game_time_s,
                snapshot,
                tick.features,
            )
        if (
            self.keep_capture_clock
            and persist_obs
            and self._n % CHECKPOINT_EVERY == CHECKPOINT_EVERY - 1
            and not self._continuing_finished
        ):
            self._save_checkpoint(obs, snapshot)
        return snapshot

    def _frame_key(self, obs: HudObservation, tick: Tick) -> str | None:
        """The match a stored frame belongs to: none for a replay, and none while the engine
        holds frames back because the ID on screen may be another game's."""
        m = tick.match
        if m is None or not obs.in_game or tick.phase == "replay" or self.engine.held:
            return None
        return m.match_key

    def _predict(self, features: dict, m, game_time_s: int | None = None):
        """Contract 6.1: models that take pre-game context get it from what the broadcast
        showed; older models get features only.

        Team ratings are computed from results before `match_start_utc`, so a wrong cutoff
        leaks later results, the game's own included (Codex extras r1 #1). The cutoff is the
        archived start time of the identified match. For a live capture (device or `--live`)
        of a match not archived yet, the kickoff is estimated once as the wall time minus the
        game clock at the first prediction and stored in the database, so a rebuild reuses it
        instead of taking a later wall time (Codex extras r2 #1). A rebuild that finds no
        stored kickoff, and any recording not identified or not archived, gets no cutoff and
        no team, so no rating is used. The model counts a result only once its game has
        ended before the cutoff (ml/context.py)."""
        import inspect

        self._pregame = {}
        if "context" not in inspect.signature(self.model.predict).parameters:
            return self.model.predict(features)
        context = self.engine.context()
        start = _archived_start(m.match_id)
        if start is None and self.live_capture:
            start = self._live_kickoff(m, game_time_s)
        if start is None:
            context.pop("amber_team", None)
            context.pop("sapphire_team", None)
        else:
            context["match_start_utc"] = start
        self._pregame = context
        return self.model.predict(features, context=context)

    def _predict_in_background(self, features: dict, m, pred, video_time_ms: int) -> None:
        """Store the background model's probability for a frame the live model predicted
        (docs/reports/team-strength.md, section 5). It is in no snapshot and never published.
        Nothing without both teams and a kickoff, nor when a kills-unknown model gave the live
        number: there is no such model with ratings. A failure turns it off, nothing else; one
        that ended the frame's transaction (a full disk) is the frame's failure (Claude r6 #7)."""
        if self.shadow is None or getattr(pred, "variant", None) is not None:
            return
        writing = self.store.conn.in_transaction
        try:
            c = self._pregame
            teams = (c.get("amber_team"), c.get("sapphire_team"))
            if m.match_id is None or not all(teams) or "match_start_utc" not in c:
                return
            key = (m.match_id, *teams, int(c["match_start_utc"]))
            if self._shadow_gap is None or self._shadow_gap[0] != key:
                conn = self.store.conn
                start = min(key[3], first_kickoffs(conn).get(m.match_id, key[3]))
                gap = self.shadow.gap(*key[:3], start, results_of_evening(conn))
                self._shadow_gap = (key, gap)
            p = self.shadow.predict(features, pred.tier, self._shadow_gap[1])
            if p is not None:
                self.store.put_prediction(
                    m.match_key, video_time_ms, self.shadow.model_version, pred.tier, p
                )
        except Exception as exc:
            self.shadow = None
            if writing and not self.store.conn.in_transaction:
                raise
            print(f"team strength in the background: off ({type(exc).__name__}: {exc})", flush=True)

    def _live_kickoff(self, m, game_time_s: int | None) -> int | None:
        """Only for a match identified by its on-screen ID and not in the archive (Codex
        extras r3 #3, r2 #1). A provisional match gets nothing: its key changes when the ID
        is read. A match the archive does not hold cannot be in the model's result history,
        so a delayed capture cannot leak its own result; an archived match always uses its
        archived start instead. Results of other games that ended during a broadcast delay
        can still enter the rating (docs/project/decisions.md D30)."""
        if m.match_id is None:
            return None
        key = f"kickoff_utc:{self.source_id}:{m.match_id}"
        row = self.store.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        if row is not None:
            return int(row[0])
        if self._rebuilding or game_time_s is None:
            return None
        kickoff = int(time.time()) - int(game_time_s)
        self.store.conn.execute("INSERT OR IGNORE INTO meta VALUES (?, ?)", (key, str(kickoff)))
        return kickoff

    def _structures(self, obs: HudObservation, tick: Tick) -> None:
        """Feed minimap readings to the structure tracker and record destructions."""
        if self._structure_feed is not None:
            reader = self.minimap[0] if self.minimap is not None else None
            self._structure_feed.apply(self.engine, obs, tick, reader)

    def _persist_match(self, m) -> None:
        if self._stored is not None and self._stored[0] is m and self._stored[1] != m.match_key:
            self.store.rename_match(self._stored[1], m.match_key, m.match_id)
        self._stored = (m, m.match_key)
        self.store.put_match(
            {
                "match_key": m.match_key,
                "source_id": m.source_id,
                "match_id": m.match_id,
                "series_id": m.series_id,
                "game_number": m.game_number,
                "amber_team_id": m.team_ids["amber"],
                "sapphire_team_id": m.team_ids["sapphire"],
                "amber_name": m.names["amber"],
                "sapphire_name": m.names["sapphire"],
                "amber_screen": m.amber_screen,
                "side_status": m.side_status,
                "side_evidence": m.side_evidence,
                "first_video_time_s": m.first_video_time_s,
                "last_video_time_s": m.last_video_time_s,
            }
        )

    def _health(self, obs: HudObservation, tick: Tick, started: float | None) -> dict:
        v = obs.video_time_s
        if obs.in_game:
            self._last_in_game_v = v
        if tick.clock.game_time_s is not None:
            self._last_trusted_v = v
        status, reason = "live", None
        if not obs.in_game:
            status, reason = "idle", "no game HUD on screen"
        elif tick.phase == "replay":
            status, reason = "idle", "replay on screen"
        elif tick.phase == "post_game":
            # The result is in; a HUD of the game coming back is not live play (Codex late
            # r6 #5).
            status, reason = "idle", "result in"
        elif tick.clock.game_time_s is None:
            if self._last_trusted_v is None:
                status, reason = "unreliable", f"game clock not confirmed ({tick.clock.status})"
            elif v - self._last_trusted_v > STALE_AFTER_S:
                status, reason = "stale", f"no trusted game clock ({tick.clock.status})"
            else:
                status, reason = "live", "clock reading pending"
        elif tick.match is not None and tick.match.side_status == "conflict":
            status, reason = "unreliable", "team names and registry disagree on sides"
        # Seconds of video since the last frame whose clock was trusted.
        stale_s = v - self._last_trusted_v if self._last_trusted_v is not None else 0.0
        if started is not None:
            self._latency.append((time.perf_counter() - started) * 1000)
        lat = float(np.median(self._latency)) if self._latency else None
        return {
            "status": status,
            "reason": reason,
            "stale_s": round(stale_s, 1),
            "fps": self.fps,
            "latency_ms": round(lat, 1) if lat is not None else None,
        }

    # --- debug frame ----------------------------------------------------------------------

    def _annotate(self, image: np.ndarray, snapshot: dict) -> bytes:
        """A half-size copy of the frame with the read regions and the state drawn on it."""
        img = image.copy()
        boxes = [
            self.layout.clock,
            self.layout.match_id,
            self.layout.minimap,
            *self.layout.team_souls.values(),
            *self.layout.team_name.values(),
        ]
        for x0, y0, x1, y1 in boxes:
            cv2.rectangle(img, (x0, y0), (x1, y1), (0, 255, 0), 1)
        for s in ("left", "right"):
            for i in range(6):
                x0, y0, x1, y1 = self.layout.portrait_box(s, i)
                cv2.rectangle(img, (x0, y0), (x1, y1), (255, 200, 0), 1)
        wp = snapshot.get("win_probability")
        lines = [
            f"{snapshot['health']['status']}  phase={snapshot['phase']}  "
            f"t={snapshot.get('game_time_s')}  match={snapshot.get('match_id')}"
        ]
        for f in FACTIONS:
            side = (snapshot.get("sides") or {}).get(f)
            if side:
                p = f"{wp[f]:.2f}" if wp else "-"
                lines.append(
                    f"{f}: {side['team_name']} souls={side['souls']} "
                    f"kills={side['kills']} alive={side['alive']} p={p}"
                )
        for k, text in enumerate(lines):
            cv2.putText(img, text, (20, 260 + 34 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 5)
            cv2.putText(
                img, text, (20, 260 + 34 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2
            )
        img = cv2.resize(img, (960, 540))
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
        return buf.tobytes() if ok else b""

    def debug_frame(self) -> bytes | None:
        return self._debug_jpeg

    # --- loops ----------------------------------------------------------------------------

    def run(
        self,
        source,
        *,
        realtime: bool = False,
        max_frames: int | None = None,
        ends_recording: bool = True,
        backlog=None,
    ) -> int:
        """Process a source to its end. With `realtime`, only the newest frame is kept.
        `ends_recording`: the source's end is the recording's end; False for a bounded
        segment (`--duration`), which may be continued (Codex week-52 r4 F). `backlog`:
        frames captured before this call, all processed first and in order."""
        n = 0
        try:
            # Inside the recovery block: building the iterator can fail too (Codex late r3 #2).
            frames = _latest_only(source) if realtime else iter(source)
            if backlog is not None:
                frames = itertools.chain(backlog, frames)  # the source is read only after it
            for frame in frames:
                if self._continuing_finished:
                    # The recording goes on: unmark it, in the same transaction as the
                    # rebuild, and commit only once this first new frame is processed.
                    self.process_frame(frame)  # its publication is held back
                    if self._left_out:
                        continue  # not a new frame: the recording has not gone on yet
                    self.store.clear_finished(self.source_id)
                    self.store.commit()
                    self._continuing_finished = False
                    self._release_held()
                else:
                    self.process_frame(frame)
                n += 1
                if max_frames is not None and n >= max_frames:
                    break
            else:
                if self._continuing_finished:
                    self._restore_finished(publish=True)  # continued with nothing new
                elif ends_recording:
                    self.finish()  # the recording ended
        except BaseException:
            if self._continuing_finished:
                # Failed before any new frame was accepted; nothing of it was published.
                self._restore_finished(quiet=True)
            # Keep what was processed, but a commit that fails too must not replace the
            # error that stopped the run (Codex late r5 #4). Its transaction is left open,
            # not rolled back: those frames were published, and the caller's commit can
            # still keep them (Codex late r6 #6). A rejected continuation was already rolled
            # back above.
            with contextlib.suppress(Exception):
                self.store.commit()
            raise
        self.store.commit()
        return n

    def finish(self, *, publish: bool = True) -> None:
        """The recording has ended: store the deaths the engine decides only now, those still
        waiting for a kill line (Codex week-52 r2 E), and refresh the published state with
        them (Codex week-52 r3 #7). Stored snapshots and predictions of earlier frames stay
        as they were. The source is marked finished, so `resume` settles it again."""
        tick = self.engine.finish_tick()
        if tick is None:
            return
        if tick.match is not None:
            self._persist_match(tick.match)
        for e in tick.new_events:
            self.store.put_event(_event_row(e, self.run_id))
        if not self._rebuilding:
            self.store.mark_finished(self.source_id, tick.video_time_s)
        snapshot = dict(tick.state)
        snapshot["wall_time"] = now_iso()
        last = (self.last_snapshot or {}).get("health") or {}
        snapshot["health"] = {
            **last,
            "status": "idle",
            "reason": "recording ended",
        }
        snapshot["win_probability"] = None
        self.last_snapshot = snapshot
        if publish and self.bus is not None:
            self.bus.publish(snapshot)


def _latest_only(source):
    """Yield frames from `source`, dropping any that arrive while the consumer is busy."""
    q: queue.Queue = queue.Queue(maxsize=1)
    done = object()
    stop = threading.Event()
    failure: list[BaseException] = []

    def pump() -> None:
        try:
            for frame in source:
                if stop.is_set():
                    break
                try:
                    q.put_nowait(frame)
                except queue.Full:
                    with contextlib.suppress(queue.Empty):
                        q.get_nowait()  # drop the stale frame, keep the newest
                    with contextlib.suppress(queue.Full):
                        q.put_nowait(frame)
        except Exception as exc:  # handed to the consumer: a lost device is not a clean end
            failure.append(exc)
        finally:
            while not stop.is_set():
                try:
                    q.put(done, timeout=0.2)
                    break
                except queue.Full:
                    continue

    worker = threading.Thread(target=pump, daemon=True)
    worker.start()
    try:
        while True:
            try:
                item = q.get(timeout=0.5)  # on Windows a wait without an end ignores Ctrl-C
            except queue.Empty:
                continue
            if item is done:
                if failure:
                    raise failure[0]
                return
            yield item
    finally:
        # The consumer is done (or left early). A producer blocked in a read does not see
        # the flag, so the source itself is told to stop, which ends that read.
        stop.set()
        cancel = getattr(source, "cancel", None) or getattr(source, "close", None)
        if cancel is not None and worker.is_alive():
            cancel()
        worker.join(timeout=3.0)
