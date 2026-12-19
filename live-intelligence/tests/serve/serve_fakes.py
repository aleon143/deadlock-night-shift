"""Test doubles for the serve tests. Offline: everything binds to 127.0.0.1 on a free port."""

from __future__ import annotations

import asyncio
import base64
import json
import threading
from typing import Any

from aiohttp import WSMsgType, web

from dlns_live.capture.obsws import auth_string


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def snapshot(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "schema": "dlns-live/state/1",
        "source_id": "synthetic:test",
        "video_time_s": 1500.0,
        "wall_time": "2026-01-01T00:00:00Z",
        "phase": "in_game",
        "match_id": 999000001,
        "game_time_s": 572,
        "sides": {
            "amber": {
                "team_name": "TEST LEFT",
                "team_id": "test-left",
                "screen": "left",
                "souls": 38000,
                "kills": 5,
                "alive": 6,
            },
            "sapphire": {
                "team_name": "TEST RIGHT",
                "team_id": "test-right",
                "screen": "right",
                "souls": 48000,
                "kills": 9,
                "alive": 5,
            },
        },
        "win_probability": {"amber": 0.31, "sapphire": 0.69, "tier": 2, "model_version": "test"},
        "confidence": {"clock": 0.99, "souls": 0.97, "match_id": 1.0},
        "health": {"status": "live", "stale_s": 0.4, "fps": 4.0, "reason": None},
        "recent_events": [
            {
                "event_id": "e1",
                "type": "kill",
                "game_time_s": 561,
                "side": "sapphire",
                "victim_side": "amber",
                "confidence": 0.93,
            }
        ],
    }
    base.update(overrides)
    return base


# ── fake obs-websocket v5 server ─────────────────────────────────────────
FAKE_JPEG = b"\xff\xd8\xff\xe0fake-jpeg-bytes\xff\xd9"
SALT = "lM1GncleQOaCu9lT1yeUZhFYnqhsLLP1G5lAGo3ixaI="
CHALLENGE = "+IxH4CnCiqpX1rM9scsNynZzbOe4KhDeYcTNS3PDaeY="


class FakeObs:
    """Implements Hello/Identify/Identified and three requests of the v5 protocol.

    Runs in its own thread and event loop so that blocking clients can be tested against it.
    """

    def __init__(self, password: str | None = None) -> None:
        self.password = password
        self.identifies: list[dict[str, Any]] = []
        self.requests: list[dict[str, Any]] = []
        self.connections = 0
        self.silent = False  # never answer requests
        self.drop_next_request = False  # close the socket instead of answering once
        self.event_before_response = False  # interleave an op 5 event
        self.port = 0
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop: asyncio.Event | None = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{self.port}"

    async def _handler(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        self.connections += 1
        hello: dict[str, Any] = {"obsWebSocketVersion": "5.5.0", "rpcVersion": 1}
        if self.password is not None:
            hello["authentication"] = {"challenge": CHALLENGE, "salt": SALT}
        await ws.send_json({"op": 0, "d": hello})
        identified = False
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            body = json.loads(msg.data)
            op, data = body.get("op"), body.get("d", {})
            if op == 1:
                self.identifies.append(data)
                if self.password is not None:
                    expected = auth_string(self.password, SALT, CHALLENGE)
                    if data.get("authentication") != expected:
                        await ws.close(code=4009, message=b"Authentication failed.")
                        break
                identified = True
                await ws.send_json({"op": 2, "d": {"negotiatedRpcVersion": 1}})
            elif op == 6:
                if not identified:
                    await ws.close(code=4007)
                    break
                self.requests.append(data)
                if self.silent:
                    continue
                if self.drop_next_request:
                    self.drop_next_request = False
                    await ws.close()
                    break
                if self.event_before_response:
                    event = {"eventType": "SceneListChanged", "eventIntent": 4, "eventData": {}}
                    await ws.send_json({"op": 5, "d": event})
                    stray = {
                        "requestType": "GetVersion",
                        "requestId": "someone-else",
                        "requestStatus": {"result": True, "code": 100},
                    }
                    await ws.send_json({"op": 7, "d": stray})
                await ws.send_json({"op": 7, "d": self._respond(data)})
        return ws

    def _respond(self, data: dict[str, Any]) -> dict[str, Any]:
        kind = data.get("requestType")
        out: dict[str, Any] = {"requestType": kind, "requestId": data.get("requestId")}
        ok = {"result": True, "code": 100}
        if kind == "GetVersion":
            out["requestStatus"] = ok
            out["responseData"] = {
                "obsVersion": "31.0.0",
                "obsWebSocketVersion": "5.5.0",
                "rpcVersion": 1,
                "availableRequests": ["GetVersion", "GetSourceScreenshot"],
                "supportedImageFormats": ["jpg", "png"],
                "platform": "macos",
                "platformDescription": "fake",
            }
        elif kind == "GetCurrentProgramScene":
            out["requestStatus"] = ok
            out["responseData"] = {"sceneName": "Game", "sceneUuid": "uuid-1"}
        elif kind == "GetSourceScreenshot":
            source = (data.get("requestData") or {}).get("sourceName")
            if source != "Deadlock":
                out["requestStatus"] = {
                    "result": False,
                    "code": 600,
                    "comment": f"No source was found by the name of `{source}`.",
                }
            else:
                fmt = data["requestData"]["imageFormat"]
                encoded = base64.b64encode(FAKE_JPEG).decode()
                out["requestStatus"] = ok
                out["responseData"] = {"imageData": f"data:image/{fmt};base64,{encoded}"}
        else:
            out["requestStatus"] = {"result": False, "code": 204, "comment": "unknown request"}
        return out

    async def _main(self) -> None:
        self._stop = asyncio.Event()
        app = web.Application()
        app.router.add_get("/", self._handler)
        runner = web.AppRunner(app, handle_signals=False, shutdown_timeout=0.2)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        self.port = runner.addresses[0][1]
        self._ready.set()
        await self._stop.wait()
        await runner.cleanup()

    def _run(self) -> None:
        self._loop = asyncio.new_event_loop()
        self._loop.run_until_complete(self._main())
        self._loop.close()

    def start(self) -> FakeObs:
        self._thread.start()
        assert self._ready.wait(5), "fake OBS did not start"
        return self

    def stop(self) -> None:
        if self._loop is not None and self._stop is not None:
            self._loop.call_soon_threadsafe(self._stop.set)
        self._thread.join(5)
