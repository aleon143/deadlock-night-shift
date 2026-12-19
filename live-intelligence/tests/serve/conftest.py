"""Fixtures for the serve tests; the doubles live in ``serve_fakes``."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from serve_fakes import FakeClock, FakeObs, snapshot


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def make_snapshot() -> Callable[..., dict[str, Any]]:
    return snapshot


@pytest.fixture
def fake_obs() -> Iterator[Callable[..., FakeObs]]:
    servers: list[FakeObs] = []

    def factory(password: str | None = None) -> FakeObs:
        server = FakeObs(password).start()
        servers.append(server)
        return server

    yield factory
    for server in servers:
        server.stop()
