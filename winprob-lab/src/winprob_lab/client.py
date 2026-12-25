"""Copied unchanged (except this note and the User-Agent name) from the live-intelligence research
project, ``src/dlns_live/acquire/client.py`` at commit fd292eed.

A deliberately slow, well-behaved HTTP client for the free community Deadlock API.

No API key is used. Requests are spaced by a fixed minimum interval that sits far inside the
documented limits, ``Retry-After`` is honoured, other transient failures back off exponentially
with jitter, and the ClickHouse budget headers (``ratelimit-remaining`` / ``ratelimit-reset``)
pause the client before the budget is exhausted.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime

import httpx

BASE_URL = "https://api.deadlock-api.com"
USER_AGENT = "winprob-lab/0.1 (python-httpx; non-commercial research)"
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})


class ApiError(RuntimeError):
    """A request failed permanently (non-retryable status or retries exhausted)."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass
class ClientStats:
    requests: int = 0
    retries: int = 0
    slept_s: float = 0.0
    ch_compressed_bytes: int = 0
    statuses: dict[int, int] = field(default_factory=dict)


class PoliteClient:
    """Sequential GET client with client-side rate limiting and retries.

    ``sleep``, ``clock`` and ``rng`` are injectable so tests run instantly and deterministically.
    """

    def __init__(
        self,
        *,
        base_url: str = BASE_URL,
        min_interval_s: float = 3.0,
        max_retries: int = 8,
        backoff_base_s: float = 2.0,
        backoff_cap_s: float = 300.0,
        budget_floor: float = 0.25,
        timeout_s: float = 120.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
        rng: random.Random | None = None,
    ) -> None:
        self._http = httpx.Client(
            base_url=base_url,
            headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"},
            timeout=timeout_s,
            transport=transport,
            follow_redirects=False,
        )
        self.min_interval_s = min_interval_s
        self.max_retries = max_retries
        self.backoff_base_s = backoff_base_s
        self.backoff_cap_s = backoff_cap_s
        self.budget_floor = budget_floor
        self._sleep = sleep
        self._clock = clock
        self._wall = wall
        self._not_before: float | None = None  # client-wide deadline from Retry-After
        self._rng = rng or random.Random()
        self._last_request: float | None = None
        self.stats = ClientStats()

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> PoliteClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- pacing -----------------------------------------------------------------------------

    def _pause(self, seconds: float) -> None:
        if seconds > 0:
            self.stats.slept_s += seconds
            self._sleep(seconds)

    def _throttle(self) -> None:
        if self._last_request is not None:
            self._pause(self.min_interval_s - (self._clock() - self._last_request))
        if self._not_before is not None:
            self._pause(self._not_before - self._clock())
            self._not_before = None
        self._last_request = self._clock()

    def backoff_delay(self, attempt: int) -> float:
        """Exponential backoff with full jitter in the upper half: ``[d/2, d]``."""
        ceiling = min(self.backoff_cap_s, self.backoff_base_s * (2**attempt))
        return ceiling / 2 + self._rng.random() * ceiling / 2

    def retry_after_s(self, response: httpx.Response) -> float | None:
        """Seconds to wait from ``Retry-After``: delta-seconds or an HTTP-date."""
        value = response.headers.get("retry-after")
        if value is None:
            return None
        try:
            return max(0.0, float(value))
        except ValueError:
            pass
        try:
            return max(0.0, parsedate_to_datetime(value).timestamp() - self._wall())
        except (TypeError, ValueError):
            return None

    def _respect_budget(self, response: httpx.Response) -> None:
        """Pause until the budget window resets when less than ``budget_floor`` remains."""
        try:
            limit = float(response.headers["ratelimit-limit"])
            remaining = float(response.headers["ratelimit-remaining"])
            reset = float(response.headers["ratelimit-reset"])
        except (KeyError, ValueError):
            return
        if limit > 0 and remaining / limit < self.budget_floor:
            self._pause(min(reset + 1.0, 3600.0))

    # -- requests ---------------------------------------------------------------------------

    def get(self, path: str, params: dict[str, object] | None = None) -> httpx.Response:
        """GET with retries. Returns the 2xx response; raises :class:`ApiError` otherwise."""
        last_error = "no attempt made"
        for attempt in range(self.max_retries + 1):
            self._throttle()
            self.stats.requests += 1
            try:
                response = self._http.get(path, params=params)
            except httpx.TransportError as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                delay = self.backoff_delay(attempt)
            else:
                status = response.status_code
                self.stats.statuses[status] = self.stats.statuses.get(status, 0) + 1
                if response.is_success:
                    read = response.headers.get("x-ch-read-compressed-bytes", "0")
                    self.stats.ch_compressed_bytes += int(read) if read.isdigit() else 0
                    self._respect_budget(response)
                    return response
                last_error = f"HTTP {status}: {response.text[:200]}"
                if status not in RETRY_STATUS:
                    raise ApiError(f"GET {path} failed: {last_error}", status)
                retry_after = self.retry_after_s(response)
                delay = self.backoff_delay(attempt)
                if retry_after is not None:
                    wait = min(retry_after, 3600.0)
                    delay = max(delay, wait)
                    # Remembered client-wide, so it also holds after the last attempt fails.
                    self._not_before = self._clock() + wait
            if attempt < self.max_retries:
                self.stats.retries += 1
                self._pause(delay)
        raise ApiError(f"GET {path} failed after {self.max_retries + 1} attempts: {last_error}")
