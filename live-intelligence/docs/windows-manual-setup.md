# Manual setup on Windows

For anyone who would rather not run our setup script. You type every command yourself and can see
what it does. It takes about 15 minutes, most of it downloading.

**What this program does**

- It reads the picture of the OBS Virtual Camera and shows a win probability on a page that only this
  PC can open (`127.0.0.1`). OBS shows that page as an overlay.
- It does not upload the picture, does not change OBS settings, and does not start with Windows.
- It is a normal folder in your user folder. All of its code is public:
  <https://github.com/aleon143/deadlock-night-shift/tree/research/live-intelligence/live-intelligence>

## Step 1: Install three common programs

| Program | What it is for | Where to get it |
|---|---|---|
| Git | downloads the project and its team list | <https://git-scm.com/download/win> (keep all the default choices) |
| uv | installs Python and its packages for this project only | in PowerShell: `winget install --id astral-sh.uv -e` |
| Visual C++ runtime, from Microsoft | needed to read text in the picture | <https://aka.ms/vs/17/release/vc_redist.x64.exe> ("already installed" is fine) |

Then **close PowerShell and open it again**, so that it finds the new programs. (Start menu, type
`PowerShell`, Enter. "Run as administrator" is not needed.)

Check them. Each line should print a version number:

```powershell
git --version
uv --version
```

## Step 2: Download the project

This makes the folder `deadlock-night-shift` in your user folder:

```powershell
cd $HOME
git clone --branch research/live-intelligence https://github.com/aleon143/deadlock-night-shift.git
cd deadlock-night-shift\live-intelligence
```

**Type all the following commands in this folder.** In a new PowerShell window, go there first:
`cd $HOME\deadlock-night-shift\live-intelligence`

## Step 3: Install the Python packages

They go into the folder `.venv` inside the project, at the exact versions listed in `uv.lock`:

```powershell
uv sync --locked
```

## Step 4: Add the model

You received a folder `v6` with one small text file, `manifest.json`. Put the folder into **Downloads**,
then copy the file into the project:

```powershell
mkdir models\v6 -Force
copy $HOME\Downloads\v6\manifest.json models\v6\
```

## Step 5: Get the current teams and matches

**Repeat this step before every show.** It downloads the list from the project's main page on GitHub and
unpacks it into `data\registry`:

```powershell
git fetch origin main
mkdir data\registry -Force
git -C .. archive -o live-intelligence\data\registry.tar FETCH_HEAD data/nightshift
tar -xf data\registry.tar -C data\registry
```

## Step 6: Check it

Start OBS and click **Start Virtual Camera**. Then:

```powershell
$env:DLNS_REGISTRY_DIR = "$PWD\data\registry\data\nightshift"
uv run --locked python -m dlns_live.live --source obs --check
```

Every line should say `ok`. (`warn` about a picture that does not move is fine while nothing plays.)

## Step 7: Start it

The same without `--check`:

```powershell
$env:DLNS_REGISTRY_DIR = "$PWD\data\registry\data\nightshift"
uv run --locked python -m dlns_live.live --source obs
```

When it says `running`, open <http://127.0.0.1:8765/debug/> to see what it reads. **Ctrl-C** stops it.

- Practising with a recording? Add `--db data\practice.sqlite` at the end.
- Closed by accident during a game? Within 30 minutes, start it again with `--resume` at the end.

Now set up the scenes in OBS and test: [show-day.md](show-day.md), from "A clean game scene" on. Where it
says `start.cmd`, use steps 5 and 7 instead.

## If a command does not work

| Message | What to do |
|---|---|
| `git` or `uv` "is not recognized" | Close PowerShell and open it again. Still there: repeat step 1 |
| `winget` "is not recognized" | Install uv from its own page: <https://docs.astral.sh/uv/getting-started/installation/> |
| `cannot find path ... manifest.json` | The folder `v6` is not in Downloads, or is inside another folder there |
| `FAIL text` | Install the Visual C++ runtime from step 1 |
| `no OBS Virtual Camera found` | Restart OBS and click *Start Virtual Camera* once |
| `port 8765 is in use` | It is already running in another window: close that one |

## Remove it

Stop the program and delete the folder `deadlock-night-shift` in your user folder. Git, uv and the Visual C++
runtime can be removed under *Settings → Apps*. uv also keeps downloaded packages; to delete those first, type
`uv cache clean`.
