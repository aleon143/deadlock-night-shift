"""Player-level models of ``match_info.players[]``: results, deaths and stats snapshots."""

from __future__ import annotations

from pydantic import Field

from dlns.api.base import ApiModel, TeamNumber


class Position(ApiModel):
    """A world-space position in game units (origin at the map centre)."""

    x: float
    y: float
    z: float


class DeathDetail(ApiModel):
    """One death of a player (``players[].death_details[]``)."""

    game_time_s: int
    time_to_kill_s: float
    killer_player_slot: int
    death_pos: Position
    killer_pos: Position
    death_duration_s: int


class StatsSnapshot(ApiModel):
    """A periodic cumulative stats sample (``players[].stats[]``).

    Samples are taken at 180, 360, 540, 720, 900 s, then every 300 s, plus one at the end of
    the match. Kills, deaths and assists here can differ from the authoritative top-level
    values on :class:`Player` (see ``dlns.domain.kda``).
    Fields that are ``null`` in older payloads are typed ``int | None``.
    """

    time_stamp_s: int
    net_worth: int
    gold_player: int
    gold_player_orbs: int
    gold_lane_creep: int
    gold_lane_creep_orbs: int
    gold_neutral_creep: int
    gold_neutral_creep_orbs: int
    gold_boss: int
    gold_boss_orb: int
    gold_treasure: int
    gold_denied: int
    gold_death_loss: int
    kills: int
    deaths: int
    assists: int
    creep_kills: int
    neutral_kills: int
    possible_creeps: int
    creep_damage: int
    player_damage: int
    neutral_damage: int
    boss_damage: int
    denies: int
    player_healing: int
    self_healing: int
    teammate_healing: int | None
    player_barriering: int | None
    teammate_barriering: int | None
    ability_points: int
    player_damage_taken: int
    max_health: int
    weapon_power: int
    tech_power: int
    shots_hit: int
    shots_missed: int
    hero_bullets_hit: int
    hero_bullets_hit_crit: int
    damage_absorbed: int
    absorption_provided: int
    damage_mitigated: int
    heal_prevented: int
    heal_lost: int
    self_damage: int | None
    level: int
    bullet_kills: int | None
    melee_kills: int | None
    ability_kills: int | None
    headshot_kills: int | None


class Player(ApiModel):
    """One of the twelve players of a match, with authoritative end-of-match totals.

    ``assigned_lane`` is the raw lobby lane value (1/4/6). It does **not** tell which lane the
    player actually played; see ``docs/research/lane-mapping.md``.
    """

    account_id: int
    player_slot: int = Field(ge=1, le=12)
    team: TeamNumber
    hero_id: int
    kills: int
    deaths: int
    assists: int
    net_worth: int
    last_hits: int
    denies: int
    level: int
    assigned_lane: int
    abandon_match_time_s: int | None
    #: The game's own ranking of the match's best players: 1 = MVP, then 2 and 3. Not in
    #: payloads of matches before January 2026.
    mvp_rank: int | None = None
    death_details: list[DeathDetail]
    stats: list[StatsSnapshot]

    @property
    def abandoned(self) -> bool:
        """Whether the player abandoned the match (``abandon_match_time_s > 0``)."""
        return bool(self.abandon_match_time_s)
