# Windows: what is tested, and how the ZIP is made

Setting up a PC? Follow [show-day.md](show-day.md).

## Status (2026-12-22)

| | |
|---|---|
| Tested automatically on GitHub's Windows machine, on every change | Building the ZIP; setup from it, up to loading the model and every reader, in a folder with an accent and a space; the commands of the manual guide, up to the missing camera; the code tests; restart after a crash |
| **Not yet tested on a real Windows PC** | OBS and its virtual camera, the overlay in OBS, a whole game, speed. The checklist's [test](show-day.md#once-test-it-with-a-recording-about-two-hours) covers these |

## Make the ZIP

```sh
git fetch origin main                       # for the current teams and matches
uv run python scripts/make_package.py       # -> data/package/night-shift-live.zip
```

It contains the program, the model from `models/v6`, the team list and the guides. Only committed files go in.
The reader for picks and bans is left out: it needs 4.7 MB of hero art, and nothing on the overlay uses it.
`1-setup.cmd` installs uv and Microsoft's Visual C++ runtime if they are missing, then Python and the packages.
`2-start.cmd` updates teams and matches, finds the OBS camera by name and starts.

## Differences from a Mac

| | Mac | Windows |
|---|---|---|
| Match ID, team names, scoreboard | Apple Vision | RapidOCR ([comparison](../reports/text-readers.md)) |
| All other readings | our own readers | the same |
| Camera | AVFoundation | DirectShow |
| Video files | hardware decoding | software decoding |

To try the Windows reader on a Mac: `--reader portable` with `dlns_live.run`.

## Extra checks for a developer

After the test in the checklist, on the same PC:

1. Stop the virtual camera for 8 seconds and start it again: the card goes on.
2. Ctrl-C: no `python.exe` or `ffmpeg` of ours is left in Task Manager, and it can be started again at once.
3. Close the black window: again nothing is left, and `-Resume` goes on with the game.
