import random

import httpx
import pytest

from dlns_live.acquire.client import USER_AGENT, ApiError, PoliteClient


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self) -> float:
        return self.now


def make_client(handler, **kwargs) -> tuple[PoliteClient, FakeTime]:
    fake = FakeTime()
    client = PoliteClient(
        transport=httpx.MockTransport(handler),
        sleep=fake.sleep,
        clock=fake.clock,
        rng=random.Random(7),
        **kwargs,
    )
    return client, fake


def test_spaces_requests_and_sends_generic_user_agent():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["user-agent"])
        return httpx.Response(200, text="ok")

    client, fake = make_client(handler, min_interval_s=3.0)
    for _ in range(3):
        client.get("/x")
    assert fake.sleeps == [3.0, 3.0]
    assert set(seen) == {USER_AGENT}
    assert "@" not in USER_AGENT


def test_honours_retry_after_then_succeeds():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "45"}, text="slow down")
        return httpx.Response(200, text="ok")

    client, fake = make_client(handler, min_interval_s=0.0)
    assert client.get("/x").text == "ok"
    assert fake.sleeps == [45.0]
    assert client.stats.retries == 1


def test_backoff_grows_with_jitter_and_gives_up():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="busy")

    client, fake = make_client(handler, min_interval_s=0.0, max_retries=4, backoff_base_s=2.0)
    with pytest.raises(ApiError):
        client.get("/x")
    assert len(fake.sleeps) == 4
    for attempt, slept in enumerate(fake.sleeps):
        ceiling = 2.0 * 2**attempt
        assert ceiling / 2 <= slept <= ceiling
    assert len(set(fake.sleeps)) == 4  # jittered, not a fixed schedule


def test_transport_errors_are_retried():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) < 3:
            raise httpx.ConnectError("boom")
        return httpx.Response(200, text="ok")

    client, _ = make_client(handler, min_interval_s=0.0)
    assert client.get("/x").text == "ok"
    assert len(calls) == 3


def test_client_errors_are_not_retried():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(404, json={"error": "No matches found"})

    client, _ = make_client(handler, min_interval_s=0.0)
    with pytest.raises(ApiError) as info:
        client.get("/x")
    assert info.value.status == 404
    assert len(calls) == 1


def test_pauses_when_budget_runs_low():
    def handler(request: httpx.Request) -> httpx.Response:
        headers = {
            "ratelimit-limit": "26000",
            "ratelimit-remaining": "1000",
            "ratelimit-reset": "30",
        }
        return httpx.Response(200, headers=headers, text="ok")

    client, fake = make_client(handler, min_interval_s=0.0)
    client.get("/x")
    assert fake.sleeps == [31.0]


def test_retry_after_still_holds_after_retries_are_exhausted():
    """Review r1 #14: the next call must wait even when this call gave up."""
    times = []
    fake_holder = {}

    def handler(request: httpx.Request) -> httpx.Response:
        times.append(fake_holder["fake"].now)
        if len(times) == 1:
            return httpx.Response(429, headers={"Retry-After": "45"}, text="slow down")
        return httpx.Response(200, text="ok")

    client, fake = make_client(handler, min_interval_s=3.0, max_retries=0)
    fake_holder["fake"] = fake
    with pytest.raises(ApiError):
        client.get("/x")
    assert client.get("/x").text == "ok"
    assert times[1] - times[0] >= 45.0


def test_retry_after_http_date_is_parsed():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            headers = {"Retry-After": "Sat, 19 Dec 2026 10:00:30 GMT"}
            return httpx.Response(503, headers=headers, text="busy")
        return httpx.Response(200, text="ok")

    fake = FakeTime()
    client = PoliteClient(
        transport=httpx.MockTransport(handler),
        min_interval_s=0.0,
        backoff_base_s=0.001,
        sleep=fake.sleep,
        clock=fake.clock,
        wall=lambda: 1797674400.0,  # 2026-12-19 10:00:00 UTC
        rng=random.Random(7),
    )
    assert client.get("/x").text == "ok"
    assert sum(fake.sleeps) == pytest.approx(30.0, abs=0.01)
