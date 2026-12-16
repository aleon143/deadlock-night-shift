"""Display references (player, hero, team, event, patch) shared by every page.

Each lookup table is read once per export, so the pages ask for references by id without
joining the same tables again in every query.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

import duckdb

from dlns.export.common import JsonObject, maybe

#: Where the build may pin current Steam names: a JSON object ``{"<account_id>": "<name>"}``.
STEAM_NAMES_PATH = Path("data/assets/steam_names.json")


def load_steam_names(path: Path) -> dict[int, str]:
    """Read the pinned Steam names, or nothing when the file is absent.

    Steam names are only a fallback for players without a curated handle (plan section 18), so a
    missing file is normal; a malformed one is an error, because it would silently rename
    players.
    """
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: expected an object of account id to name")
    names: dict[int, str] = {}
    for key, name in raw.items():
        if not (isinstance(key, str) and key.isdigit() and isinstance(name, str)):
            raise ValueError(f"{path}: bad entry {key!r}: {name!r}")
        if name.strip():
            names[int(key)] = name.strip()
    return names


class Refs:
    """Reference objects keyed by id, read from the curated and derived tables."""

    def __init__(self, con: duckdb.DuckDBPyConnection, steam_names: Mapping[int, str]) -> None:
        self._handles: dict[int, str] = dict(
            con.execute("SELECT account_id, handle FROM player WHERE handle IS NOT NULL").fetchall()
        )
        self._steam_names = dict(steam_names)
        self._heroes: dict[int, tuple[str, str | None]] = {
            hero_id: (name, portrait)
            for hero_id, name, portrait in con.execute(
                "SELECT hero_id, name, image_small_url FROM hero"
            ).fetchall()
        }
        self._teams: dict[str, str] = dict(
            con.execute("SELECT team_id, display_name FROM team").fetchall()
        )
        self._events: dict[str, str] = dict(
            con.execute("SELECT event_id, name FROM event").fetchall()
        )
        self._patches: dict[str, str] = dict(
            con.execute("SELECT patch_id, label FROM patch").fetchall()
        )

    def player(self, account_id: int) -> JsonObject:
        """Curated handle, else pinned Steam name, else the account id as text."""
        if account_id in self._handles:
            return _player(account_id, self._handles[account_id], "curated")
        if account_id in self._steam_names:
            return _player(account_id, self._steam_names[account_id], "steam")
        return _player(account_id, str(account_id), "account_id")

    def hero(self, hero_id: int) -> JsonObject:
        """Hero name and pinned portrait path (``null`` = text only)."""
        name, portrait = self._heroes[hero_id]
        return {"hero_id": hero_id, "name": name, "portrait": portrait}

    def team(self, team_id: str | None) -> JsonObject | None:
        """Team reference, or ``None`` when the team is unknown."""
        if team_id is None:
            return None
        return {"team_id": team_id, "name": self._teams[team_id]}

    def event(self, event_id: str) -> JsonObject:
        """Event reference."""
        return {"event_id": event_id, "name": self._events[event_id]}

    def patch(self, patch_id: str | None) -> JsonObject:
        """Maybe-patch: ``null`` means the match predates every known patch."""
        ref = None if patch_id is None else {"patch_id": patch_id, "label": self._patches[patch_id]}
        return maybe(ref, "patch_unknown")


def _player(account_id: int, name: str, source: str) -> JsonObject:
    return {"account_id": account_id, "name": name, "name_source": source}
