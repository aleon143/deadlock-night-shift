"""obs-websocket v5 client against a fake server (OBS itself is not available here)."""

from __future__ import annotations

import asyncio

import pytest
from serve_fakes import CHALLENGE, FAKE_JPEG, SALT

from dlns_live.capture.obsws import (
    READ_ONLY_REQUESTS,
    ObsAuthError,
    ObsClient,
    ObsError,
    ObsFrameGrabber,
    ObsRequestError,
    auth_string,
    decode_image_data,
)


def test_auth_string_matches_an_independent_computation():
    # Expected value computed with `openssl dgst -sha256 -binary | base64` following the
    # protocol document's four steps, using its example salt and challenge.
    assert (
        auth_string("supersecretpassword", SALT, CHALLENGE)
        == "1Ct943GAT+6YQUUX47Ia/ncufilbe6+oD6lY+5kaCu4="
    )


def test_decode_image_data():
    assert decode_image_data("data:image/jpg;base64,aGVsbG8=") == b"hello"
    assert decode_image_data("aGVsbG8=") == b"hello"
    for bad in ("", "data:image/jpg;base64,***", None):
        with pytest.raises(ObsError):
            decode_image_data(bad)  # type: ignore[arg-type]


def test_allow_list_is_read_only():
    assert (
        frozenset({"GetVersion", "GetSourceScreenshot", "GetCurrentProgramScene"})
        == READ_ONLY_REQUESTS
    )
    assert not [name for name in READ_ONLY_REQUESTS if not name.startswith("Get")]


def test_handshake_without_auth_and_requests(fake_obs):
    server = fake_obs()

    async def scenario():
        client = ObsClient(server.url)
        await client.connect()
        assert client.connected
        assert client.negotiated_rpc_version == 1
        version = await client.get_version()
        assert version["obsWebSocketVersion"] == "5.5.0"
        assert await client.get_current_program_scene() == "Game"
        image = await client.get_source_screenshot("Deadlock", width=1920)
        assert image == FAKE_JPEG
        await client.close()
        assert not client.connected

    asyncio.run(scenario())
    assert server.identifies == [{"rpcVersion": 1, "eventSubscriptions": 0}]
    assert [r["requestType"] for r in server.requests] == [
        "GetVersion",
        "GetCurrentProgramScene",
        "GetSourceScreenshot",
    ]
    shot = server.requests[-1]
    assert shot["requestData"] == {
        "sourceName": "Deadlock",
        "imageFormat": "jpg",
        "imageWidth": 1920,
    }
    assert len({r["requestId"] for r in server.requests}) == 3


def test_handshake_with_password(fake_obs):
    server = fake_obs(password="hunter2-test")

    async def scenario():
        client = ObsClient(server.url, "hunter2-test")
        await client.connect()
        assert (await client.get_version())["rpcVersion"] == 1
        await client.close()

    asyncio.run(scenario())
    assert server.identifies[0]["authentication"] == auth_string("hunter2-test", SALT, CHALLENGE)


def test_wrong_password_raises_auth_error(fake_obs):
    server = fake_obs(password="right")

    async def scenario():
        client = ObsClient(server.url, "wrong")
        with pytest.raises(ObsAuthError, match="4009"):
            await client.connect()
        assert not client.connected

    asyncio.run(scenario())
    assert server.requests == []


def test_missing_password_raises_before_identifying(fake_obs):
    server = fake_obs(password="right")

    async def scenario():
        with pytest.raises(ObsAuthError, match="requires a password"):
            await ObsClient(server.url).connect()

    asyncio.run(scenario())
    assert server.identifies == []


def test_failed_request_raises_with_code_and_comment(fake_obs):
    server = fake_obs()

    async def scenario():
        client = ObsClient(server.url)
        await client.connect()
        with pytest.raises(ObsRequestError) as info:
            await client.get_source_screenshot("Missing")
        assert info.value.code == 600
        assert "Missing" in info.value.comment
        assert client.connected  # a failed request does not cost the connection
        await client.close()

    asyncio.run(scenario())


def test_mutating_requests_are_refused_and_never_sent(fake_obs):
    server = fake_obs()

    async def scenario():
        client = ObsClient(server.url)
        await client.connect()
        for kind in ("SetCurrentProgramScene", "SetInputSettings", "StartStream", "Sleep"):
            with pytest.raises(ObsError, match="read-only"):
                await client.request(kind, {"sceneName": "x"})
        await client.close()

    asyncio.run(scenario())
    assert server.requests == []


def test_events_and_foreign_responses_are_skipped(fake_obs):
    server = fake_obs()
    server.event_before_response = True

    async def scenario():
        client = ObsClient(server.url)
        await client.connect()
        assert await client.get_current_program_scene() == "Game"
        await client.close()

    asyncio.run(scenario())


def test_unanswered_request_times_out_and_drops_the_connection(fake_obs):
    server = fake_obs()
    server.silent = True

    async def scenario():
        client = ObsClient(server.url, timeout_s=0.2)
        await client.connect()
        with pytest.raises(ObsError, match="timed out"):
            await client.get_version()
        assert not client.connected

    asyncio.run(scenario())


def test_argument_validation(fake_obs):
    server = fake_obs()

    async def scenario():
        client = ObsClient(server.url)
        with pytest.raises(ObsError, match="not connected"):
            await client.get_version()
        await client.connect()
        with pytest.raises(ValueError):
            await client.get_source_screenshot("Deadlock", width=5000)
        with pytest.raises(ValueError):
            await client.get_source_screenshot("Deadlock", quality=101)
        await client.close()

    asyncio.run(scenario())
    assert server.requests == []


def test_connection_refused_is_an_obs_error():
    async def scenario():
        with pytest.raises(ObsError, match="cannot connect|timed out"):
            await ObsClient("ws://127.0.0.1:9", timeout_s=1.0).connect()

    asyncio.run(scenario())


def test_blocking_grabber_grabs_and_reconnects(fake_obs):
    server = fake_obs(password="pw")
    with ObsFrameGrabber(server.url, "pw", quality=80, timeout_s=2.0) as obs:
        assert obs.grab("Deadlock") == FAKE_JPEG
        assert obs.current_scene() == "Game"
        assert obs.version()["platform"] == "macos"
        assert server.connections == 1
        assert server.requests[0]["requestData"] == {
            "sourceName": "Deadlock",
            "imageFormat": "jpg",
            "imageWidth": 1920,
            "imageCompressionQuality": 80,
        }

        server.drop_next_request = True  # OBS goes away mid-request
        with pytest.raises(ObsError):
            obs.grab("Deadlock")
        assert obs.grab("Deadlock", width=960) == FAKE_JPEG  # next call reconnects
        assert server.connections == 2
    with pytest.raises(ObsError, match="closed"):
        obs.grab("Deadlock")
