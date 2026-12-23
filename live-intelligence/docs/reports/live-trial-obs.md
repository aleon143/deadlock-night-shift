# Live trial, part 2: OBS in the loop (2026-12-21)

The week-57 VOD (`mALd-gdHnHQ`, match 107374334, 1080p) was played in OBS Studio 33.0.3 on
macOS as a Media Source, in real time from the pre-game countdown to the result. The OBS Virtual
Camera fed the live analyzer (`dlns_live.run --source device:2 --serve`, default 1 fps), and the
overlay ran as an OBS Browser Source in the same scene. This is the chain a broadcast would use,
with a file standing in for the game. Truth is `label_source = api`. Part 1, the same game from a
file without OBS, is in [live-trial-file.md](live-trial-file.md).

## Setup as it was done

| Step | What happened |
|---|---|
| Virtual Camera output | Output type **Source**, selection the Media Source, so the analyzer never sees the overlay (with *Program* it would read the card drawn over the game) |
| Camera extension | macOS 26 lists it as "activated waiting for user" until it is allowed in *System Settings → General → Login Items & Extensions → Camera Extensions*. OBS must be in `/Applications`, and OBS must be restarted after the approval ("could not find the virtual camera system process" otherwise) |
| Camera permission | macOS asks once for the app that runs Python (here VS Code); it worked at once, no restart |
| Device index | 2 (0 the built-in camera, 1 an iPhone Continuity camera); 1920x1080 frames |
| Browser Source | URL `http://127.0.0.1:8765/overlay/`, 1920x1080, all else default, above the Media Source |
| obs-websocket | Used read-only to screenshot the program scene for the lag measurement; the client's allow-list refused `GetInputList`, as designed |

## Results (full run, from the countdown)

| Measure | Result |
|---|---|
| Served states | 2,272 over 37.8 min; gap between states median 1.0 s, max 1.6 s, none over 2 s |
| Processing per frame, median / p95 / max | 55 / 119 / 165 ms |
| Served status | live 1,813, idle 373 (before and after the game), unreliable 80 (countdown and unread clocks), stale 6 (single states with no trusted clock) |
| Tier of in-game states | 3 on 1,677 of 1,876 (2 on 47; no probability on 150) |
| Overlay clock against the clock in the OBS picture | 734 paired samples: equal on 491, 1 s behind on 243, never more (mean 0.33 s) |
| Age of the served state when read | median 0.49 s, p95 0.95 s |
| Result | amber, at game second 1789 (API: amber) |
| Mid Boss | amber at 1039 and 1471 (API: amber at 1029 and 1459) |
| Deaths, quick matcher | 53 of 54 API deaths matched, 0 extra confirmed, 6 uncertain; final kills 28-25 (API 28-26) |
| Same matcher on part 1's 1 fps file run | 52 of 54, 0 extra, 8 uncertain |

The quick matcher pairs each confirmed death with an unused API death of the same victim side
dated 3 s before to 12 s after. It is looser than `eval_killfeed.match_kills`, which part 1 used,
so compare these two rows with each other, not with part 1's figures. The OBS path loses nothing
against reading the file directly.

The lag figure is the analyzer's own delay: one frame a second, plus about half a second until
the state is served. The camera adds no delay that a 1 s clock can show. The overlay's own
rendering delay was not measured separately; screenshots of the scene showed the card one second
behind the HUD clock (4:13 against 4:14), as above.

The Browser Source is transparent outside the card in OBS: the game shows around it. At the
default position the card does not cover the top bar, minimap or player HUD, as found earlier in
Chromium.

## First run (joined late)

An earlier run joined the game at 0:43. Its kill count can't be known complete after 30 s of game
time (D38), so it stayed on tier 1, the model without kills, for the whole game. That is the
intended behaviour, but a broadcast that starts the analyzer late gets the weakest model. Its lag
matched the full run (72 samples: 0 s on 38, 1 s on 33). One sample read 27 s against 297 s,
taken while the VOD was rewound; it is left out.

## Not tested

Restarting OBS or the service mid-game (done since: [obs-restart.md](obs-restart.md));
*Refresh browser when scene becomes active*; a production that already uses the virtual camera;
a real live game (the analyzer ran without `--live`, so no pre-game ratings); 720p
([res720.md](res720.md)).

Reproduce (OBS playing the VOD, virtual camera started as above):

    uv run python -m dlns_live.run --source device:2 --serve \
        --db data/live_trial/obs_full.db --fresh

## Again with the current code (2026-12-22, 34b3b23)

Same video and set-up, started by the launcher on the draft screen, current registry, own database, one `kill -9`
at game second 300. A repeat on a known game: it tests the program, not the model.

| | |
|---|---|
| After the kill | number back in 9 s by itself (6.6 s of feed unread), same session, tier 3 kept; the overlay reconnected |
| Tier | 3 on 1,665 of 1,712 predictions, 2 on 45 |
| Win probability against API inputs, 7 snapshots | median 1.4, largest 4.0 points |
| Deaths | 52 of 54 counted, none extra counted, 8 left uncertain |
| Winner, length, match ID from the scoreboard | right (amber, 1,789 s, 107374334) |
| Draft panels | one read about every ten seconds, up to 4.2 s without a new state; no restart by the launcher |
| Background model | 1,711 frames stored, in none of 4,171 polled states |
| Ctrl-C | clean stop |

The two missed deaths (737 and 751 s) fall in one fight in which the game clock could not be read for up to 7 s at a time;
no frame was lost. The Browser Source had to be refreshed by hand once at the start, as the guide says.
