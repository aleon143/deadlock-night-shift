"""Deterministic JSON rendering and atomic file replacement.

Exports are reviewed as diffs, so the same database must give the same bytes: keys are sorted,
layout is fixed, NaN is refused and the file ends with a newline. An object or array holding
only scalars is written on one line, so a facts row is one line of the diff and the files stay
a third of their fully indented size.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

INDENT = "  "


def _scalar(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _is_flat(value: dict[str, Any] | list[Any]) -> bool:
    items = value.values() if isinstance(value, dict) else value
    return not any(isinstance(item, dict | list) for item in items)


def _encode(value: Any, depth: int) -> str:
    if not isinstance(value, dict | list) or _is_flat(value):
        return _scalar(value)
    inner = INDENT * (depth + 1)
    if isinstance(value, dict):
        lines = [
            f"{inner}{_scalar(key)}: {_encode(value[key], depth + 1)}" for key in sorted(value)
        ]
        opening, closing = "{", "}"
    else:
        lines = [inner + _encode(item, depth + 1) for item in value]
        opening, closing = "[", "]"
    return opening + "\n" + ",\n".join(lines) + "\n" + INDENT * depth + closing


def render(document: Any) -> bytes:
    """The canonical bytes of one document."""
    return (_encode(document, 0) + "\n").encode("utf-8")


def write_atomic(path: Path, data: bytes) -> None:
    """Replace ``path`` with ``data`` so a reader sees the old file or the new one, never half.

    The temporary file sits in the target directory because a rename is only atomic within
    one file system.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def remove_stale(
    out_dir: Path, subdirs: Iterable[str], written: set[Path], pattern: str = "*.json"
) -> list[Path]:
    """Delete files matching ``pattern`` under ``out_dir/<subdir>`` that this export did not write.

    A match dropped from the registry must not keep a page, so the exporter owns these
    directories entirely; files elsewhere in ``out_dir`` are left alone. Directories left
    empty, ``<subdir>`` included, are removed too.
    """
    removed = []
    for subdir in subdirs:
        root = out_dir / subdir
        for path in sorted(root.rglob(pattern)):
            if path.is_file() and path not in written:
                path.unlink()
                removed.append(path)
        directories = [root, *(p for p in root.rglob("*") if p.is_dir())]
        for directory in sorted(directories, reverse=True):
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()
    return removed
