"""Side mapping: the API's Team0/Team1 numbers to the broadcast's amber/sapphire sides."""

from __future__ import annotations

from enum import StrEnum


class Side(StrEnum):
    """A side of the map as named on broadcast. Amber starts at the bottom of the minimap."""

    AMBER = "amber"
    SAPPHIRE = "sapphire"

    @property
    def opponent(self) -> Side:
        """The other side."""
        return Side.SAPPHIRE if self is Side.AMBER else Side.AMBER

    @property
    def team_number(self) -> int:
        """The raw API team number of this side (``0`` for amber, ``1`` for sapphire)."""
        return 0 if self is Side.AMBER else 1


def side_of_team(team: int) -> Side:
    """Map a raw API team number to its side: ``0`` (Team0) is amber, ``1`` (Team1) sapphire.

    Raises ``ValueError`` for any other value.
    """
    if team == 0:
        return Side.AMBER
    if team == 1:
        return Side.SAPPHIRE
    raise ValueError(f"unknown team number {team!r} (expected 0 or 1)")
