"""Derive ``patches.csv`` rows from the game's build history and patch-note feeds.

Used only by ``tools/refresh_assets.py patches``; the build itself reads the reviewed CSV.

A patch's ``effective_utc`` is the time of the game build that shipped it, not the time its
notes were published: forum threads carry the time of their last edit, weeks late (the
``06-30-2026 Update`` thread says 2026-07-28).

**Build times are US Pacific wall-clock time.** ``/v1/assets/steam-info/all`` returns
``version_datetime`` without a zone; it is the build machine's local time at Valve. Read as
Pacific time, the first build of each major patch day falls within minutes of the UTC
timestamp ``/v1/patches/big-days`` gives for that patch (build 6359: 2026-03-06 13:30:44 PST =
21:30:44Z, big day 21:37:00Z; same for five more checked), and Steam news posts follow their
build by 7-20 minutes. Read as UTC, every one of them would be 7-8 hours early.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from dlns.registry.models import Patch

BUILD_ZONE = ZoneInfo("America/Los_Angeles")
"""Zone of ``version_datetime`` in the build history (see the module docstring)."""

_TITLE_DATE = re.compile(r"(?<!\d)(\d{2})-(\d{2})-(\d{4})(?!\d)")
_UPDATE_WORD = re.compile(r"\bupdate\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class GameBuild:
    """One game build and the UTC moment it was made."""

    build_id: int
    built_utc: datetime

    @property
    def build_day(self) -> date:
        """Calendar day of the build where it was made (patch titles use that day)."""
        return self.built_utc.astimezone(BUILD_ZONE).date()


def parse_builds(steam_info: Iterable[Mapping[str, Any]]) -> list[GameBuild]:
    """Builds of a ``/v1/assets/steam-info/all`` response, oldest first."""
    builds = [
        GameBuild(
            build_id=int(entry["client_version"]),
            built_utc=datetime.fromisoformat(entry["version_datetime"])
            .replace(tzinfo=BUILD_ZONE)
            .astimezone(UTC),
        )
        for entry in steam_info
    ]
    return sorted(builds, key=lambda b: (b.built_utc, b.build_id))


def _title_day(title: str) -> date | None:
    """The ``MM-DD-YYYY`` day a patch title names, if any."""
    found = _TITLE_DATE.search(title)
    if found is None:
        return None
    month, day, year = (int(part) for part in found.groups())
    return date(year, month, day)


def _first_build_on(builds: Sequence[GameBuild], day: date) -> GameBuild | None:
    return next((b for b in builds if b.build_day == day), None)


def _build_of_note(
    builds: Sequence[GameBuild], title_day: date | None, published: datetime
) -> GameBuild | None:
    """The build a patch note describes.

    When the note was published on the day it names (or names no day), the publication time is
    trustworthy and the note describes the latest build of that day made before it. Otherwise
    the publication time is an edit time and only the day in the title is known: the first
    build of that day is taken, which is the one the big-days timestamps point at.
    """
    published_day = published.astimezone(BUILD_ZONE).date()
    if title_day is None or title_day == published_day:
        before = [b for b in builds if b.build_day == published_day and b.built_utc <= published]
        if before:
            return before[-1]
    return _first_build_on(builds, title_day or published_day)


def _patch(build: GameBuild, label: str, notes_url: str | None, is_gameplay: bool) -> Patch:
    return Patch(
        patch_id=f"{build.build_day.isoformat()}-{build.build_id}",
        label=label,
        effective_utc=build.built_utc,
        build_id=build.build_id,
        notes_url=notes_url,
        is_gameplay=is_gameplay,
    )


def derive_patches(
    steam_info: Iterable[Mapping[str, Any]],
    notes: Iterable[Mapping[str, Any]],
    big_days: Iterable[str],
) -> list[Patch]:
    """Proposed patch rows, oldest first, for a person to review.

    Args:
        steam_info: ``GET /v1/assets/steam-info/all`` (build history).
        notes: ``GET /v2/patches`` (forum changelog and Steam news; only the latest ~30).
        big_days: ``GET /v1/patches/big-days`` (UTC timestamps of major patches).

    ``is_gameplay`` is a first guess: true when the title names a date or says "update". News
    posts (events, hero reveals, ranked seasons) start as false and need a human decision. A
    big day inside the period the notes cover but without a note (2026-01-22) becomes a
    gameplay row without a link, so that a major patch is never missing between two notes. Big
    days before the oldest note are left out: with only major patches known there, a match
    would be pinned to a patch that several unlisted updates had already replaced.
    A note with no build on its day is skipped, as is a second note for the same build.
    """
    builds = parse_builds(steam_info)
    patches: dict[str, Patch] = {}
    for note in sorted(notes, key=lambda n: str(n["pub_date"])):
        title = str(note["title"]).strip()
        title_day = _title_day(title)
        build = _build_of_note(builds, title_day, datetime.fromisoformat(str(note["pub_date"])))
        if build is None:
            continue
        is_gameplay = title_day is not None or _UPDATE_WORD.search(title) is not None
        patch = _patch(build, title, str(note["link"]), is_gameplay)
        patches.setdefault(patch.patch_id, patch)
    if patches:
        oldest = min(p.effective_utc for p in patches.values())
        covered_days = {p.effective_utc.astimezone(BUILD_ZONE).date() for p in patches.values()}
        for stamp in big_days:
            day = datetime.fromisoformat(stamp).astimezone(BUILD_ZONE).date()
            build = _first_build_on(builds, day)
            if build is None or build.built_utc < oldest or day in covered_days:
                continue
            label = f"Major update {day:%m-%d-%Y} (notes not in the feed)"
            patch = _patch(build, label, None, True)
            patches.setdefault(patch.patch_id, patch)
    return sorted(patches.values(), key=lambda p: (p.effective_utc, p.patch_id))


def merge_patches(existing: Iterable[Patch], derived: Iterable[Patch]) -> list[Patch]:
    """Reviewed rows win: a derived row is added only if its ``patch_id`` is new.

    ``patches.csv`` is curated. A refresh must not undo a person's correction of
    ``is_gameplay``, a label or a timestamp, so it only ever appends.
    """
    merged = {patch.patch_id: patch for patch in derived}
    merged.update({patch.patch_id: patch for patch in existing})
    return sorted(merged.values(), key=lambda p: (p.effective_utc, p.patch_id))
