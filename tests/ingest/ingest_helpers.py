"""Plain helpers for the ingest tests (fixtures live in conftest.py): payloads and a fake API."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from dlns.api.client import MatchClient, RetryPolicy

TESTS = Path(__file__).resolve().parents[1]
MATCH_FIXTURES = TESTS / "fixtures" / "matches"
INGEST_REGISTRY = TESTS / "fixtures" / "ingest" / "registry"

WEEK_51 = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
"""A Wednesday in ISO week 2026-W51; ``week(n)`` is the same moment ``n`` weeks later."""

NO_SIDES_MATCH = 85619599


def week(n: int) -> datetime:
    return WEEK_51 + timedelta(weeks=n)


def fixture_payload(match_id: int) -> bytes:
    """The raw bytes of a fixture match, as the API would serve them."""
    return (MATCH_FIXTURES / f"{match_id}.json").read_bytes()


def modified_payload(match_id: int, change: Callable[[dict[str, Any]], None]) -> bytes:
    """A fixture payload with ``change`` applied to its ``match_info``."""
    data = json.loads(fixture_payload(match_id))
    change(data["match_info"])
    return json.dumps(data).encode()


def _renumbered(match_info: dict[str, Any]) -> None:
    match_info["match_id"] = NO_SIDES_MATCH


class FakeApi:
    """A fake deadlock-api: serves ``payloads`` by match id, 404 for anything else.

    ``requests`` lists the match ids asked for, one entry per HTTP request.
    """

    def __init__(self) -> None:
        self.payloads: dict[int, bytes] = {
            38787362: fixture_payload(38787362),
            152324662: fixture_payload(152324662),
            152343093: fixture_payload(152343093),
            NO_SIDES_MATCH: modified_payload(38787362, _renumbered),
        }
        self.statuses: dict[int, int] = {}
        self.requests: list[int] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.url.params["disable_steam"] == "true"
        match_id = int(request.url.path.split("/")[3])
        self.requests.append(match_id)
        if match_id in self.statuses:
            return httpx.Response(self.statuses[match_id])
        if match_id in self.payloads:
            return httpx.Response(200, content=self.payloads[match_id])
        return httpx.Response(404, json={"status": 404, "error": "Match salts not found"})

    def client(self) -> MatchClient:
        """A real client wired to this fake, with instant (no-op) waits."""
        return MatchClient(
            transport=httpx.MockTransport(self),
            retry=RetryPolicy(max_attempts=2),
            clock=lambda: 0.0,
            sleep=lambda _seconds: None,
        )
