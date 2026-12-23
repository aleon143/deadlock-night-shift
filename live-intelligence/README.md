# Night Shift live win probability (experimental)

Watches a Deadlock Night Shift broadcast in OBS, reads the match state off the screen, and shows each
team's chance of winning as an overlay.

![The overlay in its states](docs/images/overlay-states.png)

## Use it on a broadcast PC (Windows)

You need OBS with a 1920x1080 canvas and the file `night-shift-live.zip`, which holds the program and the model.

1. Unpack it and double-click `1-setup.cmd` ([or do every step by hand](docs/windows-manual-setup.md)).
2. Follow the [checklist](docs/show-day.md): OBS scenes, one test with a recording, show day, and what to do if
   something goes wrong.

It reads the OBS Virtual Camera and serves a page that only that PC can open. It does not upload the picture and does
not change OBS. **Status:** tested with OBS on a Mac; on Windows only by automated tests so far
([details](docs/windows.md)).

**How good is it?** The number is an estimate. It is weakest in the first ten minutes, and sometimes the favourite
loses. [How the model was measured](docs/model.md) and [how well the screen is read](docs/reports/cv-eval.md).

## For developers

[docs/development.md](docs/development.md) has setup, commands and a map of the code;
[docs/README.md](docs/README.md) lists all documents. This is a research branch of the dashboard repository, independent
of the dashboard: it only reads its registry and match archive, and is not merged.

## Credits

Match data: [dlns-stats](https://dlns-stats.co.uk) ([source](https://github.com/Jonesyboy07/dlns-stats-site)) community
project for Night Shift games, and the [Deadlock API](https://deadlock-api.com). Not endorsed by Valve; Deadlock and
its art are Valve's.
