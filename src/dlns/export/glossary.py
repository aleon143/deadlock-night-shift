"""``pages/glossary.json``: the definition of every metric (plan section 11).

The entries are prose, so they live as data in ``glossary.json`` next to this module, where
they read and review like text; the contract checks their shape and a test checks that every
``facts_source`` names a real facts column.
"""

from __future__ import annotations

import json
from importlib.resources import files

from dlns.export.common import JsonObject, payload_base


def glossary_entries() -> list[JsonObject]:
    """The metric entries, in reading order."""
    entries: list[JsonObject] = json.loads(
        files("dlns.export").joinpath("glossary.json").read_text(encoding="utf-8")
    )
    return entries


def glossary_page(generated_at: str) -> JsonObject:
    """The glossary page payload."""
    return payload_base("glossary", generated_at) | {"entries": glossary_entries()}
