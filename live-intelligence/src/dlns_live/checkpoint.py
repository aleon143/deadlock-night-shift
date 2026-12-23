"""The analyzer's state of a live session, saved now and then so that `run --resume` does not
have to replay the whole broadcast (docs/reports/live-resume.md).

The state is a pure function of the stored frames, so a checkpoint is only a shortcut: state at
frame k, plus the frames stored after k, gives what a replay of every frame gives. It is used
only when everything that function depends on is unchanged (`fingerprint`); otherwise, and
whenever it cannot be read, the caller replays the session.

The state is pickled. Loading accepts classes defined in this package and a few plain
containers only, so a database from elsewhere cannot name anything else to run."""

from __future__ import annotations

import hashlib
import io
import json
import pickle
import sys
from functools import cache
from pathlib import Path
from typing import Any

PACKAGE = Path(__file__).parent
PLAIN = {("collections", "deque"), ("builtins", "set"), ("builtins", "frozenset")}


@cache
def _code_digest() -> str:
    """The code and data files that turn stored frames into state."""
    h = hashlib.sha256(sys.version.encode())
    files = [f for d in ("engine", "vision") for f in PACKAGE.glob(f"{d}/*") if f.is_file()]
    files += [PACKAGE / "pipeline.py", PACKAGE / "checkpoint.py", PACKAGE / "db" / "store.py"]
    for f in sorted(files):
        h.update(f.name.encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


def fingerprint(store, corrections: list[dict], **settings: Any) -> str:
    """What the state depends on besides the frames: code, registry, corrections, settings."""
    h = hashlib.sha256(_code_digest().encode())
    for table in ("registry_games", "team_aliases", "teams"):
        rows = sorted(repr(tuple(r)) for r in store.conn.execute(f"SELECT * FROM {table}"))
        h.update("\n".join([table, *rows]).encode())
    h.update(json.dumps([corrections, settings], sort_keys=True, default=str).encode())
    return h.hexdigest()


class _Pickler(pickle.Pickler):
    def __init__(self, file, store) -> None:
        super().__init__(file, protocol=5)
        self._store = store

    def persistent_id(self, obj):
        return "store" if obj is self._store else None  # the open database is not state


class _Unpickler(pickle.Unpickler):
    def __init__(self, file, store) -> None:
        super().__init__(file)
        self._store = store

    def persistent_load(self, pid):
        if pid != "store":
            raise pickle.UnpicklingError(f"unknown reference {pid!r}")
        return self._store

    def find_class(self, module, name):
        if (module, name) in PLAIN:
            return super().find_class(module, name)
        if module.startswith(("dlns_live.engine.", "dlns_live.vision.")) and "." not in name:
            found = super().find_class(module, name)
            if isinstance(found, type) and found.__module__ == module:
                return found
        raise pickle.UnpicklingError(f"{module}.{name} is not part of the analyzer's state")


def dumps(state: dict, store) -> bytes:
    out = io.BytesIO()
    _Pickler(out, store).dump(state)
    return out.getvalue()


def loads(blob: bytes, store) -> dict:
    return _Unpickler(io.BytesIO(blob), store).load()
