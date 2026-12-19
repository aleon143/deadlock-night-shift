"""Display references (player, hero, team, event, patch) shared by every page.

Each lookup table is read once per export, so the pages ask for references by id without
joining the same tables again in every query.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import duckdb

from dlns.export.common import JsonObject, maybe
from dlns.export.hero_art import HeroArt
from dlns.export.team_logos import TeamLogos

#: Where ``tools/refresh_assets.py steam-names`` pins Steam names (format owned by
#: :mod:`dlns.build.steam_names`, which also reads it).
STEAM_NAMES_PATH = Path("data/assets/steam_names.json")


class Refs:
    """Reference objects keyed by id, read from the curated and derived tables."""

    def __init__(
        self,
        con: duckdb.DuckDBPyConnection,
        steam_names: Mapping[int, str],
        hero_art: HeroArt | None = None,
        team_logos: TeamLogos | None = None,
    ) -> None:
        self._handles: dict[int, str] = dict(
            con.execute("SELECT account_id, handle FROM player WHERE handle IS NOT NULL").fetchall()
        )
        self._steam_names = dict(steam_names)
        self._hero_art = hero_art or HeroArt()
        self._team_logos = team_logos or TeamLogos()
        self._heroes: dict[int, str] = dict(
            con.execute("SELECT hero_id, name FROM hero").fetchall()
        )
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
        """Hero name and the site-relative path of its pinned portrait (``null`` = text only)."""
        return {
            "hero_id": hero_id,
            "name": self._heroes[hero_id],
            "portrait": self._hero_art.portrait(hero_id),
        }

    def hero_art(self, hero_id: int) -> JsonObject:
        """Card, background and accent of a hero page (:meth:`HeroArt.banner`)."""
        return self._hero_art.banner(hero_id)

    def team(self, team_id: str | None) -> JsonObject | None:
        """Team reference with the path of its pinned logo (``null`` = letter badge)."""
        if team_id is None:
            return None
        return {
            "team_id": team_id,
            "name": self._teams[team_id],
            "logo": self._team_logos.logo(team_id),
        }

    def team_name(self, team_id: str) -> str:
        """Display name of a known team."""
        return self._teams[team_id]

    def event(self, event_id: str) -> JsonObject:
        """Event reference."""
        return {"event_id": event_id, "name": self._events[event_id]}

    def patch(self, patch_id: str | None) -> JsonObject:
        """Maybe-patch: ``null`` means the match predates every known patch."""
        ref = None if patch_id is None else {"patch_id": patch_id, "label": self._patches[patch_id]}
        return maybe(ref, "patch_unknown")


def _player(account_id: int, name: str, source: str) -> JsonObject:
    return {"account_id": account_id, "name": name, "name_source": source}
