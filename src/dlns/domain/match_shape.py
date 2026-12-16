"""The lineup every statistic assumes: twelve players, six per side, no repeats.

Enrichment and the build both need this check. Enrichment uses it to mark a malformed match
``rejected`` before it can count; the build repeats it so that a registry edited by hand
cannot feed the fact views a match they would count wrongly. One function keeps the two from
drifting apart: a match enrichment accepts must never be one the build refuses.
"""

from __future__ import annotations

from collections import Counter

from dlns.api import MatchInfo
from dlns.domain.sides import Side, side_of_team

PLAYERS_PER_SIDE = 6
PLAYERS_PER_MATCH = 2 * PLAYERS_PER_SIDE


def shape_problems(info: MatchInfo) -> list[str]:
    """Why the fact views cannot count ``info`` correctly; empty when its lineup is sound.

    The views assume six players per side, and each account and each hero once per match (a
    hero row is "the pick" of that hero). Every broken assumption is listed, so the reason
    written to the registry says all there is to fix.
    """
    problems = []
    per_side = Counter(side_of_team(player.team) for player in info.players)
    amber, sapphire = per_side[Side.AMBER], per_side[Side.SAPPHIRE]
    if (amber, sapphire) != (PLAYERS_PER_SIDE, PLAYERS_PER_SIDE):
        problems.append(
            f"expected {PLAYERS_PER_SIDE} players per side, "
            f"found {amber} amber and {sapphire} sapphire"
        )
    for label, values in (
        ("hero", [player.hero_id for player in info.players]),
        ("account", [player.account_id for player in info.players]),
    ):
        repeated = sorted(value for value, count in Counter(values).items() if count > 1)
        if repeated:
            problems.append(
                f"duplicate {label} id {', '.join(map(str, repeated))}; "
                f"statistics assume each {label} appears once per match"
            )
    return problems
