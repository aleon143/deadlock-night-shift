"""Who stood out in a key moment: kills, assists and souls of the favoured side's players.

A key moment runs from one stats snapshot (or 0:00) to the next, so a player's totals over it
are exact differences between two samples, not estimates:

* **Kills** come from the death log, by the same rule as the moment's team kills, so a
  player's kills never exceed the team's.
* **Assists** and **souls** are the change in the player's snapshot ``assists`` and
  ``net_worth`` (``0`` at 0:00, as in the model's inputs).

Players are ordered by takedowns (kills + assists), then kills, then souls. This says who did
the most of what the match data records per player, not who caused the swing. Objective damage is
left out on purpose: the data does not say which player did it (``docs/schema.md``, PLAN-4).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import duckdb

from dlns.winprob.moments import Moment

#: Players listed per key moment.
MAX_PLAYERS = 3

SAMPLES_SQL = """
SELECT pm.match_id, pm.player_slot, pm.account_id, pm.hero_id, pm.side,
    sn.t_s, sn.assists, sn.net_worth
FROM snapshot AS sn
JOIN player_match AS pm ON pm.match_id = sn.match_id AND pm.account_id = sn.account_id
WHERE sn.match_id IN (SELECT match_id FROM v_match_scope)
ORDER BY pm.match_id, pm.player_slot, sn.t_s
"""

KILLS_SQL = """
SELECT d.match_id, killer.player_slot, d.t_s
FROM death AS d
JOIN player_match AS victim ON victim.match_id = d.match_id AND victim.account_id = d.account_id
JOIN player_match AS killer ON killer.match_id = d.match_id AND killer.player_slot = d.killer_slot
WHERE killer.side <> victim.side AND d.match_id IN (SELECT match_id FROM v_match_scope)
"""


@dataclass(frozen=True)
class PlayerCredit:
    """What one player did in the stretch of a key moment."""

    slot: int
    account_id: int
    hero_id: int
    kills: int
    assists: int
    souls: int


@dataclass(frozen=True)
class _Player:
    slot: int
    account_id: int
    hero_id: int
    side: str


class Credits:
    """Per-player samples and kills of every counted match."""

    def __init__(self, con: duckdb.DuckDBPyConnection) -> None:
        self._players: dict[int, set[_Player]] = defaultdict(set)
        self._samples: dict[tuple[int, int, int], tuple[int, int]] = {}
        self._kills: dict[tuple[int, int], list[int]] = defaultdict(list)
        for match_id, slot, account_id, hero_id, side, t_s, assists, souls in con.execute(
            SAMPLES_SQL
        ).fetchall():
            self._players[match_id].add(_Player(slot, account_id, hero_id, side))
            self._samples[match_id, slot, t_s] = (assists, souls)
        for match_id, slot, t_s in con.execute(KILLS_SQL).fetchall():
            self._kills[match_id, slot].append(t_s)

    def top_players(self, match_id: int, moment: Moment) -> list[PlayerCredit]:
        """The favoured side's players who did most in the stretch, at most :data:`MAX_PLAYERS`."""
        credits = [
            self._credit(match_id, player, moment)
            for player in self._players[match_id]
            if player.side == moment.side
        ]
        credits.sort(key=lambda c: (-(c.kills + c.assists), -c.kills, -c.souls, c.slot))
        return credits[:MAX_PLAYERS]

    def _credit(self, match_id: int, player: _Player, moment: Moment) -> PlayerCredit:
        start, end = moment.start.t_s, moment.end.t_s
        before = self._samples[match_id, player.slot, start] if start else (0, 0)
        after = self._samples[match_id, player.slot, end]
        return PlayerCredit(
            slot=player.slot,
            account_id=player.account_id,
            hero_id=player.hero_id,
            kills=sum(1 for t in self._kills[match_id, player.slot] if start < t <= end),
            assists=after[0] - before[0],
            souls=after[1] - before[1],
        )
