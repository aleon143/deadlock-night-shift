"""aiohttp service: latest state, SSE stream, history, health, overlay and debug pages.

Binds to localhost by default and only ever reads from the bus; there are no mutating endpoints.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aiohttp import web

from dlns_live.serve.bus import HEALTH_STATUSES, BusView, StateBus

SERVED_SCHEMA_ID = "dlns-live/served/1"
HISTORY_SCHEMA_ID = "dlns-live/history/1"

DebugFrameProvider = Callable[[], bytes | None]

_BUS: web.AppKey[StateBus] = web.AppKey("bus", StateBus)
_CONFIG: web.AppKey[_Config] = web.AppKey("config")
_STREAMS: web.AppKey[set[asyncio.Task[Any]]] = web.AppKey("streams")


@dataclass(frozen=True)
class _Config:
    stale_after_s: float
    heartbeat_s: float
    overlay_dir: Path
    debug_frame_provider: DebugFrameProvider | None


def default_overlay_dir() -> Path:
    """`live-intelligence/overlay`, or ``$DLNS_LIVE_OVERLAY_DIR`` when set."""
    env = os.environ.get("DLNS_LIVE_OVERLAY_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[3] / "overlay"


# ── staleness watchdog ───────────────────────────────────────────────────
def served_state(view: BusView, stale_after_s: float) -> dict[str, Any]:
    """The envelope every endpoint serves: the service's own verdict plus the snapshot.

    ``status`` is what a consumer must trust, not ``snapshot.health.status``:

    - ``idle``: nothing published yet, or the engine says no game is on screen;
    - ``stale``: no snapshot for more than ``stale_after_s``, or the engine says so;
    - ``unreliable``: the engine says so, or its health block is missing or malformed;
    - ``live``: a fresh snapshot whose own health is ``live``.

    Unless ``status`` is ``live`` the served copy of the snapshot has ``win_probability`` set to
    ``null``, so that no consumer can present an old probability as current.
    """
    snapshot = view.snapshot
    reason: str | None = None
    if snapshot is None or view.age_s is None:
        status = "idle"
        reason = "no snapshot received yet"
    elif view.age_s > stale_after_s:
        status = "stale"
        reason = f"no snapshot for {view.age_s:.1f} s"
    else:
        health = snapshot.get("health")
        own = health.get("status") if isinstance(health, dict) else None
        if own in HEALTH_STATUSES:
            status = own
            if own != "live":
                reason = health.get("reason") or f"analyzer reports {own}"
        else:
            status = "unreliable"
            reason = "snapshot has no health status"
    served = snapshot
    if snapshot is not None and status != "live" and snapshot.get("win_probability") is not None:
        served = {**snapshot, "win_probability": None}
    return {
        "schema": SERVED_SCHEMA_ID,
        "seq": view.seq,
        "status": status,
        "reason": reason,
        "age_s": None if view.age_s is None else round(view.age_s, 3),
        "stale_after_s": stale_after_s,
        "server_time": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "snapshot": served,
    }


def _heartbeat(state: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in state.items() if k != "snapshot"}


def _dumps(obj: Any) -> str:
    return json.dumps(obj, separators=(",", ":"), allow_nan=False)


def _json(obj: Any, *, status: int = 200) -> web.Response:
    return web.json_response(obj, status=status, dumps=_dumps)


# ── handlers ─────────────────────────────────────────────────────────────
async def _state(request: web.Request) -> web.Response:
    cfg = request.app[_CONFIG]
    return _json(served_state(request.app[_BUS].view(), cfg.stale_after_s))


async def _history(request: web.Request) -> web.Response:
    view = request.app[_BUS].view()
    return _json(
        {
            "schema": HISTORY_SCHEMA_ID,
            "match_id": view.match_id,
            "points": [[t, round(p, 4)] for t, p in view.history],
        }
    )


async def _health(request: web.Request) -> web.Response:
    cfg = request.app[_CONFIG]
    bus = request.app[_BUS]
    state = _heartbeat(served_state(bus.view(), cfg.stale_after_s))
    state["ok"] = True  # the service itself is up; `status` describes the signal
    state["bus"] = bus.stats()
    state["debug_frame"] = cfg.debug_frame_provider is not None
    return _json(state)


async def _events(request: web.Request) -> web.StreamResponse:
    cfg = request.app[_CONFIG]
    bus = request.app[_BUS]
    response = web.StreamResponse(
        headers={
            "Content-Type": "text/event-stream; charset=utf-8",
            "Cache-Control": "no-store",
            "X-Accel-Buffering": "no",
            "Access-Control-Allow-Origin": "*",
        }
    )
    await response.prepare(request)

    async def send(event: str, payload: dict[str, Any]) -> None:
        await response.write(f"event: {event}\ndata: {_dumps(payload)}\n\n".encode())

    task = asyncio.current_task()
    streams = request.app[_STREAMS]
    if task is not None:
        streams.add(task)
    sub = bus.subscribe()
    try:
        await response.write(b"retry: 1000\n\n")
        await send("state", served_state(bus.view(), cfg.stale_after_s))
        while True:
            try:
                await asyncio.wait_for(sub.get(), timeout=cfg.heartbeat_s)
            except TimeoutError:
                await send("heartbeat", _heartbeat(served_state(bus.view(), cfg.stale_after_s)))
                continue
            # Coalesce a backlog: only the newest snapshot matters to a display.
            while sub.qsize():
                await sub.get()
            await send("state", served_state(bus.view(), cfg.stale_after_s))
    except (ConnectionResetError, asyncio.CancelledError):
        pass  # client went away or the server is shutting down
    finally:
        sub.close()
        if task is not None:
            streams.discard(task)
    return response


async def _debug_frame(request: web.Request) -> web.Response:
    provider = request.app[_CONFIG].debug_frame_provider
    if provider is None:
        raise web.HTTPNotFound(text="no debug frame provider configured")
    try:
        data = provider()
    except Exception as exc:  # noqa: BLE001 - a debug aid must not take the service down
        raise web.HTTPServiceUnavailable(text=f"debug frame provider failed: {exc!r}") from exc
    if not data:
        raise web.HTTPNotFound(text="no debug frame yet")
    content_type = "image/png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
    return web.Response(body=bytes(data), content_type=content_type)


def _page(path_parts: tuple[str, ...]) -> Callable[[web.Request], Any]:
    async def handler(request: web.Request) -> web.StreamResponse:
        path = request.app[_CONFIG].overlay_dir.joinpath(*path_parts)
        if not path.is_file():
            raise web.HTTPNotFound(text=f"missing page file: {'/'.join(path_parts)}")
        return web.FileResponse(path)

    return handler


def _redirect(target: str) -> Callable[[web.Request], Any]:
    async def handler(request: web.Request) -> web.StreamResponse:
        query = f"?{request.query_string}" if request.query_string else ""
        raise web.HTTPFound(target + query)

    return handler


async def _index(request: web.Request) -> web.Response:
    html = (
        "<!doctype html><html lang='en'><meta charset='utf-8'><title>dlns-live service</title>"
        "<body style='font-family:system-ui;background:#0a0f14;color:#e6eef2;padding:24px'>"
        "<h1>dlns-live service</h1><ul>"
        "<li><a style='color:#6ee7e0' href='/overlay/'>/overlay/</a> OBS browser source</li>"
        "<li><a style='color:#6ee7e0' href='/overlay/?demo=1'>/overlay/?demo=1</a> layout demo</li>"
        "<li><a style='color:#6ee7e0' href='/debug/'>/debug/</a> developer view</li>"
        "<li><a style='color:#6ee7e0' href='/state'>/state</a>, "
        "<a style='color:#6ee7e0' href='/history'>/history</a>, "
        "<a style='color:#6ee7e0' href='/health'>/health</a>, /events (SSE)</li>"
        "</ul></body></html>"
    )
    return web.Response(text=html, content_type="text/html")


_API_PATHS = frozenset({"/state", "/events", "/history", "/health"})


@web.middleware
async def _headers(request: web.Request, handler: Any) -> web.StreamResponse:
    response = await handler(request)
    if not response.prepared:
        # OBS's browser caches hard; a stale overlay script would outlive a restart.
        response.headers["Cache-Control"] = "no-store"
        if request.path in _API_PATHS:
            # Read-only, local, no personal data: lets the overlay run from a file:// source.
            response.headers["Access-Control-Allow-Origin"] = "*"
    return response


async def _cancel_streams(app: web.Application) -> None:
    for task in list(app[_STREAMS]):
        task.cancel()


def create_app(
    bus: StateBus,
    *,
    debug_frame_provider: DebugFrameProvider | None = None,
    stale_after_s: float = 5.0,
    heartbeat_s: float = 1.0,
    overlay_dir: Path | str | None = None,
) -> web.Application:
    """Build the aiohttp application around ``bus``.

    ``debug_frame_provider`` returns the latest annotated frame as JPEG or PNG bytes (or ``None``)
    and is called on the event loop for each ``/debug/frame.jpg`` request, so it must be cheap
    (return bytes that the pipeline already encoded).
    """
    if stale_after_s <= 0 or heartbeat_s <= 0:
        raise ValueError("stale_after_s and heartbeat_s must be positive")
    directory = Path(overlay_dir) if overlay_dir is not None else default_overlay_dir()
    app = web.Application(middlewares=[_headers])
    app[_BUS] = bus
    app[_CONFIG] = _Config(stale_after_s, heartbeat_s, directory, debug_frame_provider)
    app[_STREAMS] = set()
    app.on_shutdown.append(_cancel_streams)
    app.router.add_get("/", _index)
    app.router.add_get("/state", _state)
    app.router.add_get("/events", _events)
    app.router.add_get("/history", _history)
    app.router.add_get("/health", _health)
    app.router.add_get("/overlay", _redirect("/overlay/"))
    app.router.add_get("/overlay/", _page(("index.html",)))
    app.router.add_get("/debug", _redirect("/debug/"))
    app.router.add_get("/debug/", _page(("debug", "index.html")))
    app.router.add_get("/debug/frame.jpg", _debug_frame)
    if directory.is_dir():
        app.router.add_static("/overlay/", directory, follow_symlinks=False)
    return app


# ── running ──────────────────────────────────────────────────────────────
async def _serve(
    app: web.Application,
    host: str,
    port: int,
    stop_event: threading.Event,
    on_ready: Callable[[int], None] | None,
) -> None:
    runner = web.AppRunner(app, handle_signals=False, shutdown_timeout=1.0)
    await runner.setup()
    try:
        site = web.TCPSite(runner, host, port)
        await site.start()
        bound = runner.addresses[0][1] if runner.addresses else port
        if on_ready is not None:
            on_ready(bound)
        while not stop_event.is_set():
            await asyncio.sleep(0.1)
    finally:
        await runner.cleanup()


def run_server(
    bus: StateBus,
    host: str = "127.0.0.1",
    port: int = 8765,
    *,
    debug_frame_provider: DebugFrameProvider | None = None,
    stale_after_s: float = 5.0,
    heartbeat_s: float = 1.0,
    overlay_dir: Path | str | None = None,
    stop_event: threading.Event | None = None,
    on_ready: Callable[[int], None] | None = None,
) -> None:
    """Serve until ``stop_event`` is set. Blocks; safe to call from a background thread.

    Creates its own event loop and installs no signal handlers. ``on_ready(port)`` is called
    once the socket is listening (``port=0`` picks a free port).
    """
    app = create_app(
        bus,
        debug_frame_provider=debug_frame_provider,
        stale_after_s=stale_after_s,
        heartbeat_s=heartbeat_s,
        overlay_dir=overlay_dir,
    )
    asyncio.run(_serve(app, host, port, stop_event or threading.Event(), on_ready))


@dataclass
class ServerHandle:
    """A server running in a daemon thread; see :func:`start_server_thread`."""

    host: str
    port: int
    thread: threading.Thread
    _stop: threading.Event = field(repr=False)

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        self.thread.join(timeout)


def start_server_thread(
    bus: StateBus,
    host: str = "127.0.0.1",
    port: int = 8765,
    *,
    debug_frame_provider: DebugFrameProvider | None = None,
    stale_after_s: float = 5.0,
    heartbeat_s: float = 1.0,
    overlay_dir: Path | str | None = None,
    startup_timeout_s: float = 10.0,
) -> ServerHandle:
    """Start :func:`run_server` in a daemon thread and return once it is listening."""
    stop = threading.Event()
    ready = threading.Event()
    bound: list[int] = []
    errors: list[BaseException] = []

    def on_ready(actual_port: int) -> None:
        bound.append(actual_port)
        ready.set()

    def target() -> None:
        try:
            run_server(
                bus,
                host,
                port,
                debug_frame_provider=debug_frame_provider,
                stale_after_s=stale_after_s,
                heartbeat_s=heartbeat_s,
                overlay_dir=overlay_dir,
                stop_event=stop,
                on_ready=on_ready,
            )
        except BaseException as exc:  # noqa: BLE001 - reported to the starting thread
            errors.append(exc)
            ready.set()

    thread = threading.Thread(target=target, name="dlns-live-serve", daemon=True)
    thread.start()
    if not ready.wait(startup_timeout_s):
        stop.set()
        raise TimeoutError(f"server did not start within {startup_timeout_s} s")
    if errors:
        with contextlib.suppress(RuntimeError):
            thread.join(1.0)
        raise RuntimeError(f"server failed to start on {host}:{port}") from errors[0]
    return ServerHandle(host=host, port=bound[0], thread=thread, _stop=stop)
