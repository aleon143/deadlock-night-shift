"""Errors that stop a build. Every one names the game or file a person has to look at."""

from __future__ import annotations


class BuildError(Exception):
    """The inputs cannot produce a trustworthy database; nothing is written."""


class MissingArchiveError(BuildError):
    """A game the registry counts in statistics has no archived payload.

    Plan §10: a previously archived match must never silently disappear from the statistics, so
    the build stops instead of producing a smaller database.
    """
