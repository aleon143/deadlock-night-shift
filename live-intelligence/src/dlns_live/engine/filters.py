"""Small temporal filters. Each one turns noisy per-frame readings into a value the engine
is willing to state, and keeps a reading that fails the test out of the state."""

from __future__ import annotations

from collections import Counter, deque


class ValueFilter:
    """A slowly changing number (souls). A reading is accepted when it is a plausible step
    from the last accepted value; an implausible one must repeat before it is believed."""

    def __init__(
        self,
        *,
        max_drop: float,
        max_jump: float,
        rate_per_s: float,
        confirm: int = 3,
        agree_tol: float = 1000.0,
    ) -> None:
        self.max_drop = max_drop
        self.max_jump = max_jump
        self.rate_per_s = rate_per_s
        self.confirm = confirm
        self.agree_tol = agree_tol
        self.value: float | None = None
        self.time: float | None = None  # game time of the accepted value
        self._pending: list[float] = []

    def reset(self) -> None:
        self.value, self.time, self._pending = None, None, []

    def _plausible(self, v: float, t: float) -> bool:
        assert self.value is not None and self.time is not None
        dt = max(t - self.time, 0.0)
        return -self.max_drop <= v - self.value <= self.max_jump + self.rate_per_s * dt

    def update(self, v: float | None, t: float, *, allow_repeat: bool = True) -> bool:
        """Offer a reading taken at game time `t`. Returns True if it was accepted. With
        `allow_repeat=False` only a plausible step from the last accepted value counts."""
        if v is None:
            return False
        if self.value is not None and self._plausible(v, t):
            self.value, self.time, self._pending = v, t, []
            return True
        if not allow_repeat:
            return False
        if self._pending and abs(v - self._pending[-1]) > self.agree_tol:
            self._pending = []
        self._pending.append(v)
        need = 2 if self.value is None else self.confirm
        if len(self._pending) >= need:
            self.value, self.time, self._pending = v, t, []
            return True
        return False


class DebouncedFlag:
    """A boolean that turns on after `confirm` consecutive frames and off after
    `confirm_off`. Each reading carries a stamp (any value, e.g. video and game time); a
    change reports the stamp of the first frame of the run that caused it."""

    def __init__(self, confirm: int = 2, confirm_off: int | None = None) -> None:
        self.confirm = confirm
        self.confirm_off = confirm_off if confirm_off is not None else confirm
        self.state: bool | None = None
        self._run_value: bool | None = None
        self._run: list = []  # stamps of the current run of equal readings

    def reset(self) -> None:
        self.state, self._run_value, self._run = None, None, []

    def break_run(self) -> None:
        """Forget the unconfirmed run: frames before and after a break must not combine."""
        self._run_value, self._run = None, []

    def confirmed_now(self, min_run: int) -> bool:
        """The current run agrees with the state and is at least `min_run` frames long: the
        state has just been seen again, not merely carried over."""
        return (
            self.state is not None and self._run_value == self.state and len(self._run) >= min_run
        )

    def update(self, value: bool, stamp) -> tuple[bool, object, bool] | None:
        """Returns (new state, stamp of the first frame of the run, was this the first
        state ever) when the state changes, else None."""
        if value != self._run_value:
            self._run_value, self._run = value, []
        self._run.append(stamp)
        need = self.confirm if value or self.state is None else self.confirm_off
        if value != self.state and len(self._run) >= need:
            first = self.state is None
            self.state = value
            return value, self._run[0], first
        return None


class Voter:
    """Majority vote over the last `window` readings of a categorical value."""

    def __init__(self, window: int = 12) -> None:
        self.votes: deque = deque(maxlen=window)

    def reset(self) -> None:
        self.votes.clear()

    def add(self, value) -> None:
        if value is not None:
            self.votes.append(value)

    def leader(self) -> tuple[object, int, float] | None:
        """(value, votes, share of the window) for the most common value."""
        if not self.votes:
            return None
        value, n = Counter(self.votes).most_common(1)[0]
        return value, n, n / len(self.votes)
