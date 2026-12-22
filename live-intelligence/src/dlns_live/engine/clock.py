"""Game-clock tracking: decide which clock readings describe the live game.

During live play the game clock advances one second per second of video. Three things break
that: a pause (clock stands still), a replay or highlight (clock jumps back and runs on its
own track), and a misread (one frame disagrees). The tracker keeps the live track, puts a
replay on a separate track without touching the live one, and never lets a single reading
move the clock.

A forward jump cannot happen in live play; it needs a cut in the recording. A digit read wrong
at full confidence can repeat for as long as that digit is on screen (at 720p "5:51" read as
"6:51" on five frames in a row). So a forward track that starts one digit off the live clock is
not accepted as a jump until that digit would have changed on its own (`DIGIT_SLIP_HOLD_S`).
Meanwhile its frames stay pending: they have no clock, and nothing on them is evidence (D48a).
"""

from __future__ import annotations

from dataclasses import dataclass

TOL_S = 1.6  # sampling jitter between video time and a clock that shows whole seconds
CONFIRM_FRAMES = 3  # readings that must agree before a new track is believed
FORWARD_CONFIRM_FRAMES = 5
PAUSE_AFTER_S = 3.0  # clock unchanged for this long counts as a pause
REPLAY_BECOMES_RESET_S = 150.0  # a "replay" this long is a new clock, not a replay
# How long a forward reading one digit off the live clock is held as a misread, by the digit
# that differs: a seconds tens digit stays on screen 10 s, a minutes digit 60 s or more (the
# minutes tens digit is capped at the same limit). A seconds ones digit changes every second,
# so it gets no hold beyond `FORWARD_CONFIRM_FRAMES`.
DIGIT_SLIP_HOLD_S = {1: 15.0, 3: 75.0, 4: 75.0}


def _fmt(clock_s: int) -> str:
    return f"{clock_s // 60}:{clock_s % 60:02d}"


def digit_slip(read: int, live: int) -> int | None:
    """Position from the right (0 seconds ones, 1 seconds tens, 3 minutes ones, ...) of the
    only digit where the clock `read` differs from `live` as both are shown on screen, or None
    when they differ in length or in more than one digit."""
    if read < 0 or live < 0:
        return None
    a, b = _fmt(read), _fmt(live)
    if len(a) != len(b):
        return None
    diff = [i for i, (x, y) in enumerate(zip(a[::-1], b[::-1], strict=True)) if x != y]
    return diff[0] if len(diff) == 1 else None


@dataclass(frozen=True)
class ClockDecision:
    status: str  # live | paused | replay | pending | no_reading
    game_time_s: int | None  # set only for live and paused
    discontinuity: str | None = None  # reset | forward_jump, on the frame it is accepted
    jump_s: float = 0.0


class ClockTracker:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._main: tuple[int, float] | None = None  # (clock, video time) last accepted
        self._frozen_since: float | None = None
        self._cand: tuple[int, float] | None = None  # latest reading on the candidate track
        self._cand_first_v = 0.0
        self._cand_n = 0
        self._replay = False
        self._ret: tuple[int, float] | None = None  # possible return to live during a replay
        self._return_n = 0  # consecutive readings on that return track
        # First reading since the last accepted clock that was one digit off it, and until
        # when the current candidate track may be such a misread.
        self._slip_since: float | None = None
        self._slip_until = float("-inf")

    @property
    def in_replay(self) -> bool:
        return self._replay

    @property
    def candidate_first_v(self) -> float:
        """Video time of the first reading on the latest candidate track: on the frame a
        reset is accepted, where the restarted clock began."""
        return self._cand_first_v

    def on_candidate(self, video_time_s: float, decision: ClockDecision) -> bool:
        """The frame just decided at `video_time_s` was read on the candidate track (pending,
        replay, or the frame that turns it into a reset), not on the live or return track."""
        if decision.discontinuity == "reset":
            return True
        return self._cand is not None and self._cand[1] == video_time_s

    @property
    def last(self) -> tuple[int, float] | None:
        return self._main

    def _continues(self, track: tuple[int, float], c: int, v: float) -> bool:
        """`c` at `v` is where the track would be, running or frozen."""
        tc, tv = track
        return tc - TOL_S <= c <= tc + (v - tv) + TOL_S

    def _runs_on(self, track: tuple[int, float], c: int, v: float) -> bool:
        """`c` at `v` is where the track would be if it kept running (no pause)."""
        tc, tv = track
        return abs(c - (tc + (v - tv))) <= TOL_S

    def _slip_hold(self, c: int, v: float) -> float:
        """How long the forward track starting with `c` at `v` may be a misread of the live
        clock: the longest hold among the clocks the live track would show (running, or
        standing still if it is paused) that differ from `c` in one digit only; 0 if there is
        none. Clocks in between are left out: one of them often fits a real cut by chance."""
        assert self._main is not None
        tc, tv = self._main
        run = tc + (v - tv)
        clocks = set(range(max(tc, round(run - TOL_S)), int(run + TOL_S) + 1))
        if self._frozen_since is not None:
            clocks.add(tc)
        slips = [digit_slip(c, live) for live in clocks if live < c]
        return max((DIGIT_SLIP_HOLD_S.get(p, 0.0) for p in slips if p is not None), default=0.0)

    def _accept(self, c: int, v: float, disc: str | None = None, jump: float = 0.0):
        prev = self._main
        if prev is not None and c == prev[0]:
            if self._frozen_since is None:
                self._frozen_since = prev[1]
        else:
            self._frozen_since = None
        self._main = (c, v)
        self._cand, self._cand_n, self._replay = None, 0, False
        self._ret, self._return_n = None, 0
        self._slip_since, self._slip_until = None, float("-inf")
        paused = self._frozen_since is not None and v - self._frozen_since >= PAUSE_AFTER_S
        return ClockDecision("paused" if paused else "live", c, disc, jump)

    def update(self, video_time_s: float, clock_s: int | None) -> ClockDecision:
        v, c = video_time_s, clock_s
        if c is None:
            return ClockDecision("replay" if self._replay else "no_reading", None)

        on_cand = self._cand is not None and self._continues(self._cand, c, v)
        if self._main is not None:
            if self._replay:
                # Leave a replay when the reading lands exactly where the live clock must be
                # by now, or when two readings in a row fit the live track after breaking
                # from the replay track (the game may have been paused meanwhile; one such
                # reading can be a cut inside a highlight reel). The return track is kept
                # apart from the replay track so the second reading can confirm the first.
                if self._runs_on(self._main, c, v):
                    return self._accept(c, v)
                if self._ret is not None and self._continues(self._ret, c, v):
                    self._return_n += 1
                    self._ret = (c, v)
                    if self._return_n >= 2:
                        return self._accept(c, v)
                    return ClockDecision("replay", None)
                if not on_cand and self._continues(self._main, c, v):
                    self._ret, self._return_n = (c, v), 1
                    return ClockDecision("replay", None)
                self._ret, self._return_n = None, 0
            elif self._continues(self._main, c, v):
                return self._accept(c, v)

        # The reading does not fit the live track: grow or restart the candidate track.
        if on_cand:
            self._cand_n += 1
        else:
            self._cand_n = 1
            self._cand_first_v = v
        self._cand = (c, v)

        if self._main is None:
            if self._cand_n >= CONFIRM_FRAMES:
                return self._accept(c, v)
            return ClockDecision("pending", None)

        main_c, main_v = self._main
        backward = c < main_c - TOL_S
        # A replay stays a replay while its own track continues, even once its clock has
        # caught up with the live one.
        if backward or (self._replay and on_cand):
            if self._cand_n >= CONFIRM_FRAMES:
                self._replay = True
            if self._replay and v - self._cand_first_v >= REPLAY_BECOMES_RESET_S:
                return self._accept(c, v, "reset", c - (main_c + (v - main_v)))
            return ClockDecision("replay" if self._replay else "pending", None)
        if not self._replay:
            if not on_cand:
                hold = self._slip_hold(c, v)
                if hold and self._slip_since is None:
                    self._slip_since = v
                # One limit for everything since the first such reading: a stray reading that
                # restarts the candidate does not extend it.
                self._slip_until = self._slip_since + hold if hold else v
            if v < self._slip_until:
                return ClockDecision("pending", None)
        if self._cand_n >= FORWARD_CONFIRM_FRAMES:
            return self._accept(c, v, "forward_jump", c - (main_c + (v - main_v)))
        return ClockDecision("replay" if self._replay else "pending", None)
