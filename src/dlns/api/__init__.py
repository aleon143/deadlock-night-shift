"""deadlock-api access: typed models of the match metadata response.

The HTTP client lives in :mod:`dlns.api.client` and is not re-exported here, so that the offline
build can import the models without loading an HTTP library.
"""

from dlns.api.match import MatchInfo, MatchMetadata, MatchPause, MidBossKill, Objective
from dlns.api.parse import load_match, parse_match
from dlns.api.paths import MatchPaths, PlayerPath
from dlns.api.player import DeathDetail, Player, Position, StatsSnapshot

__all__ = [
    "DeathDetail",
    "MatchInfo",
    "MatchMetadata",
    "MatchPaths",
    "MatchPause",
    "MidBossKill",
    "Objective",
    "Player",
    "PlayerPath",
    "Position",
    "StatsSnapshot",
    "load_match",
    "parse_match",
]
