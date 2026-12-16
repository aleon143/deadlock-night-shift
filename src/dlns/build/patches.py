"""Which patch a match was played on (plan §11, "Patch of a match")."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from dlns.registry.models import Patch


def patch_of_match(start_time: datetime, patches: Iterable[Patch]) -> str | None:
    """The latest gameplay patch that was live when the match started.

    A patch counts from its ``effective_utc`` on (inclusive: a match starting in that very
    second already runs the new build). Non-gameplay patches (events, cosmetics) never define
    a match's patch. ``None`` means the match predates every known gameplay patch, which is
    "unknown", not "the first patch". Two patches with the same timestamp resolve to the
    larger ``patch_id`` so that the result does not depend on CSV row order.
    """
    live = [p for p in patches if p.is_gameplay and p.effective_utc <= start_time]
    if not live:
        return None
    return max(live, key=lambda p: (p.effective_utc, p.patch_id)).patch_id
