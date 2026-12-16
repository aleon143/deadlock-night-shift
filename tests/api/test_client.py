"""The match metadata HTTP client, against ``httpx.MockTransport`` and a fake clock."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from itertools import pairwise
from pathlib import Path

import httpx
import pytest

from dlns.api import parse_match
from dlns.api.client import (
    USER_AGENT,
    Deferred,
    MatchClient,
    NotFound,
    PermanentError,
    RetryPolicy,
    Served,
    TransientFailure,
)

Handler = Callable[[httpx.Request], httpx.Response]


class FakeClock:
    """A monotonic clock that only moves when the code under test sleeps."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class Recorder:
    """Plays back a script of responses and notes when each request arrived."""

    def __init__(self, clock: FakeClock, script: list[httpx.Response | Exception]) -> None:
        self.clock = clock
        self.script: Iterator[httpx.Response | Exception] = iter(script)
        self.requests: list[httpx.Request] = []
        self.times: list[float] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        self.times.append(self.clock.now)
        step = next(self.script)
        if isinstance(step, Exception):
            raise step
        return step


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def make_client(
    clock: FakeClock,
    handler: Handler,
    *,
    retry: RetryPolicy | None = None,
    max_per_second: float = 5.0,
) -> MatchClient:
    return MatchClient(
        transport=httpx.MockTransport(handler),
        max_per_second=max_per_second,
        retry=retry,
        clock=clock,
        sleep=clock.sleep,
    )


def test_served_payload_is_returned_untouched(clock: FakeClock, fixture_dir: Path) -> None:
    body = (fixture_dir / "152324662.json").read_bytes()
    recorder = Recorder(clock, [httpx.Response(200, content=body)])
    with make_client(clock, recorder) as client:
        result = client.fetch_metadata(152324662)
    assert result == Served(152324662, body)
    request = recorder.requests[0]
    assert request.url.path == "/v1/matches/152324662/metadata"
    assert request.url.params["disable_steam"] == "true"
    assert request.url.host == "api.deadlock-api.com"
    assert request.headers["User-Agent"] == USER_AGENT


def test_user_agent_identifies_the_tool_only() -> None:
    assert "@" not in USER_AGENT
    assert USER_AGENT.startswith("dlns-ingest/")


def test_404_is_not_found_without_retry(clock: FakeClock) -> None:
    error = {"status": 404, "error": "Match salts not found in Clickhouse and Steam fallback"}
    recorder = Recorder(clock, [httpx.Response(404, json=error)])
    with make_client(clock, recorder) as client:
        result = client.fetch_metadata(51316473)
    assert isinstance(result, NotFound)
    assert result.detail == f"HTTP 404: {error['error']}"
    assert len(recorder.requests) == 1


def test_client_error_is_permanent_without_retry(clock: FakeClock) -> None:
    recorder = Recorder(clock, [httpx.Response(400, text="bad request")])
    with make_client(clock, recorder) as client:
        result = client.fetch_metadata(1)
    assert result == PermanentError(1, "HTTP 400")
    assert len(recorder.requests) == 1


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_transient_status_is_retried_then_served(clock: FakeClock, status: int) -> None:
    recorder = Recorder(clock, [httpx.Response(status), httpx.Response(200, content=b"{}")])
    with make_client(clock, recorder) as client:
        result = client.fetch_metadata(7)
    assert result == Served(7, b"{}")
    assert len(recorder.requests) == 2


def test_retry_after_is_honoured(clock: FakeClock) -> None:
    script: list[httpx.Response | Exception] = [
        httpx.Response(503, headers={"Retry-After": "7"}),
        httpx.Response(200, content=b"{}"),
    ]
    recorder = Recorder(clock, script)
    with make_client(clock, recorder) as client:
        client.fetch_metadata(7)
    assert recorder.times[1] - recorder.times[0] == pytest.approx(7.0)


def test_backoff_doubles_without_retry_after(clock: FakeClock) -> None:
    script: list[httpx.Response | Exception] = [httpx.Response(500)] * 3 + [
        httpx.Response(200, content=b"{}")
    ]
    recorder = Recorder(clock, script)
    with make_client(clock, recorder, retry=RetryPolicy(max_attempts=4, backoff_s=1.0)) as c:
        assert isinstance(c.fetch_metadata(7), Served)
    gaps = [later - earlier for earlier, later in pairwise(recorder.times)]
    assert gaps == pytest.approx([1.0, 2.0, 4.0])


def test_retries_are_bounded(clock: FakeClock) -> None:
    recorder = Recorder(clock, [httpx.Response(500)] * 10)
    with make_client(clock, recorder, retry=RetryPolicy(max_attempts=3)) as client:
        result = client.fetch_metadata(7)
    assert result == TransientFailure(7, "HTTP 500", 3)
    assert len(recorder.requests) == 3


def ok() -> httpx.Response:
    return httpx.Response(200, content=b"{}")


def limited(seconds: int) -> httpx.Response:
    return httpx.Response(429, headers={"Retry-After": str(seconds)})


def test_long_retry_after_stops_the_run_without_waiting(clock: FakeClock) -> None:
    recorder = Recorder(clock, [limited(3600)] + [ok()] * 3)
    with make_client(clock, recorder, retry=RetryPolicy(max_wait_s=60.0)) as client:
        results = [client.fetch_metadata(match_id) for match_id in (7, 8, 9)]
    assert all(isinstance(result, Deferred) for result in results)
    assert [result.match_id for result in results] == [7, 8, 9]
    assert results[0] == Deferred(
        7, "HTTP 429 with Retry-After 3600 s: over the 60 s limit per wait"
    )
    assert len(recorder.requests) == 1, "nothing is sent during the server's cooldown"
    assert clock.sleeps == []


def test_retry_after_holds_back_the_next_match(clock: FakeClock) -> None:
    recorder = Recorder(clock, [limited(30), ok(), ok()])
    with make_client(clock, recorder) as client:
        assert client.fetch_metadata(7) == Served(7, b"{}")
        assert client.fetch_metadata(8) == Served(8, b"{}")
    assert recorder.times[1] - recorder.times[0] == pytest.approx(30.0)
    assert recorder.times[2] - recorder.times[1] == pytest.approx(0.2)


def test_retry_after_on_the_final_attempt_holds_back_the_next_match(clock: FakeClock) -> None:
    recorder = Recorder(clock, [httpx.Response(500), limited(45), ok()])
    with make_client(clock, recorder, retry=RetryPolicy(max_attempts=2)) as client:
        assert client.fetch_metadata(7) == TransientFailure(7, "HTTP 429", 2)
        assert client.fetch_metadata(8) == Served(8, b"{}")
    assert recorder.times[2] - recorder.times[1] == pytest.approx(45.0)


def test_long_retry_after_on_the_final_attempt_defers_the_next_matches(clock: FakeClock) -> None:
    recorder = Recorder(clock, [limited(120), ok()])
    with make_client(clock, recorder, retry=RetryPolicy(max_attempts=1)) as client:
        first = client.fetch_metadata(7)
        later = [client.fetch_metadata(match_id) for match_id in (8, 9)]
    assert first == TransientFailure(7, "HTTP 429", 1)
    assert later == [
        Deferred(m, "HTTP 429 with Retry-After 120 s: over the 60 s limit per wait") for m in (8, 9)
    ]
    assert len(recorder.requests) == 1


def test_waits_beyond_the_run_budget_defer_the_rest(clock: FakeClock) -> None:
    recorder = Recorder(clock, [limited(40), ok(), limited(40), ok()])
    retry = RetryPolicy(max_wait_s=60.0, run_wait_budget_s=50.0)
    with make_client(clock, recorder, retry=retry) as client:
        assert client.fetch_metadata(7) == Served(7, b"{}")
        result = client.fetch_metadata(8)
        assert isinstance(client.fetch_metadata(9), Deferred)
    assert result == Deferred(
        8, "HTTP 429 with Retry-After 40 s: the run's 50 s wait budget is spent"
    )
    assert [s for s in clock.sleeps if s > 1.0] == [pytest.approx(40.0)], "rate spacing aside"
    assert len(recorder.requests) == 3


def test_connection_errors_are_retried(clock: FakeClock) -> None:
    script: list[httpx.Response | Exception] = [
        httpx.ConnectError("connection refused"),
        httpx.ReadTimeout("timed out"),
        httpx.Response(200, content=b"{}"),
    ]
    with make_client(clock, Recorder(clock, script)) as client:
        assert client.fetch_metadata(7) == Served(7, b"{}")


def test_persistent_connection_error_is_transient_failure(clock: FakeClock) -> None:
    script: list[httpx.Response | Exception] = [httpx.ConnectError("refused")] * 4
    with make_client(clock, Recorder(clock, script)) as client:
        result = client.fetch_metadata(7)
    assert result == TransientFailure(7, "ConnectError: refused", 4)


def test_requests_are_rate_limited(clock: FakeClock) -> None:
    recorder = Recorder(clock, [httpx.Response(200, content=b"{}")] * 10)
    with make_client(clock, recorder, max_per_second=5.0) as client:
        for match_id in range(1, 11):
            client.fetch_metadata(match_id)
    gaps = [later - earlier for earlier, later in pairwise(recorder.times)]
    assert min(gaps) >= 0.2 - 1e-9
    assert recorder.times[-1] - recorder.times[0] == pytest.approx(1.8)


def test_rate_limit_also_spaces_retries(clock: FakeClock) -> None:
    script: list[httpx.Response | Exception] = [
        httpx.Response(503, headers={"Retry-After": "0"}),
        httpx.Response(200, content=b"{}"),
    ]
    recorder = Recorder(clock, script)
    with make_client(clock, recorder, max_per_second=5.0) as client:
        client.fetch_metadata(7)
    assert recorder.times[1] - recorder.times[0] == pytest.approx(0.2)


def test_no_wait_when_requests_are_already_spread_out(clock: FakeClock) -> None:
    recorder = Recorder(clock, [httpx.Response(200, content=b"{}")] * 2)
    with make_client(clock, recorder) as client:
        client.fetch_metadata(1)
        clock.now += 5.0
        client.fetch_metadata(2)
    assert clock.sleeps == []


def test_retry_policy_needs_one_attempt() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        RetryPolicy(max_attempts=0)


def test_retry_policy_refuses_negative_wait_limits() -> None:
    with pytest.raises(ValueError, match="negative"):
        RetryPolicy(run_wait_budget_s=-1.0)


@pytest.mark.network
def test_live_fetch_of_a_known_match() -> None:
    """One real request for Night Shift #06 APAC map 1; deselected in CI."""
    with MatchClient() as client:
        result = client.fetch_metadata(152324662)
    assert isinstance(result, Served)
    match = parse_match(result.payload).match_info
    assert match.match_id == 152324662
    assert len(match.players) == 12
