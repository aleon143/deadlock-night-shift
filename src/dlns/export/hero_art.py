"""Official hero art: the paths the documents carry and the files copied next to them.

``tools/refresh_assets.py hero-images`` pins the art (Valve's, served by deadlock-api) in
``data/assets/heroes/<hero_id>/``. The export never fetches anything: a document refers to an
image only when its pinned copy exists and ``manifest.json`` lists it (a stray file left by
an interrupted refresh is never published), and the export copies exactly the images its documents
refer to into ``<out>/heroes/<hero_id>/``, so the static site serves them from its own origin.

Path convention: every path is **site-relative**, without a leading slash, and starts with the
directory the site serves the export from (``data/``), e.g. ``data/heroes/15/portrait.webp``.
The site turns it into a URL with ``href(path)`` (``site/src/lib/nav.ts``), which prepends the
deployment base. ``null`` means no image: the site shows the hero's name only.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from dlns.build.heroes import HERO_IMAGE_FILES, load_pinned_heroes
from dlns.export.common import JsonObject

#: Where ``tools/refresh_assets.py hero-images`` pins the art.
HERO_ART_DIR = Path("data/assets/heroes")
#: The pinned hero metadata, read for the accent colours.
HEROES_PATH = Path("data/assets/heroes.json")
#: Directory of the site that serves the export's output directory.
SITE_DATA_PREFIX = "data"
#: Subdirectory of the output directory that holds the images; the exporter owns it.
ART_SUBDIR = "heroes"


class HeroArt:
    """Pinned art by hero, remembering which images the exported documents refer to."""

    def __init__(
        self, art_dir: Path | None = None, accents: Mapping[int, str | None] | None = None
    ) -> None:
        self._dir = art_dir
        self._accents = dict(accents or {})
        self._used: dict[str, Path] = {}
        self._listed = _manifest_keys(art_dir)

    @classmethod
    def load(cls, art_dir: Path, heroes_path: Path) -> HeroArt:
        """Art pinned in ``art_dir`` with the accents of ``heroes_path``.

        Both are optional inputs, like the pinned Steam names: without the directory every
        path is ``null``, without the hero file every accent is.
        """
        accents: dict[int, str | None] = {}
        if heroes_path.is_file():
            accents = {hero.id: hero.accent_hex for hero in load_pinned_heroes(heroes_path)}
        return cls(art_dir if art_dir.is_dir() else None, accents)

    def fresh(self) -> HeroArt:
        """The same pinned art and accents, with no image referred to yet.

        Each export tracks its own references through one of these, so an instance used for
        several exports never carries the images of an earlier one into the next.
        """
        return HeroArt(self._dir, self._accents)

    def _path(self, hero_id: int, kind: str) -> str | None:
        """Site-relative path of one image, or ``None`` when no pinned copy exists."""
        if self._dir is None:
            return None
        key = f"{hero_id}/{HERO_IMAGE_FILES[kind]}"
        source = self._dir / key
        if key not in self._listed or not source.is_file():
            return None
        relative = f"{ART_SUBDIR}/{hero_id}/{HERO_IMAGE_FILES[kind]}"
        self._used[relative] = source
        return f"{SITE_DATA_PREFIX}/{relative}"

    def portrait(self, hero_id: int) -> str | None:
        """The small portrait shown next to a hero's name."""
        return self._path(hero_id, "portrait")

    def banner(self, hero_id: int) -> JsonObject:
        """The ``art`` object of a hero page: card, background and accent colour."""
        return {
            "card": self._path(hero_id, "card"),
            "background": self._path(hero_id, "background"),
            "accent": self._accents.get(hero_id),
        }

    def files(self) -> dict[str, Path]:
        """The images referred to so far: path relative to the output directory -> pinned copy."""
        return dict(sorted(self._used.items()))


def _manifest_keys(art_dir: Path | None) -> frozenset[str]:
    """Images ``manifest.json`` lists (``<hero_id>/<file>``); none without a manifest."""
    if art_dir is None or not (art_dir / "manifest.json").is_file():
        return frozenset()
    manifest = json.loads((art_dir / "manifest.json").read_text(encoding="utf-8"))
    files = manifest.get("files", {}) if isinstance(manifest, dict) else {}
    return frozenset(files) if isinstance(files, dict) else frozenset()
