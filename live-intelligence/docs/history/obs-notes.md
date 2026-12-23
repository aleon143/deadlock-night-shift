> Kept as a record: what was tried in OBS, step by step, and what was only read in documentation. The guide
> to follow is [../use/obs.md](../use/obs.md).

# OBS integration

How to show the live win probability in OBS and how to feed the analyzer from OBS.

**Verification status.** Written before OBS was available; then tested with OBS Studio 33.0.3 on
macOS (2026-12-21, [report](../reports/live-trial-obs.md)). Each step is marked:

- **[verified here]** run on the development machine (headless Chromium 1920x1080, real HTTP
  server, automated tests);
- **[verified in OBS]** done in OBS 33.0.3 in the live trial, part 2;
- **[unverified]** written from OBS and obs-websocket documentation, never run against a real
  OBS. Treat these as a first draft to correct on the broadcast machine.

Nothing here changes an existing OBS configuration except adding one Browser Source, which you do
by hand. The obs-websocket client in this project can only read (see option b).

## 1. Start the service

```sh
cd live-intelligence
uv sync

# Demo with synthetic data, no broadcast and no computer vision:
uv run python -m dlns_live.serve.replay --file overlay/sample/state_sample.jsonl --speed 4 --loop
```

**[verified here]** The service listens on `http://127.0.0.1:8765` (localhost only):

| URL | What |
|---|---|
| `/overlay/` | the Browser Source page (transparent, 1920x1080) |
| `/overlay/?demo=1` | the same page animating built-in synthetic data, no server data needed |
| `/debug/` | developer view: annotated frame, full state, confidence, events, history |
| `/state`, `/history`, `/health` | JSON |
| `/events` | Server-Sent Events: `state` on every snapshot, `heartbeat` every second |

With the real analyzer the pipeline starts the same server itself (see
`docs/history/agent-serve-report.md`, "API for the pipeline").

## 2. Add the overlay as a Browser Source

1. **[verified in OBS]** In the scene that shows the game: *Sources* → **+** → **Browser** → create new,
   name it e.g. `Win probability`.
2. **[verified in OBS]** with the URL and size below, every other setting left at its default. Set:
   - **URL**: `http://127.0.0.1:8765/overlay/`
   - **Width** `1920`, **Height** `1080` (the page is laid out for exactly this size; if the
     canvas is another size, keep 1920x1080 here and scale the source in the preview with
     *Transform → Fit to screen*);
   - **Use custom frame rate**: off (30 fps is plenty; the page animates with CSS transitions);
   - **Custom CSS**: leave the OBS default
     (`body { background-color: rgba(0, 0, 0, 0); margin: 0px auto; overflow: hidden; }`).
     The page already sets a transparent background itself, so an empty box also works;
   - **Shutdown source when not visible**: on (frees the connection when the scene is not used);
   - **Refresh browser when scene becomes active**: on (a fresh connection and history every
     time you cut to the game scene).
3. **[verified in OBS]** Put the source above the game capture in the source list and lock it.
4. **[verified here, in Chromium]** Transparency: everything except the card is fully transparent
   (`omitBackground` screenshot has alpha 0 outside the card). **[verified in OBS]** the game shows
   around the card in the program scene.

### Placement and options (URL query)

**[verified here]** in Chromium over a real 1920x1080 Night Shift frame: the default position does
not cover the top bar, the minimap, the player HUD or the ability bar.

| Parameter | Values | Default | Effect |
|---|---|---|---|
| `pos` | `mr` `ml` `tr` `tl` `br` `bl` `bc` `tc` `lower` | `mr` | anchor of the 400 px card. `mr`: right edge, under the top bar, above the minimap. `lower`: bottom strip between the ability bar and the minimap; use with `compact=1&scale=0.85` |
| `scale` | `0.4` … `3` | `1` | size of the card, scaled from its anchor |
| `x`, `y` | px | `24` | distance from the anchored edges (`y` applies to top/bottom anchors) |
| `theme` | `dark` `light` `contrast` | `dark` | panel colours; `contrast` is opaque black for very busy footage |
| `compact` | `1` | off | names, percentages and bar only |
| `events` | `0` | on | hide the event list |
| `graph` | `0` | on | hide the history sparkline |
| `experimental` | `0` | on | hide the "Experimental" label next to the title |
| `autohide` | `1` | off | fade the card out while there is no game (`idle`) |
| `server` | base URL | same origin | where to fetch state from, if the page is not served by the service |
| `demo` | `1`, or a fixed state: `live` `stale` `idle` `unreliable` `disconnected` `replay` | off | built-in synthetic data, for layout checks |
| `swap` | `1` | off | demo only: put amber on the right, to check that sides follow the data |
| `bg` | `dark` `bright` | none | layout checks only: paints a background. Never use in a broadcast |

Example for a lower strip: `http://127.0.0.1:8765/overlay/?pos=lower&compact=1&scale=0.85`.

To check a layout without any server, **[verified here]** open
`live-intelligence/overlay/index.html?demo=1` as a local file (in OBS: tick *Local file*; then
append the query in the URL form `file:///.../overlay/index.html?demo=1`, **[unverified]**).

### What the overlay shows

- Team names in their side colour: amber (gold) and sapphire (blue). Which team is drawn on the
  left comes from `sides.*.screen` in each snapshot, never from team identity, so it follows the
  side swap between games.
- Win probability for both teams (whole percentages that always add to 100, tabular figures, a
  digit only changes when the value has moved by 0.8 points) and a bar.
- A sparkline of the left team's probability over game time for the current match; breaks in the
  line are periods without a live probability.
- Game clock, the five most recent detected events (a `?` marks a detection under 0.6
  confidence), a status dot, a three-bar confidence indicator (worst field confidence: ≥ 0.9
  three bars, ≥ 0.7 two, otherwise one) and the model tier.

### What it shows when the signal is not trustworthy

The overlay never keeps an old probability on screen as if it were current. Percentages, bar and
clock are removed, colours go grey, and a message says why:

| Situation | Decided by | Message |
|---|---|---|
| no snapshot for more than 5 s (`stale_after_s`) | service watchdog | **Signal lost** |
| analyzer reports `stale` | snapshot `health.status` | **Signal lost** |
| analyzer reports `unreliable`, or sends no health | snapshot / service | **Reading unreliable** |
| no game on screen (`idle`), by phase | snapshot | **Waiting for match**, **Draft**, **Game over** |
| broadcast replay or pause while live | snapshot `phase` | **Replay**, **Paused** |
| page cannot reach the service, or 4 s without a heartbeat | overlay | **Disconnected** (retries every 0.5 → 5 s) |

One exception keeps the card from flickering: on a live frame whose game clock was not read
(`health.reason` "clock reading pending"), the last probability and clock of the same match stay
on screen for at most 2 s of wall time; after that the card says **Calculating**. The live trial
on week 57 had 124 such frames in one game, most of them single frames during fights, and the
card greyed out about 60 times without the hold. **[verified here]** in Chromium with the replay
tool on frames from that trial: the hold lasted 2.0 s, then the card turned off.

**[verified here]** in Chromium against the running service: live → stale (watchdog) → live, and
kill the service → Disconnected → restart → live again without reloading the page. The server
also blanks `win_probability` in what it serves whenever the status is not `live`.

## 3. Feeding the analyzer

The analyzer needs clean game frames (the HUD regions it reads). Three ways to get them (written for macOS;
for Windows see [windows.md](../use/windows.md)):

### a. OBS Virtual Camera, read with OpenCV (AVFoundation)

1. **[verified in OBS]** OBS → *Start Virtual Camera*. In the virtual camera settings (the gear
   next to the button) choose the output type **Source** and the game source (or a scene without
   the overlay) so the analyzer does not see the overlay; with *Program* it sees everything that
   goes to air. On macOS, first: OBS must be in `/Applications`; allow the camera extension in
   *System Settings → General → Login Items & Extensions → Camera Extensions*; then quit and
   reopen OBS (otherwise "could not find the virtual camera system process").
2. **[verified in OBS]** Read it as a camera: `--source device:<index>`
   (`cv2.VideoCapture(index, cv2.CAP_AVFOUNDATION)`); the index of "OBS Virtual Camera" depends on
   the other cameras attached (it was 2, after the built-in and an iPhone camera: try 0, 1, 2 and
   check the frame). macOS asks once for Camera permission for the app that runs Python (terminal
   or editor); no restart was needed.

| | |
|---|---|
| Pros | Full frame rate; lowest latency; no polling load on OBS; plain OpenCV |
| Cons | Device index is not stable; Camera permission prompt; one consumer at a time in practice; resolution and colour are whatever the virtual camera outputs (may be scaled from the canvas); occupies the virtual camera if the production already uses it |
| Measured latency | the overlay clock was equal to the clock in the OBS picture or 1 s behind it (734 samples, mean 0.33 s): the analyzer's 1 fps sampling plus about 0.5 s to serve; the camera adds nothing a 1 s clock shows ([report](../reports/live-trial-obs.md)) |

### b. obs-websocket `GetSourceScreenshot` polling

1. **[verified in OBS]** OBS → *Tools → WebSocket Server Settings* → enable, port `4455`, keep
   authentication on and copy the password (*Show Connect Info*).
2. Poll a named source (the game capture, so the overlay is never in the picture):

   ```python
   from dlns_live.capture.obsws import ObsFrameGrabber

   with ObsFrameGrabber("ws://127.0.0.1:4455", password="...") as obs:
       print(obs.version()["obsWebSocketVersion"], obs.current_scene())
       jpeg = obs.grab("Deadlock Capture", width=1920)  # encoded JPEG bytes
   ```

   **[verified here against a fake server only]**: the Hello/Identify/Identified handshake, the
   SHA-256 challenge authentication (checked against an independent `openssl` computation of the
   documented formula), `GetVersion`, `GetCurrentProgramScene`, `GetSourceScreenshot` and its
   base64 decoding, error codes and reconnecting. **[verified in OBS]** authentication,
   `GetCurrentProgramScene` and `GetSourceScreenshot` of a scene as `jpg` at 1920 px (median 25 ms
   a grab), over 1,000 grabs in the trial; a request outside the allow-list is refused.

   The client is read-only by construction: it refuses to send any request other than those
   three, subscribes to no events, and therefore cannot switch scenes or change settings.

| | |
|---|---|
| Pros | Picks one source by name (no overlay feedback, no device index); no Camera permission; works alongside the virtual camera; password protected; can run from another machine on the LAN |
| Cons | Every frame is rendered, compressed and base64-encoded inside OBS on request (the protocol rates it complexity 4/5): a few frames per second is realistic, and fast polling costs OBS render time; JPEG artefacts on small HUD digits (raise `quality`, or use `image_format="png"` at a higher cost) |
| Expected latency | about 50–200 ms per grab at 1920 px, 2–10 fps sustainable. Estimate, **not measured** |

### c. Analyse the stream / VOD URL or a recording file directly

The analyzer opens the public stream or VOD (through `yt-dlp` and `ffmpeg`) or a local recording;
OBS is not involved in the input at all. This input is implemented by the capture pipeline
(outside this document's scope; see the project's capture documentation for what was run). The
overlay side of it was **[verified here]** with the replay tool.

| | |
|---|---|
| Pros | No OBS configuration; works on any machine; identical to how training and evaluation footage is read; exactly reproducible on a file |
| Cons | A public live stream arrives late, and it already contains everything composited by the production (including this overlay if it is on air); needs network; stream quality switches change the picture |
| Expected latency | VOD or file: none that matters (offline). Live stream: the platform's delay, typically 3–20 s behind the program. An overlay driven this way is late by that much relative to the picture it is drawn over, so this option suits testing and second-screen use, not the program feed. Estimate, **not measured** |

### One command for a broadcast

```sh
uv run python -m dlns_live.live --source device:2            # check, start, keep running
uv run python -m dlns_live.live --source device:2 --check    # only check
uv run python -m dlns_live.live --source device:2 --resume   # go on with the last session
```

It checks the port, the picture, the model, the minimap reader and the disk, and starts nothing
if one says `FAIL`. Then it prints the overlay address. Look at the debug page once: a check
cannot tell the OBS camera from another one. If the analyzer dies it is started again at once on
the same session; if it hangs, after 5 s for a device and 20 s for a stream. If the camera is
off it keeps trying. A stream that ends has 5 minutes to come back, unless its playlist says that
the broadcast is over; the same 5 minutes hold for a stream that stands still. Until then the last
seconds of a stream may be stored more than once when no game is on. A session that cannot be
resumed three times in a row is given up for a new one. Ctrl-C or closing the terminal stops everything; if the
launcher itself is killed, the analyzer stops too. `--source-id <name>` names the session.

**[verified here]** on a replayed stream, with the analyzer killed, frozen and left without its
feed: next frame stored 4 to 6 s after a kill, 25 s after a freeze (stream limit), 9 s after the
feed came back, one session throughout. **[verified in OBS]** with the Virtual Camera
([report](../reports/obs-restart.md)): next frame 11 to 16 s after a kill and 19 s after a freeze
(3 to 5 s and 12 s of the game missed; the freeze with a limit of 6 s, since lowered to 5 s), and the same session after the camera was off and after
OBS was quit and reopened.

With OBS, in this order:

1. Start OBS and press *Start Virtual Camera* (the `--startvirtualcam` option did not work here).
2. Start the launcher. `warn … a picture that does not move` means that the camera is off, or
   that OBS shows a still picture. `FAIL source` with OBS running: stop and start the camera.
3. If the overlay is empty because OBS was opened first, refresh the Browser Source; by itself
   it took up to two minutes.

After an OBS restart only the Virtual Camera has to be started again; leave the launcher running.

### Before a show: the current registry

Team names, known matches and the background ratings come from the dashboard's registry. This branch's own
copy is old. Take the current one, without touching the branch, and name it when starting
**[verified here]**:

```sh
git fetch origin main
mkdir -p data/registry
git -C .. archive origin/main data/nightshift | tar -x -C data/registry
export DLNS_REGISTRY_DIR=$PWD/data/registry/data/nightshift
```

The start prints how many results the background ratings know and the date of the newest, and warns when
archived matches are missing from the registry. Show a recording for practice with its own database
(`--db data/rehearsal.sqlite`), so that nothing from it mixes with real evenings.

### Restarting the analyzer during a broadcast

If the analyzer crashes or has to be restarted while a game is on, start it again with
`--resume`. It continues the stored session of that device (kills, events, the graph, Mid Boss
claims) instead of beginning an empty one:

```sh
# at the start of the broadcast
uv run python -m dlns_live.run --source device:2 --serve
# after a crash or a restart, same device
uv run python -m dlns_live.run --source device:2 --serve --resume
```

- **[verified here]** with a stream replayed from the week 57 VOD and the process killed with
  `SIGKILL` ([report](../reports/live-resume.md)); **[verified in OBS]** through the launcher
  ([report](../reports/obs-restart.md)).
- Without `--resume` nothing changes: a new session with its own ID, as before.
- `--resume` takes the session of the same device with the newest frame. To name one, add
  `--source-id <id>`; the ID is printed at every start (`source=device:2@2026…`). A stream
  (`--source <url>`) resumes the same way; if its address changed, name the session.
- It refuses, and says why, when there is nothing stored for that device, when the last stored
  frame is more than 30 minutes old (start a new session then: drop `--resume`), or with
  `--fresh`.
- The time the feed went unread is real time and the analyzer treats it as such: after 12 s or
  more the kill count is marked incomplete for the rest of the game and the probability comes
  from the model without kills (the overlay says "no kill count"). Nothing is invented for the
  gap. A game that began during the gap starts clean.
- The overlay page needs no reload: it reconnects by itself (**[verified here, in Chromium]**
  earlier) and fetches the graph again; that the graph is whole after a resume is covered by a
  test of the service, **not seen** in a browser or in OBS. Until the first frame is processed
  (about 3 s after launch in the test, whatever the session's length) the service has no state
  to show. After a code, registry or model change the whole session is replayed instead: about
  50 s for each hour of it, so do not update the analyzer during a broadcast.
- `dlns_live.live` does the restart by itself (next section). Never run two analyzers on one
  session: `run` does not detect it.

### Recommendation

On the production machine use **b** first (safest: read-only, source-level, no device juggling)
and move to **a** if more than a few frames per second are needed. Use **c** for development,
evaluation and demos. After the input, the analyzer adds its own processing time; the service
adds little: measured publish → SSE client median 0.4 ms, p95 2 ms on the development machine
(loopback, Python client); the overlay then eases the bar over 0.7 s by design.

## 4. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Browser Source is blank | The card may be faded out (`autohide=1` while idle) or the service is not running. Open `http://127.0.0.1:8765/overlay/?demo=1&bg=dark` in a normal browser: if the card shows there, the page is fine. |
| Card says **Disconnected** | The page cannot reach `/events`. Is the service running on port 8765? Check `http://127.0.0.1:8765/health`. The page retries by itself; no refresh needed. |
| Card says **Signal lost** | The service is up but has had no snapshot for 5 s, or the analyzer reports `stale`: the analyzer stopped or lost its input. `/debug/` shows the reason and the age of the last snapshot. |
| Card says **Waiting for match** during a game | The analyzer does not recognise the game HUD (`phase`/`health.status` in `/debug/`). Check that its input is the clean game picture at 16:9. |
| Card says **Reading unreliable** | A consistency check failed in the analyzer (reason in `/debug/`). The probability is withheld on purpose until readings agree again. |
| Old layout after an update | OBS caches pages. The service sends `Cache-Control: no-store`; if it still happens, use *Refresh cache of current page* in the source properties. **[unverified]** |
| Card covers something | Change `pos`, `x`, `y`, `scale` in the URL, or use `compact=1`. |
| Black box instead of transparency | Custom CSS was changed to an opaque background, or `bg=` was left in the URL. |
| Teams on the wrong side | The overlay only follows `sides.*.screen` from the analyzer; check that field in `/debug/` (table *Sides*). |
| `ObsAuthError` | Wrong or missing obs-websocket password (close code 4009). |
| `ObsRequestError … code 600` | No source with that name: use the exact source name from the OBS *Sources* list. |
| `ObsError: cannot connect` | WebSocket server not enabled in OBS, or another port than 4455. |
| `nothing to resume` or `cannot resume …` | `--resume` found no stored session of this device, or one too old or from another device; the message says which. Drop `--resume` to start a new session. |
| Port 8765 in use | Start with another port (`--port`, or `port=` in `start_server_thread`) and use it in the Browser Source URL. |
| Need it on another machine | The service binds to `127.0.0.1` on purpose. Passing `host="0.0.0.0"` exposes read-only state to the local network; there is no authentication, so only do it on a trusted network. |
