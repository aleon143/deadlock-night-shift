"""deadlock-api access: typed models of the match metadata response and the HTTP client."""

from dlns.api.client import (
    FetchResult,
    MatchClient,
    NotFound,
    PermanentError,
    RetryPolicy,
    Served,
    TransientFailure,
)
from dlns.api.match import MatchInfo, MatchMetadata, MatchPause, MidBossKill, Objective
from dlns.api.parse import load_match, parse_match
from dlns.api.paths import MatchPaths, PlayerPath
from dlns.api.player import DeathDetail, Player, Position, StatsSnapshot

__all__ = [
    "DeathDetail",
    "FetchResult",
    "MatchClient",
    "MatchInfo",
    "MatchMetadata",
    "MatchPaths",
    "MatchPause",
    "MidBossKill",
    "NotFound",
    "Objective",
    "PermanentError",
    "Player",
    "PlayerPath",
    "Position",
    "RetryPolicy",
    "Served",
    "StatsSnapshot",
    "TransientFailure",
    "load_match",
    "parse_match",
]
