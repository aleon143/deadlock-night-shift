"""One ZIP with everything a broadcast PC needs: program, model, current teams and matches.

    git fetch origin main
    uv run python scripts/make_package.py            # -> data/package/night-shift-live.zip

Only committed files go in, so commit first. Research notes, tests and data stay out.
"""

from __future__ import annotations

import argparse
import subprocess
import zipfile
from pathlib import Path

from dlns_live.config import DATA_ROOT, MODELS_ROOT, PROJECT_ROOT, writable_path

ROOT = "night-shift-live"
CONTENT = ("pyproject.toml", "uv.lock", "src", "overlay", "windows",
           "docs/use/show-day.md", "docs/use/windows-manual-setup.md")  # fmt: skip
REGISTRY = ("games", "series", "teams", "team_aliases", "patches")
LAUNCHER = """@echo off
if exist "%~dp0windows\\SCRIPT.cmd" goto found
echo The other files are missing here. Unpack the whole ZIP first: right-click it, "Extract All".
if not defined CI pause
exit /b 1
:found
"%~dp0windows\\SCRIPT.cmd" %*
"""
START_HERE = """NIGHT SHIFT LIVE WIN PROBABILITY (experimental)

1. Double-click 1-setup.cmd and wait for READY. Needed once.
   Would you rather type every step yourself? docs\\use\\windows-manual-setup.md
2. Set up the scenes in OBS: docs\\use\\show-day.md
3. Start OBS and its virtual camera, then double-click 2-start.cmd.

The guides open in Notepad. Easier to read, with the code, online:
https://github.com/aleon143/deadlock-night-shift/tree/{commit}/live-intelligence

It reads the picture of the OBS Virtual Camera and serves a page that only this PC can open.
It does not upload the picture and does not change OBS. To remove it, delete this folder.

Match data: dlns-stats community project (https://dlns-stats.co.uk) and the Deadlock API.
Not endorsed by Valve.
"""


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=PROJECT_ROOT, check=True, capture_output=True).stdout


def dos(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\n", "\r\n")


def build(out: Path, model: Path, registry_ref: str) -> list[str]:
    commit = git("rev-parse", "HEAD").decode().strip()
    files: dict[str, bytes] = {}
    for name in git("ls-tree", "-r", "-z", "--name-only", "HEAD", *CONTENT).decode().split("\0"):
        if name:
            files[name] = git("show", f"HEAD:./{name}")
            if name.endswith((".cmd", ".ps1")):
                files[name] = dos(files[name].decode()).encode()
    files["models/v6/manifest.json"] = (model / "manifest.json").read_bytes()
    for name in REGISTRY:
        files[f"data/registry/{name}.csv"] = git(
            "show", f"{registry_ref}:data/nightshift/{name}.csv"
        )
    for name, script in (("1-setup.cmd", "setup"), ("2-start.cmd", "start")):
        files[name] = dos(LAUNCHER.replace("SCRIPT", script)).encode()
    files["START HERE.txt"] = dos(START_HERE.format(commit=commit)).encode()
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            z.writestr(f"{ROOT}/{name}", files[name])
    return sorted(files)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(DATA_ROOT / "package" / f"{ROOT}.zip"))
    ap.add_argument("--model", type=Path, default=MODELS_ROOT / "v6")
    ap.add_argument("--registry-ref", default="origin/main")
    args = ap.parse_args()
    if git("status", "--porcelain", "--", ".").strip():
        print("note: uncommitted changes are not in the package")
    out = writable_path(args.out)
    names = build(out, args.model, args.registry_ref)
    print(f"{out}: {len(names)} files, {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
