from __future__ import annotations

import asyncio
import json
import urllib.request
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from aiohttp.test_utils import TestClient, TestServer

from dlns_live.serve.app import create_app, start_server_thread
from dlns_live.serve.bus import StateBus


def with_client(
    bus: StateBus, scenario: Callable[[TestClient], Awaitable[None]], **app_kwargs: Any
) -> None:
    async def main() -> None:
        app = create_app(bus, **app_kwargs)
        async with TestClient(TestServer(app)) as client:
            await scenario(client)

    asyncio.run(main())


async def get_json(client: TestClient, path: str) -> dict[str, Any]:
    response = await client.get(path)
    assert response.status == 200, path
    return await response.json()


async def read_event(response: Any, timeout: float = 2.0) -> tuple[str, dict[str, Any]]:
    """Next SSE event as (name, data); skips blocks without data (the `retry:` preamble)."""
    while True:
        name, data = "message", []
        while True:
            raw = await asyncio.wait_for(response.content.readline(), timeout)
            assert raw, "stream ended"
            line = raw.decode().rstrip("\n")
            if line == "":
                break
            field, _, value = line.partition(": ")
            if field == "event":
                name = value
            elif field == "data":
                data.append(value)
        if data:
            return name, json.loads("\n".join(data))


# ── /state and the staleness watchdog ────────────────────────────────────
def test_state_before_any_snapshot_is_idle(clock):
    async def scenario(client):
        state = await get_json(client, "/state")
        assert state["schema"] == "dlns-live/served/1"
        assert state["status"] == "idle"
        assert state["snapshot"] is None
        assert state["age_s"] is None
        assert state["seq"] == 0

    with_client(StateBus(clock=clock), scenario)


def test_staleness_transitions_with_injected_clock(clock, make_snapshot):
    bus = StateBus(clock=clock)

    async def scenario(client):
        bus.publish(make_snapshot())
        clock.advance(1.0)
        state = await get_json(client, "/state")
        assert state["status"] == "live"
        assert state["age_s"] == pytest.approx(1.0)
        assert state["snapshot"]["win_probability"]["amber"] == 0.31

        clock.advance(3.9)  # 4.9 s: still inside the window
        assert (await get_json(client, "/state"))["status"] == "live"

        clock.advance(0.2)  # 5.1 s: stale, and the old probability is withheld
        state = await get_json(client, "/state")
        assert state["status"] == "stale"
        assert "5.1" in state["reason"]
        assert state["snapshot"]["win_probability"] is None
        assert state["snapshot"]["sides"]["amber"]["team_name"] == "TEST LEFT"

        bus.publish(make_snapshot(game_time_s=600))  # the signal returns
        state = await get_json(client, "/state")
        assert state["status"] == "live"
        assert state["snapshot"]["win_probability"]["sapphire"] == 0.69

    with_client(bus, scenario)


def test_stale_after_is_configurable(clock, make_snapshot):
    bus = StateBus(clock=clock)

    async def scenario(client):
        bus.publish(make_snapshot())
        clock.advance(1.5)
        state = await get_json(client, "/state")
        assert state["status"] == "stale"
        assert state["stale_after_s"] == 1.0

    with_client(bus, scenario, stale_after_s=1.0)


@pytest.mark.parametrize(
    ("health", "expected", "reason_part"),
    [
        ({"status": "stale", "reason": "no trusted frame"}, "stale", "no trusted frame"),
        ({"status": "unreliable", "reason": None}, "unreliable", "analyzer reports unreliable"),
        ({"status": "idle", "reason": "no game on screen"}, "idle", "no game on screen"),
        (None, "unreliable", "no health status"),
        ({}, "unreliable", "no health status"),
    ],
)
def test_snapshot_health_is_respected_and_probability_withheld(
    health, expected, reason_part, clock, make_snapshot
):
    bus = StateBus(clock=clock)
    original = make_snapshot(health=health)

    async def scenario(client):
        bus.publish(original)
        state = await get_json(client, "/state")
        assert state["status"] == expected
        assert reason_part in state["reason"]
        assert state["snapshot"]["win_probability"] is None

    with_client(bus, scenario)
    assert original["win_probability"] is not None  # the publisher's object is not mutated


def test_history_endpoint(clock, make_snapshot):
    bus = StateBus(clock=clock)

    async def scenario(client):
        empty = await get_json(client, "/history")
        assert empty == {"schema": "dlns-live/history/1", "match_id": None, "points": []}
        for t, p in [(10, 0.4), (12, 0.45)]:
            bus.publish(
                make_snapshot(game_time_s=t, win_probability={"amber": p, "sapphire": 1 - p})
            )
        history = await get_json(client, "/history")
        assert history["match_id"] == 999000001
        assert history["points"] == [[10.0, 0.4], [12.0, 0.45]]

    with_client(bus, scenario)


def test_health_endpoint(clock, make_snapshot):
    bus = StateBus(clock=clock)

    async def scenario(client):
        bus.publish(make_snapshot())
        health = await get_json(client, "/health")
        assert health["ok"] is True
        assert health["status"] == "live"
        assert health["bus"]["published"] == 1
        assert health["debug_frame"] is False
        assert "snapshot" not in health

    with_client(bus, scenario)


# ── SSE ──────────────────────────────────────────────────────────────────
def test_events_stream_delivers_snapshots_and_heartbeat_staleness(clock, make_snapshot):
    bus = StateBus(clock=clock)

    async def scenario(client):
        response = await client.get("/events")
        assert response.status == 200
        assert response.headers["Content-Type"].startswith("text/event-stream")

        name, data = await read_event(response)  # current state on connect
        assert (name, data["status"], data["snapshot"]) == ("state", "idle", None)

        bus.publish(make_snapshot(game_time_s=700))
        while True:  # heartbeats may come first
            name, data = await read_event(response)
            if name == "state":
                break
        assert data["status"] == "live"
        assert data["seq"] == 1
        assert data["snapshot"]["game_time_s"] == 700

        clock.advance(6.0)  # no new snapshot: the heartbeat must announce the loss
        while True:
            name, data = await read_event(response)
            if name == "heartbeat" and data["status"] == "stale":
                break
        assert "snapshot" not in data
        assert bus.stats()["subscribers"] == 1
        response.close()

    with_client(bus, scenario, heartbeat_s=0.02)


def test_events_stream_coalesces_a_backlog_to_the_newest(clock, make_snapshot):
    bus = StateBus(clock=clock)

    async def scenario(client):
        response = await client.get("/events")
        await read_event(response)
        for t in range(50):  # published in one go, before the handler can run
            bus.publish(make_snapshot(game_time_s=t))
        seen = []
        while not seen or seen[-1] != 49:
            name, data = await read_event(response)
            if name == "state":
                seen.append(data["snapshot"]["game_time_s"])
        assert len(seen) < 50
        response.close()

    with_client(bus, scenario, heartbeat_s=0.5)


# ── pages and debug frame ────────────────────────────────────────────────
def test_overlay_and_debug_pages_are_served(clock):
    async def scenario(client):
        overlay = await client.get("/overlay/")
        assert overlay.status == 200
        assert overlay.headers["Content-Type"].startswith("text/html")
        assert overlay.headers["Cache-Control"] == "no-store"
        assert "overlay.js" in await overlay.text()
        assert ">Experimental<" in await overlay.text()  # shown unless ?experimental=0

        for path in ("/overlay/overlay.js", "/overlay/overlay.css", "/overlay/live-client.js"):
            assert (await client.get(path)).status == 200, path

        debug = await client.get("/debug/")
        assert debug.status == 200
        assert "debug.js" in await debug.text()
        assert (await client.get("/overlay/debug/debug.js")).status == 200

        redirect = await client.get("/overlay?demo=1", allow_redirects=False)
        assert redirect.status == 302
        assert redirect.headers["Location"] == "/overlay/?demo=1"

        assert (await client.get("/")).status == 200
        assert (await client.get("/overlay/../pyproject.toml")).status == 404
        assert (await client.get("/overlay/%2e%2e/pyproject.toml")).status in (403, 404)

    with_client(StateBus(clock=clock), scenario)


def test_api_is_read_only_and_allows_cross_origin_reads(clock):
    async def scenario(client):
        response = await client.get("/state")
        assert response.headers["Access-Control-Allow-Origin"] == "*"
        assert (await client.post("/state", json={})).status == 405

    with_client(StateBus(clock=clock), scenario)


def test_debug_frame_404_without_provider(clock):
    async def scenario(client):
        assert (await client.get("/debug/frame.jpg")).status == 404

    with_client(StateBus(clock=clock), scenario)


def test_debug_frame_from_provider(clock):
    frames: list[bytes | None] = [None]

    async def scenario(client):
        assert (await client.get("/debug/frame.jpg")).status == 404  # provider has nothing yet

        frames[0] = b"\xff\xd8\xff\xe0jpeg"
        response = await client.get("/debug/frame.jpg")
        assert response.status == 200
        assert response.headers["Content-Type"] == "image/jpeg"
        assert await response.read() == frames[0]

        frames[0] = b"\x89PNG\r\n\x1a\npng"
        response = await client.get("/debug/frame.jpg")
        assert response.headers["Content-Type"] == "image/png"
        assert (await get_json(client, "/health"))["debug_frame"] is True

    with_client(StateBus(clock=clock), scenario, debug_frame_provider=lambda: frames[0])


def test_debug_frame_provider_failure_is_contained(clock):
    def broken() -> bytes:
        raise RuntimeError("encoder exploded")

    async def scenario(client):
        assert (await client.get("/debug/frame.jpg")).status == 503
        assert (await client.get("/state")).status == 200

    with_client(StateBus(clock=clock), scenario, debug_frame_provider=broken)


def test_invalid_configuration_rejected():
    with pytest.raises(ValueError):
        create_app(StateBus(), stale_after_s=0)


# ── real socket, background thread ───────────────────────────────────────
def test_server_thread_serves_and_stops(make_snapshot):
    bus = StateBus()
    server = start_server_thread(bus, port=0, heartbeat_s=0.05)
    try:
        assert server.host == "127.0.0.1"
        assert server.port > 0
        bus.publish(make_snapshot())  # from this (non-loop) thread
        with urllib.request.urlopen(f"{server.url}/state", timeout=5) as response:
            state = json.loads(response.read())
        assert state["status"] == "live"
        assert state["snapshot"]["match_id"] == 999000001

        # An open SSE stream must not keep the server from stopping.
        stream = urllib.request.urlopen(f"{server.url}/events", timeout=5)
        assert stream.readline().startswith(b"retry:")
    finally:
        server.stop()
    assert not server.thread.is_alive()
    stream.close()


def test_server_thread_reports_a_busy_port():
    first = start_server_thread(StateBus(), port=0)
    try:
        with pytest.raises(RuntimeError):
            start_server_thread(StateBus(), port=first.port)
    finally:
        first.stop()
