"""Offline tests of the Steam names guard in tools/refresh_assets.py (Codex phase 6 r1 #2).

On a checkout without the archive the refresh finds almost no accounts; it must refuse rather
than replace the pinned names with an empty or shrunken file.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "tools_refresh_assets", Path(__file__).resolve().parents[1] / "tools" / "refresh_assets.py"
)
assert _SPEC is not None
assert _SPEC.loader is not None
ra = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ra
_SPEC.loader.exec_module(ra)

PINNED = {"source": "test", "fetched_at": "2026-12-18T00:00:00Z", "names": {"11": "a", "22": "b"}}


class _NoNetwork:
    """A client that fails the test if the refresh reaches the network."""

    def get(self, *args: Any, **kwargs: Any) -> Any:
        raise AssertionError("the guard must stop the refresh before any request")


@pytest.fixture
def target(tmp_path: Path) -> Path:
    path = tmp_path / "steam_names.json"
    path.write_text(json.dumps(PINNED), encoding="utf-8")
    return path


def _refresh(
    monkeypatch: pytest.MonkeyPatch, target: Path, accounts: list[int], **kwargs: Any
) -> str:
    monkeypatch.setattr(ra, "_account_ids", lambda registry, archive: accounts)
    result: str = ra.refresh_steam_names(
        _NoNetwork(), Path("registry"), Path("archive"), target, **kwargs
    )
    return result


def test_refuses_when_no_account_is_found(monkeypatch: pytest.MonkeyPatch, target: Path) -> None:
    with pytest.raises(ra.RefreshError, match="pull the archive"):
        _refresh(monkeypatch, target, [], allow_shrink=True)
    assert json.loads(target.read_text(encoding="utf-8")) == PINNED


def test_refuses_to_drop_pinned_accounts(monkeypatch: pytest.MonkeyPatch, target: Path) -> None:
    with pytest.raises(ra.RefreshError, match="1 accounts with a pinned name"):
        _refresh(monkeypatch, target, [11, 33])
    assert json.loads(target.read_text(encoding="utf-8")) == PINNED


def test_allow_shrink_lets_the_refresh_through(
    monkeypatch: pytest.MonkeyPatch, target: Path
) -> None:
    profiles = [{"account_id": 11, "personaname": "a2"}]
    monkeypatch.setattr(ra, "_get", lambda client, url, params=None: profiles)
    monkeypatch.setattr(ra, "pin_steam_names", lambda rows, now: _Pinned({"11": "a2"}))
    written: list[Any] = []
    monkeypatch.setattr(ra, "_write_pinned", lambda path, pinned: written.append(pinned))
    message = _refresh(monkeypatch, target, [11], allow_shrink=True)
    assert written
    assert "1 of 1 accounts" in message


def test_main_exits_nonzero_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, target: Path
) -> None:
    monkeypatch.setattr(ra, "_account_ids", lambda registry, archive: [])
    code = ra.main(["steam-names", "--assets", str(tmp_path)])
    assert code == 1
    assert json.loads(target.read_text(encoding="utf-8")) == PINNED


class _Pinned:
    def __init__(self, names: dict[str, str]) -> None:
        self.names = names


@pytest.mark.parametrize(
    ("profiles", "lost"),
    [
        ([], 2),  # an empty successful answer
        ([{"account_id": 11, "personaname": "a2"}], 1),  # a partial answer
        ([{"account_id": 11, "personaname": "a2"}, {"account_id": 22, "personaname": " "}], 1),
    ],
)
def test_refuses_an_answer_that_drops_pinned_names(
    monkeypatch: pytest.MonkeyPatch, target: Path, profiles: list[dict[str, Any]], lost: int
) -> None:
    monkeypatch.setattr(ra, "_get", lambda client, url, params=None: profiles)
    with pytest.raises(ra.RefreshError, match=f"drop {lost} pinned names"):
        _refresh(monkeypatch, target, [11, 22])
    assert json.loads(target.read_text(encoding="utf-8")) == PINNED


def test_a_complete_answer_is_written(monkeypatch: pytest.MonkeyPatch, target: Path) -> None:
    profiles = [
        {"account_id": 11, "personaname": "a2"},
        {"account_id": 22, "personaname": "b"},
        {"account_id": 33, "personaname": "c"},
    ]
    monkeypatch.setattr(ra, "_get", lambda client, url, params=None: profiles)
    message = _refresh(monkeypatch, target, [11, 22, 33])
    assert "3 of 3 accounts" in message
    assert json.loads(target.read_text(encoding="utf-8"))["names"] == {
        "11": "a2",
        "22": "b",
        "33": "c",
    }
