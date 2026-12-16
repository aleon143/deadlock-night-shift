"""Pinned Steam display names (``data/assets/steam_names.json``), the fallback player name.

Display name precedence (docs/schema.md, ``player_ref.name_source``): the curated handle from
``players.csv`` wins, then the pinned Steam name, then the account id. Steam names are the
*current* persona names at refresh time, not the names used in a match, which is why curated
handles win. Only ``personaname`` is pinned: the endpoint also returns real names, country
codes, avatars and friend lists, which are personal data the site has no use for.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from dlns.build.errors import BuildError

STEAM_PROFILES_ENDPOINT = "https://api.deadlock-api.com/v1/players/steam"

MAX_IDS_PER_REQUEST = 1000
"""Largest ``account_ids`` list the endpoint accepts (docs/research/deadlock-api.md §2b)."""


class PinnedSteamNames(BaseModel):
    """Content of ``data/assets/steam_names.json``; ``names`` maps account id to persona name."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    source: str
    fetched_at: str
    names: dict[str, str]


def pin_steam_names(profiles: Iterable[Mapping[str, Any]], fetched_at: str) -> PinnedSteamNames:
    """Keep account id and persona name of each profile; blank names are left out.

    An account without a usable name is simply absent, so readers fall back to the account id.
    """
    names = {
        int(profile["account_id"]): str(profile["personaname"]).strip()
        for profile in profiles
        if str(profile.get("personaname") or "").strip()
    }
    return PinnedSteamNames(
        source=STEAM_PROFILES_ENDPOINT,
        fetched_at=fetched_at,
        names={str(account_id): names[account_id] for account_id in sorted(names)},
    )


def load_steam_names(path: Path) -> dict[int, str]:
    """Account id → pinned Steam name, for the export step.

    A missing file is not an error: names are optional decoration and every reader has the
    account-id fallback. A file that exists but does not parse is an error, because silently
    dropping every name would look like a data change.
    """
    if not path.is_file():
        return {}
    try:
        pinned = PinnedSteamNames.model_validate_json(path.read_bytes())
        return {int(account_id): name for account_id, name in pinned.names.items()}
    except (OSError, ValidationError, ValueError) as exc:
        raise BuildError(f"cannot read pinned Steam names {path}: {exc}") from exc
