"""Leakage-safe game-state inputs from a match payload, for v5 and for the candidates.

The v5 part (``normalize``, ``v5_state``) follows the live-intelligence research code
(``src/dlns_live/ml/features.py`` at commit fd292eed) rule for rule, so the baseline can be
reproduced; the tests compare it with the research datasets. New here: the split of base
structures, the Patron's first phase, and per-side sums of player state at a snapshot.

Two payload shapes are accepted, as in the research code: the per-match payload of the Night
Shift archive (``{"match_info": {...}}``, numeric teams and objective ids, epoch start) and
bulk rows (``"Team0"``/``"Team1"``, named objectives, UTC string start).

Team 0 is amber, team 1 is sapphire; the label is "amber won". Every input of a row at time
``t`` uses only what carries a time ``<= t``: stats samples taken at ``t``, deaths and
objectives stamped ``<= t``. The final stats sample is never emitted.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

SIDES = ("amber", "sapphire")
WINDOW_S = 180
MID_BOSS_CLAIM_DELAY_S = 10  # a claim is visible about 10 s after the API's kill time

#: Structure kinds. v5 counts ``barracks`` and ``shrine`` together as "base" and ignores
#: ``patron`` (the Patron's first phase) and ``core`` (the end of the match).
_KIND_BY_ID = {
    1: "guardian", 2: "guardian", 3: "guardian", 4: "guardian",
    5: "walker", 6: "walker", 7: "walker", 8: "walker",
    10: "barracks", 11: "barracks", 12: "barracks", 13: "barracks",
    14: "shrine", 15: "shrine",
    9: "patron", 0: "core",
}  # fmt: skip
_KIND_BY_PREFIX = (
    ("Tier1Lane", "guardian"),
    ("Tier2Lane", "walker"),
    ("BarrackBossLane", "barracks"),
    ("TitanShieldGenerator", "shrine"),
    ("Titan", "patron"),
    ("Core", "core"),
)

#: Per-player snapshot fields summed per side. Each is a level or a running counter as of the
#: sample time (checked: none is an end-of-match total copied back, docs/research).
SUM_FIELDS = (
    "level",
    "max_health",
    "boss_damage",
    "player_damage",
    "player_damage_taken",
    "player_healing",
    "creep_kills",
    "neutral_kills",
    "denies",
    "assists",
)

V5_KEYS = (
    "souls", "souls_180s", "kills", "kills_180s", "alive",
    "guardians_lost", "walkers_lost", "base_lost", "mid_boss",
)  # fmt: skip
RICH_KEYS = (
    "barracks_lost", "shrines_lost", "patron_lost",
    "levels", "health", "boss_damage", "hero_damage", "damage_taken", "healing", "farm",
    "denies", "assists", "creep_deaths",
)  # fmt: skip


class PayloadError(ValueError):
    """The payload cannot be turned into inputs."""


def _team(value: Any) -> int:
    if value in (0, "Team0"):
        return 0
    if value in (1, "Team1"):
        return 1
    raise PayloadError(f"unknown team {value!r}")


def objective_kind(objective: dict[str, Any]) -> str | None:
    name = objective.get("team_objective")
    if isinstance(name, str):
        for prefix, kind in _KIND_BY_PREFIX:
            if name.startswith(prefix):
                return kind
        return None
    return _KIND_BY_ID.get(objective.get("team_objective_id"))  # type: ignore[arg-type]


def _start_epoch(value: Any) -> int:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, str):
        return int(datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC).timestamp())
    raise PayloadError(f"bad start_time {value!r}")


@dataclass(frozen=True)
class Death:
    t_s: int
    duration_s: int
    slot: int
    by_hero: bool  # False when the killer is a non-hero unit (killer slot 0 or missing)


@dataclass(frozen=True)
class Match:
    """Shape-independent view of one match: only what the inputs need."""

    match_id: int
    start_time: int
    duration_s: int
    winner: int | None  # 0 amber, 1 sapphire
    snapshot_times: tuple[int, ...]
    souls: tuple[tuple[int, ...], tuple[int, ...]]  # [team][snapshot]
    #: [team][field][snapshot]: side sums of SUM_FIELDS; ``None`` where a player lacks the field
    sums: tuple[dict[str, tuple[float | None, ...]], dict[str, tuple[float | None, ...]]]
    deaths: tuple[tuple[Death, ...], tuple[Death, ...]]  # [team] deaths of that team's players
    objectives: tuple[tuple[int, str, int], ...]  # (owner team, kind, destroyed_time_s > 0)
    mid_boss: tuple[tuple[int, int], ...]  # (team_claimed, destroyed_time_s)
    average_badge: int | None
    abandons: int


def normalize(payload: dict[str, Any]) -> Match:
    info = payload.get("match_info", payload)
    try:
        players = info["players"]
        if len(players) != 12:
            raise PayloadError(f"{len(players)} players")
        times: tuple[int, ...] | None = None
        souls: tuple[list[list[int]], list[list[int]]] = ([], [])
        fields: tuple[dict[str, list[list[Any]]], dict[str, list[list[Any]]]] = (
            {name: [] for name in SUM_FIELDS},
            {name: [] for name in SUM_FIELDS},
        )
        deaths: tuple[list[Death], list[Death]] = ([], [])
        sizes = [0, 0]
        abandons = 0
        for player in players:
            team = _team(player["team"])
            sizes[team] += 1
            own = tuple(int(s["time_stamp_s"]) for s in player["stats"])
            if times is None:
                times = own
            elif own != times:
                raise PayloadError("stats snapshots are not aligned across players")
            souls[team].append([int(s["net_worth"]) for s in player["stats"]])
            for name in SUM_FIELDS:
                fields[team][name].append([s.get(name) for s in player["stats"]])
            if not isinstance(player.get("death_details"), list):
                raise PayloadError("death_details missing: kills and alive would be unknown")
            for death in player["death_details"]:
                killer = death.get("killer_player_slot")
                deaths[team].append(
                    Death(
                        int(death["game_time_s"]),
                        int(death["death_duration_s"]),
                        int(player["player_slot"]),
                        isinstance(killer, int) and killer > 0,
                    )
                )
            abandons += 1 if (player.get("abandon_match_time_s") or 0) > 0 else 0
        if sizes != [6, 6] or not times:
            raise PayloadError(f"teams {sizes}, snapshots {times}")
        if list(times) != sorted(set(times)):
            raise PayloadError("snapshot times are not strictly increasing")
        if not isinstance(info.get("objectives"), list) or not info["objectives"]:
            raise PayloadError("objectives missing: structure losses would be unknown")
        if not isinstance(info.get("mid_boss"), list):
            raise PayloadError("mid_boss missing: claims would be unknown")
        objectives = []
        for objective in info["objectives"]:
            kind = objective_kind(objective)
            destroyed = int(objective.get("destroyed_time_s") or 0)
            if kind and destroyed > 0:
                objectives.append((_team(objective["team"]), kind, destroyed))
        winner = info.get("winning_team")
        badge = info.get("average_badge")

        def side_sums(team: int) -> dict[str, tuple[float | None, ...]]:
            out: dict[str, tuple[float | None, ...]] = {}
            for name in SUM_FIELDS:
                columns = list(zip(*fields[team][name], strict=True))
                out[name] = tuple(
                    None
                    if any(not isinstance(v, int | float) or isinstance(v, bool) for v in col)
                    else float(sum(col))
                    for col in columns
                )
            return out

        return Match(
            match_id=int(info["match_id"]),
            start_time=_start_epoch(info["start_time"]),
            duration_s=int(info["duration_s"]),
            winner=_team(winner) if winner in (0, 1, "Team0", "Team1") else None,
            snapshot_times=times,
            souls=(
                tuple(sum(col) for col in zip(*souls[0], strict=True)),
                tuple(sum(col) for col in zip(*souls[1], strict=True)),
            ),
            sums=(side_sums(0), side_sums(1)),
            deaths=(
                tuple(sorted(deaths[0], key=lambda d: (d.t_s, d.duration_s, d.slot))),
                tuple(sorted(deaths[1], key=lambda d: (d.t_s, d.duration_s, d.slot))),
            ),
            objectives=tuple(objectives),
            mid_boss=tuple(
                (_team(entry["team_claimed"]), int(entry["destroyed_time_s"]))
                for entry in info["mid_boss"]
            ),
            average_badge=badge if isinstance(badge, int) and badge > 0 else None,
            abandons=abandons,
        )
    except (KeyError, TypeError, IndexError) as exc:
        raise PayloadError(f"malformed payload: {exc!r}") from exc


def snapshot_indices(match: Match) -> list[int]:
    """Snapshots that may be scored: never the last sample, never one at or after the end."""
    return [i for i, t in enumerate(match.snapshot_times[:-1]) if 0 < t < match.duration_s]


def _lost(match: Match, team: int, kinds: tuple[str, ...], t: int) -> float:
    return float(
        sum(1 for own, k, dt in match.objectives if own == team and k in kinds and dt <= t)
    )


def state_at(match: Match, index: int) -> dict[str, float | None]:
    """Every input at snapshot ``index``: v5's (research ``state_at``) and the richer ones.

    A rich value is ``None`` when a player's snapshot lacks the field (unknown is not zero).
    """
    t = match.snapshot_times[index]
    prev_t = match.snapshot_times[index - 1] if index > 0 else 0
    out: dict[str, float | None] = {"game_time_s": float(t)}
    for team, side in enumerate(SIDES):
        other = 1 - team
        souls = match.souls[team][index]
        prev = match.souls[team][index - 1] if index > 0 else 0
        out[f"{side}_souls"] = float(souls)
        out[f"{side}_souls_180s"] = (souls - prev) * WINDOW_S / (t - prev_t)
        enemy = match.deaths[other]
        out[f"{side}_kills"] = float(sum(1 for d in enemy if d.t_s <= t))
        out[f"{side}_kills_180s"] = float(sum(1 for d in enemy if t - WINDOW_S < d.t_s <= t))
        dead = {d.slot for d in match.deaths[team] if d.t_s <= t < d.t_s + d.duration_s}
        out[f"{side}_alive"] = float(6 - len(dead))
        out[f"{side}_guardians_lost"] = _lost(match, team, ("guardian",), t)
        out[f"{side}_walkers_lost"] = _lost(match, team, ("walker",), t)
        out[f"{side}_base_lost"] = _lost(match, team, ("barracks", "shrine"), t)
        out[f"{side}_mid_boss"] = float(
            sum(1 for who, dt in match.mid_boss if who == team and dt + MID_BOSS_CLAIM_DELAY_S <= t)
        )
        # -- beyond v5 ---------------------------------------------------------------------
        out[f"{side}_barracks_lost"] = _lost(match, team, ("barracks",), t)
        out[f"{side}_shrines_lost"] = _lost(match, team, ("shrine",), t)
        out[f"{side}_patron_lost"] = min(_lost(match, team, ("patron",), t), 1.0)
        sums = match.sums[team]
        out[f"{side}_levels"] = sums["level"][index]
        out[f"{side}_health"] = sums["max_health"][index]
        out[f"{side}_boss_damage"] = sums["boss_damage"][index]
        out[f"{side}_hero_damage"] = sums["player_damage"][index]
        out[f"{side}_damage_taken"] = sums["player_damage_taken"][index]
        out[f"{side}_healing"] = sums["player_healing"][index]
        creeps, neutrals = sums["creep_kills"][index], sums["neutral_kills"][index]
        out[f"{side}_farm"] = None if creeps is None or neutrals is None else creeps + neutrals
        out[f"{side}_denies"] = sums["denies"][index]
        out[f"{side}_assists"] = sums["assists"][index]
        # Deaths of this side's players to non-hero units (creeps, structures, the Mid Boss).
        out[f"{side}_creep_deaths"] = float(
            sum(1 for d in match.deaths[team] if d.t_s <= t and not d.by_hero)
        )
    return out


def snapshot_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per scoreable snapshot: inputs, label (1 = amber won) and match facts."""
    match = normalize(payload)
    if match.winner is None:
        raise PayloadError("no winning team")
    meta = {
        "match_id": match.match_id,
        "start_time": match.start_time,
        "duration_s": match.duration_s,
        "average_badge": match.average_badge,
        "abandons": match.abandons,
        "label": 1 if match.winner == 0 else 0,
    }
    return [meta | state_at(match, index) for index in snapshot_indices(match)]


def swap_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """The same match with the two teams exchanged (for symmetry tests). Bulk or per-match."""
    import copy

    out = copy.deepcopy(payload)
    info = out.get("match_info", out)

    def flip(value: Any) -> Any:
        return {0: 1, 1: 0, "Team0": "Team1", "Team1": "Team0"}.get(value, value)

    info["winning_team"] = flip(info.get("winning_team"))
    for player in info["players"]:
        player["team"] = flip(player["team"])
    for objective in info["objectives"]:
        objective["team"] = flip(objective["team"])
    for entry in info["mid_boss"]:
        entry["team_claimed"] = flip(entry["team_claimed"])
        if "team_killed" in entry:
            entry["team_killed"] = flip(entry["team_killed"])
    return out


def truncate_payload(payload: dict[str, Any], t: int) -> dict[str, Any]:
    """The payload with everything stamped after ``t`` removed (for no-leak tests): later stats
    samples, deaths, item purchases and Mid Boss kills are dropped, later structure losses are
    marked as not destroyed, and end-of-match facts (winner, duration, final totals) blanked."""
    import copy

    out = copy.deepcopy(payload)
    info = out.get("match_info", out)
    info["winning_team"] = None
    info["duration_s"] = t + 1  # only "t < duration" may be known
    for player in info["players"]:
        player["stats"] = [s for s in player["stats"] if s["time_stamp_s"] <= t]
        # The sample that follows ``t`` is replaced by a dummy, so the one at ``t`` is not
        # mistaken for the final sample of the match.
        dummy = dict.fromkeys(player["stats"][-1], -999999) | {"time_stamp_s": t + 1}
        player["stats"].append(dummy)
        player["death_details"] = [d for d in player["death_details"] if d["game_time_s"] <= t]
        if isinstance(player.get("items"), list):
            player["items"] = [i for i in player["items"] if i["game_time_s"] <= t]
        for key in ("kills", "deaths", "assists", "net_worth", "last_hits", "denies", "level"):
            if key in player:
                player[key] = -999999
    for objective in info["objectives"]:
        if (objective.get("destroyed_time_s") or 0) > t:
            objective["destroyed_time_s"] = 0
        for key in ("player_damage", "creep_damage", "player_spirit_damage"):
            if key in objective:
                objective[key] = -999999
    info["mid_boss"] = [m for m in info["mid_boss"] if m["destroyed_time_s"] <= t]
    return out
