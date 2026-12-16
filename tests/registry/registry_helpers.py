"""Plain helpers for the registry tests (fixtures live in conftest.py)."""

from collections.abc import Callable
from pathlib import Path

from dlns.registry import Issue, IssueCode, Severity, load_registry, validate_registry

FIXTURES = Path(__file__).parents[1] / "fixtures" / "dlns"
FIXTURE_REGISTRY = FIXTURES / "registry"
DATA_REGISTRY = Path(__file__).parents[2] / "data" / "nightshift"

Rows = list[dict[str, str]]
Edit = Callable[[str, Callable[[Rows], None]], None]


def find(rows: Rows, **match: str) -> dict[str, str]:
    """The single row whose columns equal ``match``."""
    found = [row for row in rows if all(row[k] == v for k, v in match.items())]
    assert len(found) == 1, f"{match} matched {len(found)} rows"
    return found[0]


def issues_in(path: Path) -> list[Issue]:
    """Load and validate the registry under ``path``."""
    return validate_registry(load_registry(path))


def error_codes(issues: list[Issue]) -> set[IssueCode]:
    """Codes of the blocking issues."""
    return {i.code for i in issues if i.severity is Severity.ERROR}


def errors(issues: list[Issue]) -> list[Issue]:
    """Blocking issues only."""
    return [i for i in issues if i.severity is Severity.ERROR]
