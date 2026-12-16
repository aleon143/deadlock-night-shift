"""Entry point for turning a raw match metadata payload into validated models."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from dlns.api.match import MatchMetadata


def parse_match(raw: bytes | str | Mapping[str, Any]) -> MatchMetadata:
    """Validate a ``/v1/matches/{id}/metadata`` payload.

    Accepts the raw JSON (``bytes`` or ``str``) or an already decoded mapping. Unknown fields
    are ignored; missing or mistyped required fields raise ``pydantic.ValidationError``.
    """
    if isinstance(raw, bytes | str):
        return MatchMetadata.model_validate_json(raw)
    return MatchMetadata.model_validate(raw)


def load_match(path: Path) -> MatchMetadata:
    """Read and validate a metadata payload stored as a JSON file."""
    return parse_match(path.read_bytes())
