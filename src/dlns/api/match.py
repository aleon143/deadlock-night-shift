"""Match-level models of ``GET /v1/matches/{match_id}/metadata``."""

from __future__ import annotations

from pydantic import Field, model_validator

from dlns.api.base import ApiModel, TeamNumber
from dlns.api.paths import MatchPaths
from dlns.api.player import Player


class Objective(ApiModel):
    """One team objective (guardian, walker, shrine, patron, …) owned by ``team``.

    ``team`` is the **owner**, i.e. the side that loses it when destroyed.
    ``destroyed_time_s == 0`` means the objective was not destroyed.
    ``team_objective_id`` is decoded by ``dlns.domain.objectives``.
    """

    team_objective_id: int
    team: TeamNumber
    destroyed_time_s: int = Field(ge=0)
    first_damage_time_s: int = Field(ge=0)
    creep_damage: int
    player_damage: int
    player_spirit_damage: int | None
    creep_damage_mitigated: int | None
    player_damage_mitigated: int | None

    @property
    def destroyed(self) -> bool:
        """Whether the objective was destroyed during the match."""
        return self.destroyed_time_s > 0


class MidBossKill(ApiModel):
    """One mid boss kill: the team that killed it and the team that claimed the rejuvenator."""

    team_killed: TeamNumber
    team_claimed: TeamNumber
    destroyed_time_s: int


class MatchPause(ApiModel):
    """A pause (or unpause, with duration 0) event requested by a player."""

    game_time_s: int
    pause_duration_s: int
    player_slot: int


class MatchInfo(ApiModel):
    """The ``match_info`` object: the subset of the match metadata the pipeline uses."""

    match_id: int = Field(gt=0)
    start_time: int = Field(gt=0, description="Unix seconds (UTC)")
    duration_s: int = Field(gt=0)
    winning_team: TeamNumber
    match_mode: int
    game_mode: int
    objectives: list[Objective]
    mid_boss: list[MidBossKill]
    match_pauses: list[MatchPause]
    players: list[Player]
    match_paths: MatchPaths | None

    @model_validator(mode="after")
    def _check_unique_slots(self) -> MatchInfo:
        slots = [p.player_slot for p in self.players]
        if len(slots) != len(set(slots)):
            raise ValueError("duplicate player_slot in players")
        return self

    def player_in_slot(self, player_slot: int) -> Player:
        """Return the player in ``player_slot``; raise ``KeyError`` if absent."""
        for player in self.players:
            if player.player_slot == player_slot:
                return player
        raise KeyError(f"no player in slot {player_slot}")


class MatchMetadata(ApiModel):
    """Top-level response of ``GET /v1/matches/{match_id}/metadata``.

    Demo-derived siblings (``hero_build_ids``, ``pregame_hero_ids``, ``banned_hero_ids``) are
    empty for tournament lobbies without a demo and are not modelled.
    """

    match_info: MatchInfo
