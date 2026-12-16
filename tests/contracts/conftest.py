"""Shared contract access for the tests: the package loader, built once per session."""

from __future__ import annotations

import pytest

from dlns.contracts import Contracts


@pytest.fixture(scope="session")
def contracts() -> Contracts:
    """Every contract schema and example, resolved offline (read-only: examples are copies)."""
    return Contracts()
