"""Minimal, read-only OBS WebSocket v5 client for grabbing frames from a running OBS.

Protocol reference (obs-websocket 5.x, RPC version 1):
https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md

Handshake: the server sends ``Hello`` (op 0); the client answers ``Identify`` (op 1) with
``rpcVersion`` and, when the Hello carries an ``authentication`` object, the string
``base64(sha256(base64(sha256(password + salt)) + challenge))``; the server answers
``Identified`` (op 2) or closes with code 4009. Requests are op 6, responses op 7.

Safety: only the request types in :data:`READ_ONLY_REQUESTS` can be sent, so this client cannot
change scenes, sources or settings of an existing OBS configuration. It subscribes to no events.

Status: implemented from the protocol document and tested against a fake server only. OBS was
not installed on the development machine, so it is UNTESTED AGAINST A REAL OBS.

    from dlns_live.capture.obsws import ObsFrameGrabber
    with ObsFrameGrabber(password="...") as obs:
        jpeg = obs.grab("Deadlock Capture", width=1920)
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import itertools
import threading
from collections.abc import Coroutine
from typing import Any, TypeVar

import aiohttp

RPC_VERSION = 1
OP_HELLO, OP_IDENTIFY, OP_IDENTIFIED = 0, 1, 2
OP_REQUEST, OP_REQUEST_RESPONSE = 6, 7
CLOSE_AUTHENTICATION_FAILED = 4009
CLOSE_UNSUPPORTED_RPC_VERSION = 4010

READ_ONLY_REQUESTS = frozenset({"GetVersion", "GetSourceScreenshot", "GetCurrentProgramScene"})

DEFAULT_URL = "ws://127.0.0.1:4455"
_MAX_MESSAGE_BYTES = 64 * 1024 * 1024  # a 4096-wide PNG as base64 is far above aiohttp's 4 MiB

T = TypeVar("T")


class ObsError(Exception):
    """Connection, protocol or timeout problem talking to OBS."""


class ObsAuthError(ObsError):
    """OBS requires a password and none, or a wrong one, was given."""


class ObsRequestError(ObsError):
    """OBS answered a request with ``requestStatus.result == false``."""

    def __init__(self, request_type: str, code: int | None, comment: str | None) -> None:
        super().__init__(f"{request_type} failed with code {code}: {comment or 'no comment'}")
        self.request_type = request_type
        self.code = code
        self.comment = comment


def auth_string(password: str, salt: str, challenge: str) -> str:
    """The ``authentication`` value for ``Identify`` (protocol section "Creating an
    authentication string")."""
    secret = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((secret + challenge).encode()).digest()).decode()


def decode_image_data(image_data: str) -> bytes:
    """Decode ``imageData`` (``data:image/jpg;base64,...`` or bare base64) to image bytes."""
    if not isinstance(image_data, str) or not image_data:
        raise ObsError("GetSourceScreenshot returned no imageData")
    payload = image_data.split(",", 1)[1] if image_data.startswith("data:") else image_data
    try:
        return base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ObsError("GetSourceScreenshot returned invalid base64") from exc


class ObsClient:
    """Async client. One request at a time; reconnect by calling :meth:`connect` again."""

    def __init__(
        self, url: str = DEFAULT_URL, password: str | None = None, *, timeout_s: float = 5.0
    ) -> None:
        self.url = url
        self._password = password
        self.timeout_s = timeout_s
        self._session: aiohttp.ClientSession | None = None
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._ids = itertools.count(1)
        self._lock: asyncio.Lock | None = None
        self.negotiated_rpc_version: int | None = None
        self.hello: dict[str, Any] | None = None

    @property
    def connected(self) -> bool:
        return self._ws is not None and not self._ws.closed

    async def connect(self) -> None:
        await self.close()
        try:
            async with asyncio.timeout(self.timeout_s):
                self._session = aiohttp.ClientSession()
                self._ws = await self._session.ws_connect(
                    self.url, max_msg_size=_MAX_MESSAGE_BYTES, heartbeat=None
                )
                hello = await self._receive(OP_HELLO)
                self.hello = hello
                identify: dict[str, Any] = {"rpcVersion": RPC_VERSION, "eventSubscriptions": 0}
                auth = hello.get("authentication")
                if auth:
                    if not self._password:
                        raise ObsAuthError("OBS WebSocket requires a password and none was given")
                    identify["authentication"] = auth_string(
                        self._password, auth["salt"], auth["challenge"]
                    )
                await self._ws.send_json({"op": OP_IDENTIFY, "d": identify})
                identified = await self._receive(OP_IDENTIFIED)
                self.negotiated_rpc_version = identified.get("negotiatedRpcVersion")
        except TimeoutError as exc:
            await self.close()
            raise ObsError(f"timed out connecting to OBS at {self.url}") from exc
        except aiohttp.ClientError as exc:
            await self.close()
            raise ObsError(f"cannot connect to OBS at {self.url}: {exc}") from exc
        except (ObsError, KeyError, TypeError):
            await self.close()
            raise

    async def _receive(self, expected_op: int) -> dict[str, Any]:
        """Next message with ``expected_op``; other ops (events) are skipped."""
        assert self._ws is not None
        while True:
            msg = await self._ws.receive()
            if msg.type == aiohttp.WSMsgType.TEXT:
                try:
                    body = msg.json()
                except ValueError as exc:
                    raise ObsError("OBS sent a message that is not JSON") from exc
                if isinstance(body, dict) and body.get("op") == expected_op:
                    data = body.get("d")
                    return data if isinstance(data, dict) else {}
                continue
            if msg.type in (
                aiohttp.WSMsgType.CLOSE,
                aiohttp.WSMsgType.CLOSING,
                aiohttp.WSMsgType.CLOSED,
            ):
                code = self._ws.close_code
                if code == CLOSE_AUTHENTICATION_FAILED:
                    raise ObsAuthError("OBS rejected the WebSocket password (close code 4009)")
                raise ObsError(f"OBS closed the connection (close code {code})")
            if msg.type == aiohttp.WSMsgType.ERROR:
                raise ObsError(f"WebSocket error: {self._ws.exception()!r}")

    async def request(
        self, request_type: str, request_data: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Send one read-only request and return its ``responseData``."""
        if request_type not in READ_ONLY_REQUESTS:
            raise ObsError(f"{request_type} is not on the read-only allow-list of this client")
        if not self.connected:
            raise ObsError("not connected to OBS")
        assert self._ws is not None
        if self._lock is None:
            self._lock = asyncio.Lock()
        request_id = f"dlns-live-{next(self._ids)}"
        message: dict[str, Any] = {"requestType": request_type, "requestId": request_id}
        if request_data:
            message["requestData"] = request_data
        try:
            async with self._lock, asyncio.timeout(self.timeout_s):
                await self._ws.send_json({"op": OP_REQUEST, "d": message})
                while True:
                    response = await self._receive(OP_REQUEST_RESPONSE)
                    if response.get("requestId") == request_id:
                        break
        except TimeoutError as exc:
            # A late answer would be mistaken for the next request's: drop the connection.
            await self.close()
            raise ObsError(f"{request_type} timed out after {self.timeout_s} s") from exc
        except (aiohttp.ClientError, ConnectionError) as exc:
            await self.close()
            raise ObsError(f"connection to OBS lost during {request_type}: {exc}") from exc
        status = response.get("requestStatus") or {}
        if not status.get("result"):
            raise ObsRequestError(request_type, status.get("code"), status.get("comment"))
        data = response.get("responseData")
        return data if isinstance(data, dict) else {}

    async def get_version(self) -> dict[str, Any]:
        return await self.request("GetVersion")

    async def get_current_program_scene(self) -> str | None:
        data = await self.request("GetCurrentProgramScene")
        return data.get("sceneName") or data.get("currentProgramSceneName")

    async def get_source_screenshot(
        self,
        source_name: str,
        *,
        width: int | None = None,
        height: int | None = None,
        image_format: str = "jpg",
        quality: int = -1,
    ) -> bytes:
        """Screenshot of an input or scene as encoded image bytes.

        ``width``/``height`` are "scale to inner" (aspect ratio kept); OBS accepts 8..4096.
        ``quality``: 0 strongest compression .. 100 uncompressed, -1 OBS default.
        """
        data: dict[str, Any] = {"sourceName": source_name, "imageFormat": image_format}
        for key, value in (("imageWidth", width), ("imageHeight", height)):
            if value is not None:
                if not 8 <= value <= 4096:
                    raise ValueError(f"{key} must be within 8..4096")
                data[key] = int(value)
        if quality != -1:
            if not 0 <= quality <= 100:
                raise ValueError("quality must be within -1..100")
            data["imageCompressionQuality"] = int(quality)
        response = await self.request("GetSourceScreenshot", data)
        return decode_image_data(response.get("imageData", ""))

    async def close(self) -> None:
        ws, session = self._ws, self._session
        self._ws = self._session = None
        self._lock = None
        if ws is not None and not ws.closed:
            await ws.close()
        if session is not None:
            await session.close()


class ObsFrameGrabber:
    """Blocking facade for pipeline threads: owns an event loop in a daemon thread.

    Connects lazily; after a dropped connection (OBS restarted) the failing call raises
    :class:`ObsError` and the next call reconnects.
    Thread-safe; calls are serialized.
    """

    def __init__(
        self,
        url: str = DEFAULT_URL,
        password: str | None = None,
        *,
        image_format: str = "jpg",
        quality: int = -1,
        timeout_s: float = 5.0,
    ) -> None:
        self.image_format = image_format
        self.quality = quality
        self._timeout_s = timeout_s
        self._client = ObsClient(url, password, timeout_s=timeout_s)
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._loop.run_forever, name="dlns-live-obsws", daemon=True
        )
        self._thread.start()
        self._call_lock = threading.Lock()
        self._closed = False

    def _run(self, coro: Coroutine[Any, Any, T]) -> T:
        if self._closed:
            coro.close()
            raise ObsError("grabber is closed")
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        try:
            # Connect + request each have their own timeout inside the client.
            return future.result(self._timeout_s * 3 + 1)
        except TimeoutError as exc:
            future.cancel()
            raise ObsError("OBS call timed out") from exc

    async def _with_connection(self, call: Any) -> Any:
        if not self._client.connected:
            await self._client.connect()
        return await call()

    def _call(self, call: Any) -> Any:
        with self._call_lock:
            return self._run(self._with_connection(call))

    def grab(self, source_name: str, width: int = 1920) -> bytes:
        """Encoded image bytes (JPEG by default) of ``source_name``, scaled to ``width``."""
        return self._call(
            lambda: self._client.get_source_screenshot(
                source_name, width=width, image_format=self.image_format, quality=self.quality
            )
        )

    def version(self) -> dict[str, Any]:
        return self._call(self._client.get_version)

    def current_scene(self) -> str | None:
        return self._call(self._client.get_current_program_scene)

    def close(self) -> None:
        if self._closed:
            return
        with self._call_lock:
            try:
                self._run(self._client.close())
            except ObsError:
                pass
            finally:
                self._closed = True
                self._loop.call_soon_threadsafe(self._loop.stop)
                self._thread.join(2.0)
                if not self._loop.is_running():
                    self._loop.close()

    def __enter__(self) -> ObsFrameGrabber:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
