"""Load the JSON Schemas in contracts/ into one offline registry for validation."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
EXAMPLES = CONTRACTS / "examples"
SCHEMA_SUFFIX = ".schema.json"


def load_json(path: Path) -> Any:
    """Parse one JSON file."""
    return json.loads(path.read_text(encoding="utf-8"))


def schema_paths() -> list[Path]:
    """Every contract schema file, sorted by name."""
    return sorted(CONTRACTS.glob(f"*{SCHEMA_SUFFIX}"))


def contract_name(path: Path) -> str:
    """'page-match' for contracts/page-match.schema.json."""
    return path.name.removesuffix(SCHEMA_SUFFIX)


def build_registry() -> Registry[Any]:
    """A registry holding every schema under its $id, so $refs never touch the network."""
    resources = [
        (schema["$id"], Resource.from_contents(schema, default_specification=DRAFT202012))
        for schema in (load_json(p) for p in schema_paths())
    ]
    return Registry().with_resources(resources)


class Contracts:
    """Validators for every contract, keyed by contract name."""

    def __init__(self) -> None:
        self.registry = build_registry()
        self.schemas = {contract_name(p): load_json(p) for p in schema_paths()}

    def validator(self, name: str) -> Draft202012Validator:
        """A validator for one contract, with format checking enabled."""
        return Draft202012Validator(
            self.schemas[name], registry=self.registry, format_checker=FormatChecker()
        )

    def example(self, name: str) -> Any:
        """A deep copy of the example document for a contract."""
        return copy.deepcopy(load_json(EXAMPLES / f"{name}.json"))


@pytest.fixture(scope="session")
def contracts() -> Contracts:
    """Shared, read-only access to the contract schemas and examples."""
    return Contracts()
