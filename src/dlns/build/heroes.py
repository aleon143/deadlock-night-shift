"""Pinned hero metadata (``data/assets/heroes.json``).

The build never calls the assets API: hero names can change between game builds, and a build
must give the same database tomorrow. ``tools/refresh_assets.py heroes`` rewrites the pinned
file from ``GET /v1/assets/heroes``; the diff is reviewed like any other data change. The art
itself (Valve's, served by deadlock-api) is pinned next to it by ``refresh_assets.py hero-images``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from dlns.build.errors import BuildError

HEROES_ENDPOINT = "https://api.deadlock-api.com/v1/assets/heroes"


#: File of each kind of pinned art inside ``data/assets/heroes/<hero_id>/``, and the field of
#: :class:`PinnedHero` holding its upstream address. The export serves the same file names.
HERO_IMAGE_FILES = {
    "portrait": "portrait.webp",
    "card": "card.webp",
    "background": "background.webp",
}
HERO_IMAGE_SOURCES = {
    "portrait": "image_small_source_url",
    "card": "image_card_source_url",
    "background": "image_background_source_url",
}

#: The accent colour as the site takes it: ``#RRGGBB``.
ACCENT_PATTERN = r"^#[0-9A-Fa-f]{6}$"


class PinnedHero(BaseModel):
    """One hero as pinned: its names, where its official art lives upstream, and its accent.

    The ``*_source_url`` fields are the upstream addresses of the small portrait, the hero card
    and the background (``null`` when the hero has none). ``tools/refresh_assets.py hero-images``
    downloads them into ``data/assets/heroes/<id>/``; the export copies the pinned copies into
    the site (:mod:`dlns.export.hero_art`), so neither the build nor the export fetches anything.
    ``accent_hex`` is the hero's colour (``colors.style_hex``), ``null`` when the API has none.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    id: int
    name: str = Field(min_length=1)
    class_name: str = Field(min_length=1)
    image_small_source_url: str | None
    image_card_source_url: str | None = None
    image_background_source_url: str | None = None
    accent_hex: str | None = Field(default=None, pattern=ACCENT_PATTERN)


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
    heroes = []
    for hero in payload:
        images = hero.get("images") or {}
        heroes.append(
            PinnedHero(
                id=hero["id"],
                name=hero["name"],
                class_name=hero["class_name"],
                image_small_source_url=_url(images, "icon_image_small_webp"),
                image_card_source_url=_url(images, "icon_hero_card_webp"),
                image_background_source_url=_url(images, "background_image_webp"),
                accent_hex=_accent(hero.get("colors")),
            )
        )
    return PinnedHeroes(
        source=HEROES_ENDPOINT,
        fetched_at=fetched_at,
        heroes=tuple(sorted(heroes, key=lambda h: h.id)),
    )


def _url(images: Mapping[str, Any], key: str) -> str | None:
    """An image address of the payload; absent, empty or not text is ``None``."""
    value = images.get(key)
    return value if isinstance(value, str) and value else None


def _accent(colors: object) -> str | None:
    """``colors.style_hex`` as upper-case ``#RRGGBB``; anything else is ``None``.

    The value ends up in the site's CSS, so a string that is not a plain hex colour is dropped
    rather than pinned.
    """
    value = colors.get("style_hex") if isinstance(colors, Mapping) else None
    if isinstance(value, str) and re.fullmatch(ACCENT_PATTERN, value):
        return value.upper()
    return None


def pinned_image_sources(heroes: Sequence[PinnedHero]) -> dict[str, str]:
    """Upstream address of every image the pin calls for, by ``<hero_id>/<file name>``.

    These are the keys of the art manifest (``data/assets/heroes/manifest.json``): the manifest
    is consistent with the pin when its entries carry exactly these addresses.
    """
    sources: dict[str, str] = {}
    for hero in heroes:
        for kind, file_name in HERO_IMAGE_FILES.items():
            url: str | None = getattr(hero, HERO_IMAGE_SOURCES[kind])
            if url is not None:
                sources[f"{hero.id}/{file_name}"] = url
    return sources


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
