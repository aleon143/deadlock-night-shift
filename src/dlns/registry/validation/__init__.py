"""Structural (offline) validation of the registry, plan §10 stage one."""

from dlns.registry.issues import Issue, Severity
from dlns.registry.loader import Registry
from dlns.registry.validation.context import Context
from dlns.registry.validation.drafts import check_drafts
from dlns.registry.validation.fetch import check_fetch_state
from dlns.registry.validation.game_sets import check_game_uniqueness, series_diagnostics
from dlns.registry.validation.games import check_game_rows, expected_game_keys
from dlns.registry.validation.reference import check_reference_tables
from dlns.registry.validation.series import check_series
from dlns.registry.validation.source_notes import check_source_notes

__all__ = ["errors_only", "expected_game_keys", "validate_registry"]


def validate_registry(registry: Registry) -> list[Issue]:
    """Every parse problem, rule violation and diagnostic, sorted by file and line.

    Nothing is raised: an empty list of errors (see :func:`errors_only`) means the
    registry may be merged.
    """
    ctx = Context.build(registry)
    issues = [
        *registry.load_issues,
        *check_reference_tables(ctx),
        *check_series(ctx),
        *check_game_rows(ctx),
        *check_game_uniqueness(ctx),
        *series_diagnostics(ctx),
        *check_fetch_state(ctx),
        *check_source_notes(ctx),
        *check_drafts(ctx),
    ]
    return sorted(issues, key=lambda i: (i.file, i.line or 0, i.code, i.message))


def errors_only(issues: list[Issue]) -> list[Issue]:
    """The issues that block a change."""
    return [issue for issue in issues if issue.severity is Severity.ERROR]
