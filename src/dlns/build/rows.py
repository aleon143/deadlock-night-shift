"""Turn one archived match payload into final rows of the derived tables.

Field sources follow ``docs/schema.md`` ("Derived tables"). Rows are final when built: DuckDB
refuses to update a row another table references, so nothing is patched after insertion.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

from dlns.api import MatchInfo, Player, StatsSnapshot
from dlns.build.errors import BuildError
from dlns.domain import (
    CanonicalLane,
    Side,
    UnknownObjectiveError,
    final_kda,
    lane_of_objective,
    objective_spec,
    observed_lane,
    side_of_team,
)
from dlns.domain.objectives import OBJECTIVE_SPECS
from dlns.registry.enums import GameStatus
from dlns.registry.models import Game

type Row = tuple[object, ...]

PLAYERS_PER_MATCH = 12
PLAYERS_PER_SIDE = 6

#: Columns filled per derived table, in the order the row builders emit values.
COLUMNS: Mapping[str, tuple[str, ...]] = {
    "objective_kind": ("raw_objective_id", "name", "kind", "raw_objective_lane"),
    "hero": ("hero_id", "name", "class_name", "image_small_url"),
    "match": (
        "match_id",
        "start_time",
        "duration_s",
        "raw_winning_team",
        "winning_side",
        "match_mode",
        "game_mode",
        "patch_id",
        "has_pauses",
    ),
    "match_side": ("match_id", "side", "raw_team", "team_id"),
    "player_match": (
        "match_id",
        "account_id",
        "player_slot",
        "raw_team",
        "side",
        "team_id",
        "hero_id",
        "raw_assigned_lane",
        "lane",
        "kills",
        "deaths",
        "assists",
        "net_worth",
        "last_hits",
        "denies",
        "level",
        "damage",
        "healing",
        "abandoned_s",
    ),
    "snapshot": (
        "match_id",
        "account_id",
        "t_s",
        "net_worth",
        "kills",
        "deaths",
        "assists",
        "last_hits",
        "denies",
        "level",
        "player_damage",
        "player_healing",
        "boss_damage",
    ),
    "objective": (
        "match_id",
        "raw_objective_id",
        "raw_team",
        "lost_by_side",
        "taken_by_side",
        "kind",
        "raw_objective_lane",
        "lane",
        "destroyed_s",
        "first_damage_s",
        "player_damage",
        "creep_damage",
    ),
    "mid_boss": (
        "match_id",
        "kill_index",
        "t_s",
        "raw_team_killed",
        "raw_team_claimed",
        "killed_by_side",
        "claimed_by_side",
    ),
    "death": (
        "match_id",
        "account_id",
        "death_index",
        "t_s",
        "killer_slot",
        "time_to_kill_s",
        "death_duration_s",
        "pos_x",
        "pos_y",
        "pos_z",
    ),
    "pause": ("match_id", "pause_index", "t_s", "duration_s", "player_slot"),
}


def objective_kind_rows() -> list[Row]:
    """The frozen ``team_objective_id`` table of :mod:`dlns.domain.objectives`."""
    return [
        (spec.raw_id, spec.name, spec.kind.value, spec.lane)
        for spec in sorted(OBJECTIVE_SPECS.values(), key=lambda s: s.raw_id)
    ]


def check_match_shape(info: MatchInfo, game_key: str) -> None:
    """Stop on a payload the fact views cannot count correctly.

    The views assume twelve players, six per side, each account and each hero once per match
    (a hero row is "the pick" of that hero). The registry status already claims this; checking
    again here turns a wrong claim into a named error instead of skewed statistics.
    """
    where = f"game {game_key} (match {info.match_id})"
    per_side = Counter(player.team for player in info.players)
    if len(info.players) != PLAYERS_PER_MATCH or set(per_side.values()) != {PLAYERS_PER_SIDE}:
        raise BuildError(
            f"{where}: expected {PLAYERS_PER_SIDE} players per side, "
            f"found {per_side[0]} amber and {per_side[1]} sapphire"
        )
    for label, values in (
        ("hero", [player.hero_id for player in info.players]),
        ("account", [player.account_id for player in info.players]),
    ):
        repeated = sorted(value for value, count in Counter(values).items() if count > 1)
        if repeated:
            raise BuildError(
                f"{where}: duplicate {label} id {', '.join(map(str, repeated))}; "
                f"statistics assume each {label} appears once per match"
            )


def _none_if_zero(value: int | None) -> int | None:
    """API sentinel zeros ("did not happen") become NULL; a missing value stays NULL."""
    return value or None


def _team_ids(game: Game) -> dict[Side, str | None]:
    """Team per side: only a fully ``eligible`` game has a trusted team identity."""
    known = game.status is GameStatus.ELIGIBLE
    return {side: game.team_on(side) if known else None for side in Side}


def _last_snapshot(player: Player) -> StatsSnapshot | None:
    """The latest stats sample (the end-of-match one), or ``None`` if there is no sample."""
    return max(player.stats, key=lambda s: s.time_stamp_s, default=None)


def _player_lane(info: MatchInfo, player: Player) -> CanonicalLane | None:
    """Observed lane, or ``None`` when the match has no usable trail for the player."""
    if info.match_paths is None:
        return None
    try:
        return observed_lane(info.match_paths, player.player_slot)
    except KeyError:
        return None


def _match_row(info: MatchInfo, patch_id: str | None) -> Row:
    return (
        info.match_id,
        datetime.fromtimestamp(info.start_time, tz=UTC),
        info.duration_s,
        info.winning_team,
        side_of_team(info.winning_team).value,
        info.match_mode,
        info.game_mode,
        patch_id,
        bool(info.match_pauses),
    )


def _player_row(info: MatchInfo, player: Player, team_id: str | None) -> Row:
    kda = final_kda(player)
    last = _last_snapshot(player)
    lane = _player_lane(info, player)
    return (
        info.match_id,
        player.account_id,
        player.player_slot,
        player.team,
        side_of_team(player.team).value,
        team_id,
        player.hero_id,
        player.assigned_lane,
        lane.value if lane else None,
        kda.kills,
        kda.deaths,
        kda.assists,
        player.net_worth,
        player.last_hits,
        player.denies,
        player.level,
        last.player_damage if last else None,
        last.player_healing if last else None,
        _none_if_zero(player.abandon_match_time_s),
    )


def _snapshot_rows(match_id: int, player: Player) -> list[Row]:
    # One row per sample time. Should a payload repeat a time, the later sample wins: samples
    # are cumulative, so the later one is at least as complete. last_hits stays NULL: samples
    # carry creep and neutral kills, whose sum is not the top-level last_hits (164 vs 230 for
    # slot 12 at the end of match 152324662), so no honest value exists.
    by_time = {sample.time_stamp_s: sample for sample in player.stats}
    return [
        (
            match_id,
            player.account_id,
            t_s,
            sample.net_worth,
            sample.kills,
            sample.deaths,
            sample.assists,
            None,
            sample.denies,
            sample.level,
            sample.player_damage,
            sample.player_healing,
            sample.boss_damage,
        )
        for t_s, sample in sorted(by_time.items())
    ]


def _death_rows(match_id: int, player: Player) -> list[Row]:
    deaths = sorted(player.death_details, key=lambda d: d.game_time_s)
    return [
        (
            match_id,
            player.account_id,
            index,
            death.game_time_s,
            death.killer_player_slot,
            # The API writes -1 when it has no kill duration (seen in match 152343093).
            death.time_to_kill_s if death.time_to_kill_s >= 0 else None,
            death.death_duration_s,
            death.death_pos.x,
            death.death_pos.y,
            death.death_pos.z,
        )
        for index, death in enumerate(deaths, start=1)
    ]


def _objective_rows(info: MatchInfo, game_key: str) -> list[Row]:
    rows: list[Row] = []
    for objective in info.objectives:
        try:
            spec = objective_spec(objective.team_objective_id)
        except UnknownObjectiveError as exc:
            raise BuildError(f"game {game_key} (match {info.match_id}): {exc}") from exc
        owner = side_of_team(objective.team)
        rows.append(
            (
                info.match_id,
                spec.raw_id,
                objective.team,
                owner.value,
                owner.opponent.value,
                spec.kind.value,
                spec.lane,
                lane_of_objective(spec.lane).value if spec.lane is not None else None,
                _none_if_zero(objective.destroyed_time_s),
                _none_if_zero(objective.first_damage_time_s),
                objective.player_damage,
                objective.creep_damage,
            )
        )
    return rows


def _mid_boss_rows(info: MatchInfo) -> list[Row]:
    kills = sorted(info.mid_boss, key=lambda k: k.destroyed_time_s)
    return [
        (
            info.match_id,
            index,
            kill.destroyed_time_s,
            kill.team_killed,
            kill.team_claimed,
            side_of_team(kill.team_killed).value,
            side_of_team(kill.team_claimed).value,
        )
        for index, kill in enumerate(kills, start=1)
    ]


def _pause_rows(info: MatchInfo) -> list[Row]:
    # Payload order is kept: an unpause/ready event (duration 0) shares its second with the
    # pause it belongs to, so sorting by time alone could reorder the pair.
    return [
        (info.match_id, index, pause.game_time_s, pause.pause_duration_s, pause.player_slot)
        for index, pause in enumerate(info.match_pauses, start=1)
    ]


def match_rows(info: MatchInfo, game: Game, patch_id: str | None) -> dict[str, Sequence[Row]]:
    """All derived rows of one match, keyed by table name.

    Raises :class:`BuildError` if the payload breaks an assumption of the fact views
    (:func:`check_match_shape`) or holds an objective id outside the frozen table.
    """
    check_match_shape(info, game.game_key)
    teams = _team_ids(game)
    players = sorted(info.players, key=lambda p: p.player_slot)
    return {
        "match": [_match_row(info, patch_id)],
        "match_side": [(info.match_id, side.value, side.team_number, teams[side]) for side in Side],
        "player_match": [_player_row(info, p, teams[side_of_team(p.team)]) for p in players],
        "snapshot": [row for p in players for row in _snapshot_rows(info.match_id, p)],
        "objective": _objective_rows(info, game.game_key),
        "mid_boss": _mid_boss_rows(info),
        "death": [row for p in players for row in _death_rows(info.match_id, p)],
        "pause": _pause_rows(info),
    }
