"""Build the analytics database: a pure, offline function of registry, archive and pinned assets.

See ``docs/build.md``. Nothing in this package opens a network connection; the pinned inputs
are refreshed by ``tools/refresh_assets.py``, which a person runs and reviews.
"""

from dlns.build.command import main
from dlns.build.errors import BuildError, MissingArchiveError
from dlns.build.patches import patch_of_match
from dlns.build.pipeline import BuildReport, build_database
from dlns.build.steam_names import load_steam_names

__all__ = [
    "BuildError",
    "BuildReport",
    "MissingArchiveError",
    "build_database",
    "load_steam_names",
    "main",
    "patch_of_match",
]
