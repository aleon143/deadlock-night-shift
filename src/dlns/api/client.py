"""HTTP client for ``GET /v1/matches/{match_id}/metadata`` (plan §4 and §10).

Every expected API condition comes back as a typed :data:`FetchResult` instead of an
exception, so one missing match never stops a batch:

* :class:`Served`: the raw JSON bytes, archived as-is before anything parses them;
* :class:`NotFound`: HTTP 404, the API does not hold the match (yet);
* :class:`TransientFailure`: connection errors, timeouts, 429 or 5xx that outlasted the retries;
* :class:`PermanentError`: any other answer, which retrying would not change.

``disable_steam=true`` is always sent: a match missing from the API's storage then fails fast
with a 404 instead of spending the 2 requests per hour Steam fallback budget.
Requests, including retries, share one rate limit; the clock and sleep are injectable so
tests run instantly and deterministically.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from types import TracebackType

import httpx

API_BASE_URL = "https://api.deadlock-api.com"
USER_AGENT = "dlns-ingest/0.1"
"""Identifies the tool, not a person: no names or contact details go into requests."""

DEFAULT_TIMEOUT = httpx.Timeout(connect=10.0, read=60.0, write=10.0, pool=10.0)
"""Bounded timeouts; the read allows for full payloads of about 1.5 MB."""

MAX_REQUESTS_PER_SECOND = 5.0
"""Well under the documented 100 requests per 10 s from storage (plan §10: ≤ 5 req/s)."""

TRANSIENT_STATUSES = frozenset({429, 500, 502, 503, 504})

Clock = Callable[[], float]
Sleep = Callable[[float], None]


@dataclass(frozen=True, slots=True)
class Served:
    """The API returned the match; ``payload`` is the response body, untouched."""

    match_id: int
    payload: bytes


@dataclass(frozen=True, slots=True)
class NotFound:
    """HTTP 404: the API does not hold the match (with Steam disabled, it will not look)."""

    match_id: int
    detail: str


@dataclass(frozen=True, slots=True)
class TransientFailure:
    """A failure worth retrying later; ``attempts`` requests were made before giving up."""

    match_id: int
    error: str
    attempts: int


@dataclass(frozen=True, slots=True)
class PermanentError:
    """An answer retrying would not change (for example HTTP 400)."""

    match_id: int
    error: str


FetchResult = Served | NotFound | TransientFailure | PermanentError


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """How long to keep trying a transient failure within one run.

    ``max_attempts`` counts every request for one match, the first included. Without a
    ``Retry-After`` header the wait doubles from ``backoff_s``. A ``Retry-After`` longer than
    ``max_wait_s`` ends the retries at once: the weekly retry is the better place to wait.
    """

    max_attempts: int = 4
    backoff_s: float = 1.0
    max_wait_s: float = 60.0

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")

    def backoff(self, retry: int) -> float:
        """Wait before retry number ``retry`` (1-based) when the server gave no hint."""
        return min(self.backoff_s * 2.0 ** (retry - 1), self.max_wait_s)


class RateLimiter:
    """Spaces request starts at least ``1 / max_per_second`` apart."""

    def __init__(self, max_per_second: float, clock: Clock, sleep: Sleep) -> None:
        if max_per_second <= 0:
            raise ValueError("max_per_second must be positive")
        self._interval = 1.0 / max_per_second
        self._clock = clock
        self._sleep = sleep
        self._next_start: float | None = None

    def wait(self) -> None:
        """Block until the next request may start, then reserve that slot."""
        now = self._clock()
        if self._next_start is not None and now < self._next_start:
            self._sleep(self._next_start - now)
            now = self._next_start
        self._next_start = now + self._interval


class MatchClient:
    """Fetches match metadata payloads politely: rate limited, bounded, never raising.

    ``transport`` replaces the network (``httpx.MockTransport`` in tests); ``clock`` and
    ``sleep`` drive both the rate limit and the retry waits. Use as a context manager, or call
    :meth:`close`.
    """

    def __init__(
        self,
        *,
        transport: httpx.BaseTransport | None = None,
        base_url: str = API_BASE_URL,
        max_per_second: float = MAX_REQUESTS_PER_SECOND,
        retry: RetryPolicy | None = None,
        clock: Clock = time.monotonic,
        sleep: Sleep = time.sleep,
    ) -> None:
        self._http = httpx.Client(
            base_url=base_url,
            transport=transport,
            timeout=DEFAULT_TIMEOUT,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        self._limiter = RateLimiter(max_per_second, clock, sleep)
        self._retry = retry or RetryPolicy()
        self._sleep = sleep

    def __enter__(self) -> MatchClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Release the connection pool."""
        self._http.close()

    def fetch_metadata(self, match_id: int) -> FetchResult:
        """Fetch one match's full metadata, retrying transient failures within the policy."""
        policy = self._retry
        for attempt in range(1, policy.max_attempts + 1):
            self._limiter.wait()
            try:
                response = self._http.get(
                    f"/v1/matches/{match_id}/metadata", params={"disable_steam": "true"}
                )
            except httpx.TransportError as exc:
                error = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
                wait = policy.backoff(attempt)
            except httpx.HTTPError as exc:
                return PermanentError(match_id, f"{type(exc).__name__}: {exc}")
            else:
                if response.status_code == httpx.codes.OK:
                    return Served(match_id, response.content)
                if response.status_code == httpx.codes.NOT_FOUND:
                    return NotFound(match_id, _describe(response))
                if response.status_code not in TRANSIENT_STATUSES:
                    return PermanentError(match_id, _describe(response))
                error = _describe(response)
                hinted = _retry_after(response)
                wait = policy.backoff(attempt) if hinted is None else hinted
            if attempt == policy.max_attempts:
                break
            if wait > policy.max_wait_s:
                return TransientFailure(
                    match_id, f"{error} (server asked to wait {wait:g} s)", attempt
                )
            self._sleep(wait)
        return TransientFailure(match_id, error, policy.max_attempts)


def _retry_after(response: httpx.Response) -> float | None:
    """Seconds from a delta-seconds ``Retry-After`` header; HTTP dates fall back to backoff."""
    value = response.headers.get("Retry-After", "").strip()
    try:
        seconds = float(value)
    except ValueError:
        return None
    return max(seconds, 0.0)


def _describe(response: httpx.Response) -> str:
    """``HTTP 404: <API error message>``, kept short enough for a CSV cell."""
    detail = ""
    try:
        body = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict) and isinstance(body.get("error"), str):
        detail = body["error"]
    return f"HTTP {response.status_code}: {detail}" if detail else f"HTTP {response.status_code}"
