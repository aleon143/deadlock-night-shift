# Running on Windows

**Status (2026-12-22).** The same code runs on macOS and Windows. The automated tests pass on
Windows on GitHub's machines (`.github/workflows/live-intelligence.yml`), including one that
starts the real launcher on a live stream, kills the analyzer, sees it come back on the same
session and stops everything cleanly. **Never tried on a Windows PC:** OBS, its Virtual Camera,
the overlay in OBS, a whole game, and speed. Do the test below before using it for a broadcast.

## What differs from macOS

| | macOS | Windows |
|---|---|---|
| Match ID, team names, scoreboard | Apple Vision | RapidOCR, on the processor, no download at start ([comparison](reports/text-readers.md)) |
| Everything else that is read | our own readers | the same |
| Camera | AVFoundation | DirectShow, which is where OBS puts its Virtual Camera |
| Video files and streams | hardware decoding | software decoding |
| Stopping a hanging analyzer | process group | `taskkill` and a job object |

On macOS `--reader portable` uses the Windows reader for `dlns_live.run`.

## Set up

[show-day.md](show-day.md) is the checklist for the broadcast PC. In short: the folder `v6` from the Mac
(`live-intelligence/models/`; models are not in Git) goes into Downloads, then in PowerShell

```powershell
irm https://raw.githubusercontent.com/aleon143/deadlock-night-shift/research/live-intelligence/live-intelligence/windows/setup.ps1 | iex
```

does the setup ([the same by hand](windows-manual-setup.md)): it installs what is missing (Git, uv, Microsoft's Visual C++ runtime, which the text reader needs),
downloads the project into the user folder and fetches the current teams and matches. GitHub's Windows machine runs
this same script on every change. `windows\start.cmd` starts a show; it updates teams and matches, and finds
the OBS camera by its name (`--source obs`).

## The test on a real PC (about an hour)

1. In OBS, play a recorded broadcast full screen as a media source. *Start Virtual Camera*, with
   output type **Source** and that media source.
2. `uv run python -m dlns_live.live --cameras` lists the cameras with their numbers.
3. `uv run python -m dlns_live.live --source device:<n> --check`: every line should say `ok`.
4. The same without `--check`. Open the debug address it prints: it must show the game picture,
   not a webcam. Add the overlay address in OBS as a Browser Source, 1920x1080.
5. Let a whole game run, from its **draft screen** to the **scoreboard** after it: those are the
   slowest things to read. The launcher must not print `starting it again` at any time. Compare clock, souls and kills on the card with the
   picture, and look at the processor load in Task Manager with OBS running.
6. In Task Manager end the `python.exe` that uses the most processor time. The card must come
   back by itself with the same kills.
7. Stop the Virtual Camera for 8 seconds and start it again: the card must go on.
8. Press Ctrl-C. No `python.exe` or `ffmpeg` of ours may be left in Task Manager. Start it again
   at once, with the overlay still open in OBS: the port must be free.
9. Close the PowerShell window. Again nothing of ours may be left, and the same command with
   `--resume` must go on with the game.

Write down the times of steps 6 and 7, the processor load, and anything the launcher printed.
