# OBS and overlay reference

Setting up for a show? Follow [show-day.md](show-day.md). This page has the details: overlay options, what the
card's messages mean, and starting without the Windows scripts (on a Mac, for example).

## The Browser source

| Setting | Value |
|---|---|
| URL | `http://127.0.0.1:8765/overlay/` |
| Width, height | 1920, 1080. Other canvas size: keep these and use *Transform → Fit to screen* |
| Refresh browser when scene becomes active | on |
| Everything else | leave as it is |

Put it above the game. Everything around the card is transparent.

### Options

Add them to the address, for example `http://127.0.0.1:8765/overlay/?pos=lower&compact=1&scale=0.85`.

| Option | Values | Without it | Effect |
|---|---|---|---|
| `pos` | `mr` `ml` `tr` `tl` `br` `bl` `bc` `tc` `lower` | `mr` | Where the card is: first letter top, middle, bottom; second left, centre, right. `lower` is a strip at the bottom |
| `scale` | 0.4 to 3 | 1 | Size |
| `x`, `y` | pixels | 24 | Distance from the edges |
| `theme` | `dark` `light` `contrast` | `dark` | Colours |
| `compact` | `1` | off | Only names, percentages and bar |
| `events` | `0` | shown | Hide the event list |
| `graph` | `0` | shown | Hide the graph |
| `experimental` | `0` | shown | Hide the "Experimental" label |
| `autohide` | `1` | off | Hide the card while no game is on |
| `demo` | `1` | off | Made-up data, to try the layout |
| `bg` | `dark` `bright` | none | A background, to look at the card in a normal browser. Never on air |

### What the card says

When it is unsure, the number goes away:

| Message | Meaning |
|---|---|
| Waiting for match | No game on the picture it reads: before a game, in the draft, or the virtual camera is off or shows another scene |
| Game over | The result was read |
| Replay, Paused | The broadcast shows a replay, or the game is paused |
| Calculating | The game clock could not be read for more than 2 seconds. Until then the last number stays |
| Reading unreliable | The clock is not confirmed yet (countdown), or team names and match ID contradict each other. `http://127.0.0.1:8765/debug/` says which |
| Signal lost | The game clock could not be read for 5 seconds, as in a long fight or the countdown of a later game, or no picture arrives |
| Disconnected | The program is not running. The card comes back by itself |
| No kill count | It missed part of this game, so it goes on without the number of kills |

## The picture it reads

*Start Virtual Camera* in OBS, with output type **Scene** and a scene that has the game **without** the overlay.
Otherwise it would read its own card.

On a Mac the first time: OBS must be in Applications; allow its camera under *System Settings → General → Login Items &
Extensions → Camera Extensions*; quit and reopen OBS; allow the camera for the app you type the commands in.

## Start it by hand

On Windows the scripts do this; see [windows-manual-setup.md](windows-manual-setup.md). On a Mac, in the folder
`live-intelligence`:

### Before a show

Get the current teams and matches:

```sh
mkdir -p data/registry
for name in games series teams team_aliases patches; do
  curl -fsS -o data/registry/$name.csv \
    https://raw.githubusercontent.com/aleon143/deadlock-night-shift/main/data/nightshift/$name.csv
done
export DLNS_REGISTRY_DIR=$PWD/data/registry
```

### Start

```sh
uv run python -m dlns_live.live --source device:2 --check     # only check
uv run python -m dlns_live.live --source device:2             # check, start, keep running
```

The number after `device:` depends on your cameras: try 0, 1, 2 with `--check`, then look at the debug page to see that it
is the OBS picture. (On Windows, `--cameras` lists them.)

It starts nothing if a check says `FAIL`. If the analyzer crashes or hangs it is started again by itself and goes on with
the same game. Ctrl-C stops everything.

| Add | For |
|---|---|
| `--resume` | Going on with the last session, within 30 minutes of closing it |
| `--db data/practice.sqlite` | Practising with a recording, kept apart from real shows |

## If something is wrong

The table in [show-day.md](show-day.md#if-something-is-wrong) comes first. Beyond it:

| What you see | What to do |
|---|---|
| Black box instead of transparency | Remove `bg=` from the address, and set *Custom CSS* back to its default |
| Card covers something | `pos`, `x`, `y`, `scale` or `compact=1` |
| Empty after OBS was opened before the program | Refresh the Browser source |
| `nothing to resume` | Start without `--resume` |
| "Could not find the virtual camera system process" (Mac) | The first-time steps above, then restart OBS |

What was tested in OBS and other ways to feed the picture: [../history/obs-notes.md](../history/obs-notes.md).
