"""Team logos: the paths the documents carry and the files copied next to them.

``tools/refresh_assets.py team-logos`` pins one logo per row of ``data/nightshift/team_logos.csv``
in ``data/assets/teams/<team_id>.webp`` with a ``manifest.json`` keyed by team id. The export
never fetches anything: ``team_ref.logo`` is set only for a team the manifest lists whose file
exists (a stray file is never published), and the export copies exactly those logos to
``<out>/teams/<team_id>/logo.webp``.

Paths follow the hero art convention (:mod:`dlns.export.hero_art`): site-relative, no leading
slash, starting with the directory the site serves the export from, e.g.
``data/teams/cloud9/logo.webp``. ``null`` means no logo: the site shows the letter badge.
"""

from __future__ import annotations

import json
from pathlib import Path

from dlns.export.hero_art import SITE_DATA_PREFIX

#: Where ``tools/refresh_assets.py team-logos`` pins the logos.
TEAM_LOGO_DIR = Path("data/assets/teams")
#: Subdirectory of the output directory that holds the logos; the exporter owns it.
LOGO_SUBDIR = "teams"
LOGO_FILE = "logo.webp"


class TeamLogos:
    """Pinned logos by team, remembering which ones the exported documents refer to."""

    def __init__(self, logo_dir: Path | None = None) -> None:
        self._dir = logo_dir
        self._used: dict[str, Path] = {}
        self._listed = _manifest_keys(logo_dir)

    @classmethod
    def load(cls, logo_dir: Path) -> TeamLogos:
        """Logos pinned in ``logo_dir``; without the directory every path is ``null``."""
        return cls(logo_dir if logo_dir.is_dir() else None)

    def fresh(self) -> TeamLogos:
        """The same pinned logos with none referred to yet (one tracker per export)."""
        return TeamLogos(self._dir)

    def logo(self, team_id: str) -> str | None:
        """Site-relative path of a team's logo, or ``None`` when none is pinned."""
        if self._dir is None or team_id not in self._listed:
            return None
        source = self._dir / f"{team_id}.webp"
        if not source.is_file():
            return None
        relative = f"{LOGO_SUBDIR}/{team_id}/{LOGO_FILE}"
        self._used[relative] = source
        return f"{SITE_DATA_PREFIX}/{relative}"

    def files(self) -> dict[str, Path]:
        """The logos referred to so far: path relative to the output directory -> pinned copy."""
        return dict(sorted(self._used.items()))


def _manifest_keys(logo_dir: Path | None) -> frozenset[str]:
    """Team ids ``manifest.json`` lists; none without a manifest."""
    if logo_dir is None or not (logo_dir / "manifest.json").is_file():
        return frozenset()
    manifest = json.loads((logo_dir / "manifest.json").read_text(encoding="utf-8"))
    return frozenset(manifest) if isinstance(manifest, dict) else frozenset()
