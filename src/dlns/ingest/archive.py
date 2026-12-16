"""The raw archive: one immutable gzip file per match, exactly as the API served it (plan §10).

Payloads are archived before anything parses them, so a schema change on either side can be
handled by re-normalizing from the archive instead of fetching again. Files are written
atomically and never replaced: a crash leaves either no file or a complete one, and a match
archived once is never fetched or rewritten. The directory is synced to GitHub Release assets
by ``tools/archive_release.sh``; it is not committed to git.
"""

from __future__ import annotations

import gzip
import os
import tempfile
from pathlib import Path

DEFAULT_ARCHIVE_ROOT = Path("data/archive")
SUFFIX = ".json.gz"


class Archive:
    """Archived match payloads under ``root`` as ``<match_id>.json.gz``."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def path_for(self, match_id: int) -> Path:
        """Where the payload of ``match_id`` is (or would be) stored."""
        if match_id <= 0:
            raise ValueError(f"match ids are positive, got {match_id}")
        return self.root / f"{match_id}{SUFFIX}"

    def has(self, match_id: int) -> bool:
        """Whether ``match_id`` is archived."""
        return self.path_for(match_id).is_file()

    def read(self, match_id: int) -> bytes:
        """The payload of ``match_id``, decompressed. Raises ``FileNotFoundError`` if absent."""
        return gzip.decompress(self.path_for(match_id).read_bytes())

    def write(self, match_id: int, payload: bytes) -> bool:
        """Archive ``payload`` for ``match_id``; return ``False`` if it was already archived.

        The file is compressed into a temporary file in the same directory, then hard-linked
        into place. Linking fails if the target exists, so an archived match is never
        overwritten, even by a concurrent writer. The gzip header carries no timestamp, so the
        same payload always gives the same bytes.
        """
        target = self.path_for(match_id)
        if target.exists():
            return False
        self.root.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=self.root, prefix=f".{match_id}.", suffix=".tmp")
        tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(gzip.compress(payload, mtime=0))
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.link(tmp, target)
            except FileExistsError:
                return False
        finally:
            tmp.unlink(missing_ok=True)
        return True
