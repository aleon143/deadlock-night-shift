"""Offline access to the JSON contracts in ``contracts/``.

The exporter validates every document before writing it, and the contract tests validate the
examples, so both load the schemas here, from one place. ``$ref``s between schemas resolve
through a :class:`referencing.Registry` keyed by each schema's ``$id``: validation never
touches the network, even though the ``$id``s are public URLs.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from functools import cached_property
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import best_match
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

__all__ = [
    "CONTRACTS_DIR",
    "ContractError",
    "Contracts",
    "json_pointer",
]

#: ``contracts/`` at the repository root. The schemas are published with the site rather than
#: packaged, so the package reads them from the checkout it runs in.
CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "contracts"
SCHEMA_SUFFIX = ".schema.json"
EXPORT_PATH_KEY = "x-export-path"


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def json_pointer(parts: Any) -> str:
    """RFC 6901 pointer for a sequence of keys and indexes (``""`` is the whole document)."""
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in parts)


class ContractError(ValueError):
    """A document does not match its contract.

    Carries the contract name, the JSON pointer of the offending value and, when the document
    was headed for a file, that file, so the message alone says what to fix and where.
    """

    def __init__(self, contract: str, pointer: str, message: str, target: str | None) -> None:
        self.contract = contract
        self.pointer = pointer
        self.message = message
        self.target = target
        where = f" in {target}" if target else ""
        super().__init__(f"{contract}{where} at {pointer or '/'}: {message}")


class Contracts:
    """Every schema of a contracts directory, with validators and examples.

    Args:
        directory: Folder holding ``<name>.schema.json`` files and an ``examples/`` folder.
    """

    def __init__(self, directory: Path = CONTRACTS_DIR) -> None:
        self.directory = directory
        self.schemas: dict[str, dict[str, Any]] = {
            path.name.removesuffix(SCHEMA_SUFFIX): _load_json(path)
            for path in sorted(directory.glob(f"*{SCHEMA_SUFFIX}"))
        }
        if not self.schemas:
            raise FileNotFoundError(f"no *{SCHEMA_SUFFIX} files in {directory}")
        self._validators: dict[str, Draft202012Validator] = {}

    @cached_property
    def registry(self) -> Registry[Any]:
        """Every schema under its ``$id``, so ``$ref``s resolve offline."""
        return Registry().with_resources(
            (schema["$id"], Resource.from_contents(schema, default_specification=DRAFT202012))
            for schema in self.schemas.values()
        )

    @property
    def document_names(self) -> list[str]:
        """Contracts that describe a file (all but the shared ``defs``), sorted."""
        return [name for name, schema in self.schemas.items() if EXPORT_PATH_KEY in schema]

    def validator(self, name: str) -> Draft202012Validator:
        """A validator for one contract, with ``format`` checking on.

        Built once per contract: an export validates hundreds of match pages against the same
        schema, and building resolves its references again each time.
        """
        if name not in self._validators:
            self._validators[name] = Draft202012Validator(
                self.schemas[name], registry=self.registry, format_checker=FormatChecker()
            )
        return self._validators[name]

    def validate(self, name: str, document: Any, target: str | None = None) -> None:
        """Raise :class:`ContractError` for the most relevant error of ``document``.

        Args:
            name: Contract name, e.g. ``"page-match"``.
            document: Parsed JSON document.
            target: File the document is meant for, quoted in the error.
        """
        error = best_match(self.validator(name).iter_errors(document))
        if error is not None:
            raise ContractError(name, json_pointer(error.absolute_path), error.message, target)

    def export_path(self, name: str, ids: Mapping[str, object] | None = None) -> str:
        """The contract's ``x-export-path`` with its ``{placeholders}`` filled from ``ids``."""
        return str(self.schemas[name][EXPORT_PATH_KEY]).format_map(ids or {})

    def example(self, name: str) -> Any:
        """``examples/<name>.json``, parsed afresh on each call so callers may mutate it."""
        return _load_json(self.directory / "examples" / f"{name}.json")
