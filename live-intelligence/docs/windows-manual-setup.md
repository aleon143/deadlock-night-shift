# Manual setup on Windows

For anyone who would rather not run our setup script. You type every command yourself and can see
what it does. It takes about 15 minutes, most of it downloading.

**What this program does**

- It reads the picture of the OBS Virtual Camera and shows a win probability on a page that only this
  PC can open (`127.0.0.1`). OBS shows that page as an overlay.
- It does not upload the picture, does not change OBS settings, and does not start with Windows.
- Everything it needs is in one folder. All of its code is public:
  <https://github.com/aleon143/deadlock-night-shift/tree/research/live-intelligence/live-intelligence>

## Step 1: Install two common programs

| Program | What it is for | Where to get it |
|---|---|---|
| uv | installs Python and its packages, for this project only | in PowerShell: `winget install --id astral-sh.uv -e` |
| Visual C++ runtime, from Microsoft | needed to read text in the picture | <https://aka.ms/vs/17/release/vc_redist.x64.exe> ("already installed" is fine) |

Then **close PowerShell and open it again**, so that it finds uv. (Start menu, type `PowerShell`, Enter.
"Run as administrator" is not needed.) This should print a version number:

```powershell
uv --version
```

## Step 2: Unpack the program

Unpack `night-shift-live.zip` into your user folder (right-click → *Extract All*), so that there is a folder
`night-shift-live` with `START HERE.txt` directly in it. Go into it:

```powershell
cd $HOME\night-shift-live
```

**Type all the following commands in this folder.**

*Rather take the code from GitHub yourself? Download
[this ZIP](https://github.com/aleon143/deadlock-night-shift/archive/refs/heads/research/live-intelligence.zip), copy the
folder `live-intelligence` out of it to `night-shift-live`, and put the model file you were given at
`models\v6\manifest.json`.*

## Step 3: Install Python and its packages

They go into the folder `.venv` in this folder, at the exact versions listed in `uv.lock`:

```powershell
uv sync --locked --no-dev
```

## Step 4: Get the current teams and matches

**Repeat this step before every show.** It downloads five small public tables from GitHub into `data\registry`:

```powershell
mkdir data\registry -Force
foreach ($name in 'games', 'series', 'teams', 'team_aliases', 'patches') { curl.exe -fsS -o "data\registry\$name.csv" "https://raw.githubusercontent.com/aleon143/deadlock-night-shift/main/data/nightshift/$name.csv" }
```

## Step 5: Check it

Start OBS and click **Start Virtual Camera**. Then:

```powershell
$env:DLNS_REGISTRY_DIR = "$PWD\data\registry"
uv run --locked --no-dev python -m dlns_live.live --source obs --check
```

Every line should say `ok`. (`warn` about a picture that does not move is fine while nothing plays.)

## Step 6: Start it

The same without `--check`:

```powershell
$env:DLNS_REGISTRY_DIR = "$PWD\data\registry"
uv run --locked --no-dev python -m dlns_live.live --source obs
```

When it says `running`, open <http://127.0.0.1:8765/debug/> to see what it reads. **Ctrl-C** stops it.

- Practising with a recording? Add `--db data\practice.sqlite` at the end.
- Closed by accident during a game? Within 30 minutes, start it again with `--resume` at the end.

Now set up the scenes in OBS and test: [show-day.md](show-day.md), from "A clean game scene" on. Where it
says `2-start.cmd`, use steps 4 and 6 instead.

## If a command does not work

| Message | What to do |
|---|---|
| `uv` "is not recognized" | Close PowerShell and open it again. Still there: repeat step 1 |
| `winget` "is not recognized" | Install uv from its own page: <https://docs.astral.sh/uv/getting-started/installation/> |
| `cannot find path` in step 2 | The folder is inside another one of the same name, or not in your user folder |
| `model: none found` | `models\v6\manifest.json` is missing |
| `FAIL text` | Install the Visual C++ runtime from step 1 |
| `no OBS Virtual Camera found` | Restart OBS and click *Start Virtual Camera* once |
| `port 8765 is in use` | It is already running in another window: close that one |

## Remove it

Stop the program and delete the folder `night-shift-live`. uv and the Visual C++ runtime can be removed under
*Settings → Apps*. uv also keeps Python and downloaded packages; to delete those first, type `uv cache clean` and
`uv python uninstall --all`.
