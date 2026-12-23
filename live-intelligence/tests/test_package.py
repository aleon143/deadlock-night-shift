"""The ZIP for the broadcast PC holds what a run needs and nothing private or unrelated."""

import importlib.util
import zipfile

import pytest

from dlns_live.config import PROJECT_ROOT

spec = importlib.util.spec_from_file_location(
    "make_package", PROJECT_ROOT / "scripts" / "make_package.py"
)
make_package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_package)


def test_the_package_is_complete_and_small(tmp_path, monkeypatch):
    real = make_package.git
    # The registry comes from another branch, which a shallow checkout does not have.
    monkeypatch.setattr(
        make_package, "git", lambda *a: b"match_id\n" if "origin/main:" in a[-1] else real(*a)
    )
    (tmp_path / "manifest.json").write_text("{}")
    out = tmp_path / "p.zip"
    make_package.build(out, tmp_path, "origin/main")
    with zipfile.ZipFile(out) as z:
        names = {n.removeprefix("night-shift-live/") for n in z.namelist()}
        setup = z.read("night-shift-live/1-setup.cmd")
    assert {
        "START HERE.txt",
        "1-setup.cmd",
        "2-start.cmd",
        "uv.lock",
        "models/v6/manifest.json",
        "data/registry/games.csv",
        "docs/use/show-day.md",
        "windows/start.ps1",
        "src/dlns_live/live.py",
        "overlay/index.html",
    } <= names
    assert setup.startswith(b"@echo off\r\n")
    unexpected = [n for n in names if n.startswith(("tests/", "data/live", "docs/re"))]
    assert not unexpected


def test_a_missing_model_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        make_package.build(tmp_path / "p.zip", tmp_path / "none", "HEAD")
