"""Kills, deaths and assists: which source is authoritative.

The top-level ``kills``/``deaths``/``assists`` of a player are authoritative. The last stats
snapshot can disagree (match 152324662, slot 12: top-level deaths 4, last snapshot 6); the
top-level values agree with ``death_details`` and with the bulk endpoint, so snapshots are
used only for time series, never for final totals.
"""

from __future__ import annotations

from typing import NamedTuple

from dlns.api.player import Player


class Kda(NamedTuple):
    """Final kills, deaths and assists of one player in one match."""

    kills: int
    deaths: int
    assists: int

    @property
    def ratio(self) -> float:
        """``(kills + assists) / max(1, deaths)`` (plan §11)."""
        return (self.kills + self.assists) / max(1, self.deaths)


def final_kda(player: Player) -> Kda:
    """The authoritative K/D/A of ``player``: the top-level values, never a snapshot."""
    return Kda(kills=player.kills, deaths=player.deaths, assists=player.assists)
