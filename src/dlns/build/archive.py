"""Read raw match payloads from the archive: one immutable ``<match_id>.json.gz`` per match."""

from __future__ import annotations

import gzip
from pathlib import Path

from pydantic import ValidationError

from dlns.api import MatchInfo, parse_match
from dlns.build.errors import BuildError, MissingArchiveError


def archive_path(archive_dir: Path, match_id: int) -> Path:
    """Where the gzipped ``/v1/matches/{id}/metadata`` payload of ``match_id`` is archived."""
    return archive_dir / f"{match_id}.json.gz"


def read_archived_match(archive_dir: Path, match_id: int, game_key: str) -> MatchInfo:
    """Load and validate the archived payload of one registry game.

    Raises:
        MissingArchiveError: the file is not there.
        BuildError: the file is unreadable, fails the payload model, or holds another match
            (a misnamed file would otherwise attach one match's numbers to another game).
    """
    path = archive_path(archive_dir, match_id)
    if not path.is_file():
        raise MissingArchiveError(
            f"game {game_key}: archived payload {path} is missing; "
            "restore the archive or run sync before building"
        )
    try:
        info = parse_match(gzip.decompress(path.read_bytes())).match_info
    except (OSError, EOFError, ValidationError) as exc:
        raise BuildError(f"game {game_key}: cannot read {path}: {exc}") from exc
    if info.match_id != match_id:
        raise BuildError(
            f"game {game_key}: {path} holds match {info.match_id}, expected {match_id}"
        )
    return info
