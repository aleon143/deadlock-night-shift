# Serve / overlay / OBS agent report

Branch `research/li-serve` (worktree `.claude/worktrees/li-serve`). Not pushed. Status: **complete
for the scope given**; open items at the end.

## What exists

| Piece | Path | State |
|---|---|---|
| State bus | `src/dlns_live/serve/bus.py` | implemented, tested |
| HTTP/SSE service + staleness watchdog | `src/dlns_live/serve/app.py` | implemented, tested, run on a real socket |
| Replay demo producer | `src/dlns_live/serve/replay.py` | implemented, tested, run end to end |
| Overlay (OBS Browser Source) | `overlay/index.html`, `overlay.css`, `overlay.js`, `live-client.js` | implemented, checked in headless Chromium; **not seen in OBS** |
| Debug view | `overlay/debug/` (served at `/debug/`) | implemented, checked in headless Chromium |
| Synthetic sample + generator | `overlay/sample/state_sample.jsonl`, `scripts/serve_make_sample.py` | deterministic, test asserts file == generator output |
| obs-websocket v5 client | `src/dlns_live/capture/obsws.py` | implemented from the protocol document, tested against a fake server; **untested against a real OBS** |
| OBS instructions | `docs/obs.md` | each step marked verified-here / unverified |
| Screenshots | `docs/images/overlay-states.png`, `overlay-1080p-layout.png`, `debug-view.png` | synthetic data on synthetic backgrounds only |
| Tests | `tests/serve/` | 64 tests, offline, ~0.6 s |

No new dependencies: standard library + `aiohttp` (already in `pyproject.toml`). No JS build.

## API for the pipeline

```python
from dlns_live.serve import StateBus, start_server_thread, SchemaError

bus = StateBus()                                   # thread-safe
server = start_server_thread(                      # returns once listening; daemon thread
    bus, host="127.0.0.1", port=8765,
    debug_frame_provider=lambda: latest_annotated_jpeg_or_None,  # optional, must be cheap
    stale_after_s=5.0,
)
...
bus.publish(snapshot)        # contract §4 dict, from any thread; never blocks; returns seq
...
server.stop()
```

- `publish` raises `SchemaError` (a `ValueError`) for a non-dict, a wrong `schema` id, an unknown
  `phase` or `health.status`, a probability outside `[0, 1]`, or wrongly typed containers.
  Nothing is stored then. All other fields may be `null` or absent.
- The dict is kept **by reference**: do not mutate it after publishing (build a new dict per tick).
- Alternatives: `run_server(bus, host, port, ..., stop_event=, on_ready=)` blocks in the calling
  thread (own event loop, no signal handlers); `create_app(bus, *, debug_frame_provider=None,
  stale_after_s=5.0, heartbeat_s=1.0, overlay_dir=None)` returns the aiohttp application.
- `debug_frame_provider() -> bytes | None` is called on the event loop per `/debug/frame.jpg`
  request (the debug page asks twice a second): return already-encoded JPEG or PNG bytes; `None`
  gives 404; an exception gives 503 and is contained.
- OBS frames: `from dlns_live.capture.obsws import ObsFrameGrabber`;
  `ObsFrameGrabber(url="ws://127.0.0.1:4455", password=None).grab(source_name, width=1920) -> bytes`
  (blocking, thread-safe, reconnects on the next call after a drop; also `.version()`,
  `.current_scene()`, `.close()`, context manager). Raises `ObsError` / `ObsAuthError` /
  `ObsRequestError`. `src/dlns_live/capture/` has no `__init__.py` from me (it is the lead's
  package); the module imports fine as is and when an `__init__.py` is added.

## How to run

```sh
cd live-intelligence && uv sync
uv run python -m dlns_live.serve.replay --file overlay/sample/state_sample.jsonl --speed 4 --loop
# overlay: http://127.0.0.1:8765/overlay/      debug: http://127.0.0.1:8765/debug/
# layout only, no server data: http://127.0.0.1:8765/overlay/?demo=1&bg=dark
uv run pytest tests/serve -q
uv run ruff check . && uv run ruff format --check .
uv run python scripts/serve_make_sample.py      # regenerate the synthetic sample
```

`replay` options: `--speed`, `--port`, `--host`, `--stale-after`, `--max-gap` (cap one wait, in
video seconds), `--loop`, `--hold`. Timing follows `video_time_s` deltas on an absolute schedule
(no drift); `wall_time` is restamped.

## Endpoints

| Endpoint | Returns |
|---|---|
| `GET /state` | envelope (below) with the latest snapshot |
| `GET /events` | SSE: `event: state` (envelope) on connect and on every publish, coalesced to the newest when a client is behind; `event: heartbeat` (envelope without `snapshot`) every `heartbeat_s` |
| `GET /history` | `{"schema": "dlns-live/history/1", "match_id", "points": [[game_time_s, p_amber], ...]}` |
| `GET /health` | envelope without `snapshot`, plus `ok`, bus counters, `debug_frame` |
| `GET /overlay/`, `/debug/`, `/debug/frame.jpg`, `/` | pages, annotated frame, index |

Envelope (my addition, not in the contracts file):

```json
{"schema": "dlns-live/served/1", "seq": 12, "status": "live", "reason": null, "age_s": 0.21,
 "stale_after_s": 5.0, "server_time": "2026-12-19T10:10:02.941Z", "snapshot": { ...§4... }}
```

`status` is the service's verdict and the only thing consumers should trust:

1. nothing published yet → `idle`;
2. latest snapshot older than `stale_after_s` → `stale`;
3. otherwise the snapshot's `health.status` (`live`, `stale`, `unreliable`, `idle`);
   missing or malformed health → `unreliable`.

Whenever `status != "live"`, the served copy of the snapshot has `win_probability: null` (the
publisher's object is untouched). The overlay additionally removes figures when its own
connection is down or silent for 4 s.

## Decisions

| Decision | Why |
|---|---|
| Envelope around the snapshot instead of rewriting `health` in place | Keeps the engine's own claim visible in the debug view next to the service's verdict; the contract object passes through unmodified except for the withheld probability. |
| Server blanks `win_probability` when not live, in addition to the overlay greying out | Defence in depth: any other consumer of `/state` gets the same guarantee. |
| History is per match, strictly increasing in game time; a same-second re-read replaces the point; a clock that jumps back truncates; a `null` match id keeps the current series | The graph must not zigzag on OCR corrections, and must not be wiped by one unreadable frame. History only takes live, in-game probabilities. |
| Subscriber queues are bounded (32), drop oldest; SSE coalesces to newest | A display only needs the newest state; the publisher (CV thread) must never wait. |
| Bind `127.0.0.1`; read-only API; `Access-Control-Allow-Origin: *` on the four JSON/SSE endpoints; `Cache-Control: no-store` everywhere | Local tool; CORS lets the overlay run as a local file with `?server=`; OBS caches pages hard. No personal data is served (sides and team names only; the overlay never shows player names). |
| Default card position `mr` (right column under the top bar, above the minimap) | Checked against a real 1920x1080 Night Shift frame from the lead's footage (read-only, not copied into the repo): that column is free; `lower` + `compact` fits between ability bar and minimap. |
| Team side on screen from `sides.*.screen` only (fallback amber-left when absent) | Contract §1: screen position is never assumed. Demo flag `swap=1` proves it. |
| Whole percentages with 0.8-point hysteresis, values clamped to 1–99, right = 100 − left | No digit jitter; never "100%" before the game ends. |
| obs-websocket client has a three-request allow-list and `eventSubscriptions: 0` | It must be impossible for it to disturb an existing OBS setup. |
| Tests use `asyncio.run` + `aiohttp.test_utils` instead of a pytest async plugin | No new dev dependency and no `pytest_plugins` in a nested conftest (pytest rejects that). Test doubles live in `tests/serve/serve_fakes.py` (unique module name; no `__init__.py`). |
| Committed screenshots use synthetic data on synthetic backgrounds | A real broadcast frame shows player handles; kept out of the repo. |

## Verified vs unverified

Verified on this machine:

- 64 offline tests: bus (schema rejection, history rules, cross-thread delivery, bounded queue
  drop-oldest with a blocked consumer, dead-loop subscriber), service (idle/live/stale transitions
  with an injected clock, snapshot health respected, SSE initial state + publish + heartbeat
  staleness, backlog coalescing, pages, redirects, path traversal, debug frame 404/200/503, real
  socket in a background thread with an open SSE stream at shutdown, busy port), replay (timing
  by `video_time_s`, speed, no drift, gaps, sample validity and reproducibility), obs-websocket
  (auth string against an independent `openssl` computation, handshake with and without
  password, wrong/missing password, request error, allow-list, interleaved events, timeout,
  blocking grabber with reconnect).
- In headless Chromium 1920x1080 (Playwright from the main site's `node_modules`, throwaway
  scripts outside the repo): overlay renders in demo mode from `file://` and from the service;
  transparent outside the card (alpha 0); positions/scale/theme/compact/autohide options; live →
  `Signal lost` after the sample's 30 s gap → live; service killed → `Disconnected` within
  0.1 s → restarted → live again after 4.3 s with no reload; debug view populated; no console
  errors except the expected 404 for the absent debug frame.
- Latency: publish → SSE client (Python, loopback) median 0.42 ms, p95 2.1 ms, max 9.4 ms over
  300 snapshots at 50 Hz; `publish` itself 2.5 µs per call.

Unverified:

- Everything inside OBS: the Browser Source steps, transparency in CEF, cache behaviour, virtual
  camera through OpenCV/AVFoundation, and the obs-websocket client against a real server
  (including the `jpg` image format name and real screenshot sizes/timing). Latencies for inputs
  a/b/c in `docs/obs.md` are estimates, not measurements.
- The debug view's frame panel with a real provider (tested with fake bytes over HTTP only; the
  page path was seen only in the "no frame" state).
- The overlay against the real engine's snapshots (only the synthetic sample and the test
  fixture have been through it).
- Legibility was judged on synthetic dark/bright backgrounds and one real dark frame; no
  automated contrast check. No screen-reader pass on the debug view (semantic headings, table
  headers, labelled regions, focus styles and a `role="status"` live region are in place).

## Proposed contract changes (for the lead; `contracts.md` not edited)

1. §4 `recent_events[].type`: list the allowed values. The overlay has labels for `kill`,
   `guardian`, `walker`, `base_guardian`, `shrine`, `mid_boss`, `rejuvenator`, `patron`; any
   other type is shown as its name with underscores replaced. Say that `side` is the acting side.
2. §4 `recent_events`: state the order (the overlay assumes oldest first, then sorts by
   `game_time_s`, newest on top, max 5) and that `event_id` is stable across snapshots (used to
   avoid re-animating and to de-duplicate the debug log).
3. §4: say what `health.status` is during `phase: replay` / `paused`. The overlay handles
   `live` + `replay` (shows "Replay", no figures, clock kept) and `idle`/`stale` alike.
4. §4: mention the served envelope `dlns-live/served/1` and `dlns-live/history/1` if they are to
   become contracts.
5. §4 `confidence`: any numeric keys are displayed; the overlay's three-bar indicator uses the
   minimum over all numeric values. If some keys should not count, name them.

## Open issues / next steps

- Run the OBS steps on a machine with OBS and correct `docs/obs.md`; run `ObsFrameGrabber`
  against it and measure grab latency and sustainable rate.
- `overlay/` is found relative to the source tree (`live-intelligence/overlay`, or
  `$DLNS_LIVE_OVERLAY_DIR`); it is not packaged into a wheel. Fine for `uv run`, not for an
  installed distribution.
- No authentication: by design for localhost. Do not bind to other interfaces on an untrusted
  network.
- History lives in memory only (lost on restart; the overlay refetches `/history` on reconnect).
- The synthetic sample's probability curve is a toy (seeded random walk), not model output.
