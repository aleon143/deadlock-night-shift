# Restart test with a real OBS and Virtual Camera (2026-12-22)

`dlns_live.live --source device:2` on the OBS Virtual Camera (OBS 33.0.3, macOS), with the
week-57 VOD (match 107374334) playing in OBS as a Media Source from the pre-game countdown, and
the overlay as a Browser Source. A file stands in for the game. One run, each failure once
(the kill twice). After OBS restarted, the video was moved to where a live game would have been.

| Failure | What happened | Game missed | Kill count |
|---|---|---|---|
| Analyzer killed (`SIGKILL`) | restarted by itself; next frame stored after 10.9 s | 3.1 s | stays complete |
| Analyzer frozen (`SIGSTOP`) | noticed after 6 s; next frame after 18.7 s | 11.6 s | stays complete, 0.4 s under the 12 s limit |
| Virtual Camera off for 8 s | analyzer keeps running, card grey; live again within 1 s | 8 s | stays complete |
| Virtual Camera off for 25 s | the same | 25 s | incomplete, rightly: three deaths fell in it |
| OBS quit, reopened after 20 s, camera started by hand | analyzer keeps running; live 1.7 s after the camera started | 54 s | incomplete |
| Analyzer killed again after the OBS restart | next frame after 15.9 s | 4.6 s | (was incomplete) |
| Ctrl-C | clean exit in 0.5 s, no analyzer left | | |

"Game missed" is less than the time to the next stored frame because frames are buffered while
the analyzer loads. One session and one match throughout; kills, events and the graph were kept,
with a gap in the graph where nothing was seen. The overlay in OBS reconnected without a reload.

## Found

1. **A Virtual Camera that is off still gives a picture**, OBS's logo. The analyzer therefore
   never sees a stall (good: it recovers at once), but the set-up check said `ok`. Fixed: the
   check compares two frames and warns "a picture that does not move". Seen on the real camera.
2. **Launcher started in the background** (`nohup … &`): the analyzer inherited an ignored
   SIGINT, so stopping took 10 s and ended in a kill. Fixed: 0.6 s, clean.
3. **OBS opened before the analyzer**: the Browser Source got an error page and showed no card
   until 100 to 117 s after the launcher started. Start the analyzer first, or refresh the source.
4. **`--startvirtualcam` did not start the camera** in the starts where its status was read
   before anything else started it. Use the button.
5. **Not explained**: once, early on, the camera delivered no frame at all to any program for
   about 3 minutes while OBS reported it on. Stopping and starting the Virtual Camera cured it.
   Three attempts to provoke it failed. The launcher refused to start, as it should.

## Not tested

A crash of OBS (it was quit normally); a freeze more than once, so whether the 0.4 s margin holds
is open; the end of a game after such a restart; a real live game; a real YouTube or Twitch stream.
