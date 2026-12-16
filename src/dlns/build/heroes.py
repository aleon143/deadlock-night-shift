"""Pinned hero metadata (``data/assets/heroes.json``).

The build never calls the assets API: hero names can change between game builds, and a build
must give the same database tomorrow. ``tools/refresh_assets.py heroes`` rewrites the pinned
file from ``GET /v1/assets/heroes``; the diff is reviewed like any other data change.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from dlns.build.errors import BuildError

HEROES_ENDPOINT = "https://api.deadlock-api.com/v1/assets/heroes"


class PinnedHero(BaseModel):
    """One hero as pinned. ``image_small_source_url`` is where the portrait lives upstream.

    The image itself is not copied into the repository (use of the art is not cleared yet), so
    the database column ``hero.image_small_url`` (path of a pinned copy) stays NULL for now.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    id: int
    name: str = Field(min_length=1)
    class_name: str = Field(min_length=1)
    image_small_source_url: str | None


class PinnedHeroes(BaseModel):
    """Content of ``data/assets/heroes.json``."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    source: str
    fetched_at: str
    heroes: tuple[PinnedHero, ...]


def pin_heroes(payload: Sequence[dict[str, Any]], fetched_at: str) -> PinnedHeroes:
    """Reduce a ``/v1/assets/heroes`` response to the pinned fields, sorted by hero id.

    Every hero is kept, including disabled and unreleased ones: old matches can feature heroes
    that are no longer selectable, and a missing hero would fail the build.
    """
    heroes = [
        PinnedHero(
            id=hero["id"],
            name=hero["name"],
            class_name=hero["class_name"],
            image_small_source_url=hero.get("images", {}).get("icon_image_small_webp"),
        )
        for hero in payload
    ]
    return PinnedHeroes(
        source=HEROES_ENDPOINT,
        fetched_at=fetched_at,
        heroes=tuple(sorted(heroes, key=lambda h: h.id)),
    )


def load_pinned_heroes(path: Path) -> tuple[PinnedHero, ...]:
    """Read the pinned heroes; a missing, malformed or ambiguous file stops the build."""
    try:
        pinned = PinnedHeroes.model_validate_json(path.read_bytes())
    except (OSError, ValidationError) as exc:
        raise BuildError(f"cannot read pinned heroes {path}: {exc}") from exc
    ids = [hero.id for hero in pinned.heroes]
    if len(ids) != len(set(ids)):
        raise BuildError(f"pinned heroes {path} list a hero id twice")
    return pinned.heroes
