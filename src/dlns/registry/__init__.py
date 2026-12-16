"""Curated Night Shift registry: CSV models, loading, structural validation and series results.

Typical use::

    registry = load_registry("data/nightshift")
    for issue in validate_registry(registry):
        print(issue)
"""

from dlns.registry.issues import Issue, IssueCode, Severity
from dlns.registry.loader import Registry, load_registry
from dlns.registry.series_result import SeriesResult, series_result
from dlns.registry.validation import errors_only, validate_registry

__all__ = [
    "Issue",
    "IssueCode",
    "Registry",
    "SeriesResult",
    "Severity",
    "errors_only",
    "load_registry",
    "series_result",
    "validate_registry",
]
