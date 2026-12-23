# Night Shift live win probability (experimental)

Watches a Deadlock Night Shift broadcast in OBS, reads the match state off the screen, and shows each
team's chance of winning as an overlay.

![The overlay in its states](docs/images/overlay-states.png)

## Use it on a broadcast PC (Windows)

You need OBS with a 1920x1080 canvas and the file `night-shift-live.zip`, which holds the program and the model
(no public download yet: ask the project's owner).

1. Unpack it and double-click `1-setup.cmd` ([or do every step by hand](docs/use/windows-manual-setup.md)).
2. Follow the [checklist](docs/use/show-day.md): OBS scenes, one test with a recording, show day, and what to do if
   something goes wrong.

It reads the OBS Virtual Camera and serves a page that only that PC can open. It does not upload the picture and does
not change OBS. **Status:** tested with OBS on a Mac; on Windows only by automated tests so far
([details](docs/use/windows.md)).

## Find your way

| I want to | Go to |
|---|---|
| Run it at a show | [Checklist](docs/use/show-day.md) |
| Set it up without scripts | [Manual setup](docs/use/windows-manual-setup.md) |
| Move or restyle the overlay | [Overlay options](docs/use/obs.md#options) |
| Understand how it works | [One-page explanation](docs/how-it-works/README.md) |
| Know how far to trust the number | [Accuracy and limits](docs/how-it-works/accuracy.md) |
| See what is done and what is next | [Status](docs/project/status.md) |
| Work on the code | [Development](docs/development.md) |
| Find anything else | [All documents](docs/README.md) |

| Folder | What is in it |
|---|---|
| `windows/` | Setup and start scripts for the broadcast PC |
| `overlay/` | The page OBS shows |
| `src/dlns_live/` | The program |
| `scripts/` | Making the ZIP, and the measurements behind the reports |
| `tests/` | Automated tests |
| `docs/` | All documents |

This is a research branch of the [Night Shift Stats](https://github.com/aleon143/deadlock-night-shift) repository. It works on its
own and changes nothing in the dashboard.

## Credits

Match data: [dlns-stats](https://dlns-stats.co.uk) ([source](https://github.com/Jonesyboy07/dlns-stats-site)) community
project for Night Shift games, and the [Deadlock API](https://deadlock-api.com). Not endorsed by Valve; Deadlock and
its art are Valve's.
