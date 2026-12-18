"""``index.json``: the catalogue of the public JSON export (plan F13).

Lists every file one export wrote, with its contract, the contract version the file follows
and the URL of the contract's schema (its ``$id``; the site serves ``contracts/`` there), so a
bot or overlay can discover and validate the files without reading the site's code.
"""

from __future__ import annotations

from collections.abc import Iterable

from dlns.contracts import Contracts
from dlns.export.common import SCHEMA_VERSION, JsonObject

#: The catalogue's own contract; it does not list itself.
CONTRACT = "exports-index"


def exports_index(
    files: Iterable[tuple[str, str, str]], contracts: Contracts, generated_at: str
) -> JsonObject:
    """The catalogue of ``(path relative to the output directory, contract, schema_version)``.

    Files are listed by path, so the same export gives the same bytes.
    """
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "kind": "exports_index",
        "files": [
            {
                "path": path,
                "contract": contract,
                "schema_version": version,
                "schema_url": contracts.schemas[contract]["$id"],
            }
            for path, contract, version in sorted(files)
        ],
    }
