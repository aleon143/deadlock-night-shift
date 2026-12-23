"""Leakage-safe state features (contract §2) from a full match payload.

Works identically on the two payload shapes the Deadlock API produces:

* per-match ``/v1/matches/{id}/metadata`` (the DLNS archive): ``{"match_info": {...}}`` with
  numeric teams (``0``/``1``), numeric ``team_objective_id`` and an epoch ``start_time``;
* bulk ``/v1/matches/metadata`` rows (the high-rank set): flat object with ``"Team0"``/
  ``"Team1"``, named ``team_objective`` and a ``"YYYY-MM-DD HH:MM:SS"`` UTC ``start_time``.

Team 0 is amber (Hidden King), team 1 is sapphire (Archmother); the label is "amber won".
Every feature of a row at time ``t`` uses only events with a timestamp ``<= t``. The final
end-of-match stats sample is never emitted. Kills and alive counts come from ``death_details``
(the top-level K/D/A and the last stats sample disagree; ``death_details`` carries timestamps).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

SIDES = ("amber", "sapphire")
WINDOW_S = 180
# The API stamps a mid-boss entry with the kill time, but which side claims the rejuvenator
# is only observable 4-10 s later (docs/readers/minimap.md). A claim is credited once this delay has
# passed, so a snapshot never knows a claimant before a viewer could.
MID_BOSS_CLAIM_DELAY_S = 10
LABEL_SOURCE_API = "api"  # contract §5
# Rejuvenation Credit buff: "lasts 3 minutes or until all credits are consumed, whichever comes
# first" (deadlock.wiki/Rejuvenator, read 2026-12-19; no duration change in its update history).
# Credit use is not observable in the payload, so the feature marks the 3-minute window only.
REJUV_DURATION_S = 180

TIER_KEYS: dict[int, tuple[str, ...]] = {
    0: ("game_time_s",),
    1: ("amber_souls", "sapphire_souls"),
    2: (
        "amber_kills",
        "sapphire_kills",
        "amber_kills_180s",
        "sapphire_kills_180s",
        "amber_alive",
        "sapphire_alive",
        "amber_souls_180s",
        "sapphire_souls_180s",
    ),
    3: (
        "amber_guardians_lost",
        "sapphire_guardians_lost",
        "amber_walkers_lost",
        "sapphire_walkers_lost",
        "amber_base_lost",
        "sapphire_base_lost",
        "amber_mid_boss",
        "sapphire_mid_boss",
    ),
}
MAX_TIER = 3


def tier_feature_keys(tier: int) -> tuple[str, ...]:
    """All contract keys a tier-``tier`` model needs (tiers ``0..tier``)."""
    return tuple(key for t in range(tier + 1) for key in TIER_KEYS[t])


ALL_FEATURE_KEYS = tier_feature_keys(MAX_TIER)

# Contract §6.2 state features. Optional: no tier requires them, so a consumer that never
# supplies them gets exactly the §2 behaviour.
EXTRA_STATE_KEYS: tuple[str, ...] = tuple(
    f"{side}_{name}"
    for name in ("souls_top_share", "souls_spread", "dead_s", "rejuv_active")
    for side in ("amber", "sapphire")
)

# ECitadelTeamObjective (verified: bulk names vs per-match ids on match 156967141).
_OBJECTIVE_KIND_BY_ID = {
    1: "guardian", 2: "guardian", 3: "guardian", 4: "guardian",
    5: "walker", 6: "walker", 7: "walker", 8: "walker",
    10: "base", 11: "base", 12: "base", 13: "base", 14: "base", 15: "base",
    9: "titan", 0: "core",
}  # fmt: skip
_OBJECTIVE_KIND_BY_PREFIX = (
    ("Tier1Lane", "guardian"),
    ("Tier2Lane", "walker"),
    ("BarrackBossLane", "base"),
    ("TitanShieldGenerator", "base"),
    ("Titan", "titan"),
    ("Core", "core"),
)


class PayloadError(ValueError):
    """The payload cannot be turned into features."""


def _team(value: Any) -> int:
    if value in (0, "Team0"):
        return 0
    if value in (1, "Team1"):
        return 1
    raise PayloadError(f"unknown team {value!r}")


def _objective_kind(objective: dict[str, Any]) -> str | None:
    name = objective.get("team_objective")
    if isinstance(name, str):
        for prefix, kind in _OBJECTIVE_KIND_BY_PREFIX:
            if name.startswith(prefix):
                return kind
        return None
    return _OBJECTIVE_KIND_BY_ID.get(objective.get("team_objective_id"))  # type: ignore[arg-type]


def _start_epoch(value: Any) -> int:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, str):
        return int(datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC).timestamp())
    raise PayloadError(f"bad start_time {value!r}")


@dataclass(frozen=True)
class NormalizedMatch:
    """Shape-independent view of one match: only what the features need."""

    match_id: int
    start_time: int
    duration_s: int
    winner: int | None  # 0 amber, 1 sapphire
    snapshot_times: tuple[int, ...]
    souls: tuple[tuple[int, ...], tuple[int, ...]]  # [team][snapshot] team net worth
    # [team][player][snapshot] per-player net worth (players in slot order)
    player_souls: tuple[tuple[tuple[int, ...], ...], tuple[tuple[int, ...], ...]]
    # [team] (death time, respawn duration, victim slot)
    deaths: tuple[tuple[tuple[int, int, int], ...], tuple[tuple[int, int, int], ...]]
    objectives: tuple[tuple[int, str, int], ...]  # (owner team, kind, destroyed_time_s > 0)
    mid_boss: tuple[tuple[int, int], ...]  # (team_claimed, destroyed_time_s)
    average_badge: int | None
    min_player_badge: int | None
    abandons: int
    heroes: tuple[tuple[int, ...], tuple[int, ...]] = ((), ())  # [team] hero ids, if present


def normalize_match(payload: dict[str, Any]) -> NormalizedMatch:
    info = payload.get("match_info", payload)
    try:
        players = info["players"]
        if len(players) != 12:
            raise PayloadError(f"{len(players)} players")
        times: tuple[int, ...] | None = None
        souls: tuple[list[list[int]], list[list[int]]] = ([], [])
        heroes: tuple[list[int], list[int]] = ([], [])
        deaths: tuple[list[tuple[int, int, int]], list[tuple[int, int, int]]] = ([], [])
        team_sizes = [0, 0]
        ranks: list[int] = []
        abandons = 0
        for player in players:
            team = _team(player["team"])
            team_sizes[team] += 1
            own = tuple(int(s["time_stamp_s"]) for s in player["stats"])
            if times is None:
                times = own
            elif own != times:
                raise PayloadError("stats snapshots are not aligned across players")
            souls[team].append([int(s["net_worth"]) for s in player["stats"]])
            hero = player.get("hero_id")
            if isinstance(hero, int) and not isinstance(hero, bool) and hero > 0:
                heroes[team].append(hero)
            if not isinstance(player.get("death_details"), list):
                raise PayloadError("death_details missing: kills and alive would be unknown")
            for death in player["death_details"]:
                deaths[team].append(
                    (
                        int(death["game_time_s"]),
                        int(death["death_duration_s"]),
                        int(player["player_slot"]),
                    )
                )
            rank = player.get("player_rank_initial_display_rank")
            if isinstance(rank, int) and rank > 0:
                ranks.append(rank)
            abandons += 1 if (player.get("abandon_match_time_s") or 0) > 0 else 0
        if team_sizes != [6, 6] or not times:
            raise PayloadError(f"teams {team_sizes}, snapshots {times}")
        if list(times) != sorted(set(times)):
            raise PayloadError("snapshot times are not strictly increasing")
        if not isinstance(info.get("objectives"), list) or not info["objectives"]:
            raise PayloadError("objectives missing: structure losses would be unknown")
        if not isinstance(info.get("mid_boss"), list):
            raise PayloadError("mid_boss missing: claims would be unknown")
        objectives = []
        for objective in info["objectives"]:
            kind = _objective_kind(objective)
            destroyed = int(objective.get("destroyed_time_s") or 0)
            if kind and destroyed > 0:
                objectives.append((_team(objective["team"]), kind, destroyed))
        mid_boss = tuple(
            (_team(entry["team_claimed"]), int(entry["destroyed_time_s"]))
            for entry in info["mid_boss"]
        )
        winner = info.get("winning_team")
        badge = info.get("average_badge")
        return NormalizedMatch(
            match_id=int(info["match_id"]),
            start_time=_start_epoch(info["start_time"]),
            duration_s=int(info["duration_s"]),
            winner=_team(winner) if winner in (0, 1, "Team0", "Team1") else None,
            snapshot_times=times,
            souls=(
                tuple(sum(col) for col in zip(*souls[0], strict=True)),
                tuple(sum(col) for col in zip(*souls[1], strict=True)),
            ),
            player_souls=(tuple(map(tuple, souls[0])), tuple(map(tuple, souls[1]))),
            deaths=(tuple(sorted(deaths[0])), tuple(sorted(deaths[1]))),
            objectives=tuple(objectives),
            mid_boss=mid_boss,
            average_badge=badge if isinstance(badge, int) and badge > 0 else None,
            min_player_badge=min(ranks) if len(ranks) == 12 else None,
            abandons=abandons,
            heroes=(
                (tuple(sorted(heroes[0])), tuple(sorted(heroes[1])))
                if len(heroes[0]) == 6 and len(heroes[1]) == 6
                else ((), ())
            ),
        )
    except (KeyError, TypeError, IndexError) as exc:
        raise PayloadError(f"malformed payload: {exc!r}") from exc


def state_at(match: NormalizedMatch, index: int) -> dict[str, float]:
    """Contract §2 features at snapshot ``index``, using only information with time <= t."""
    t = match.snapshot_times[index]
    prev_t = match.snapshot_times[index - 1] if index > 0 else 0
    features: dict[str, float] = {"game_time_s": float(t)}
    for team, side in enumerate(SIDES):
        other = 1 - team
        souls = match.souls[team][index]
        prev_souls = match.souls[team][index - 1] if index > 0 else 0
        features[f"{side}_souls"] = float(souls)
        features[f"{side}_souls_180s"] = (souls - prev_souls) * WINDOW_S / (t - prev_t)
        enemy_deaths = match.deaths[other]
        features[f"{side}_kills"] = float(sum(1 for dt, _, _ in enemy_deaths if dt <= t))
        features[f"{side}_kills_180s"] = float(
            sum(1 for dt, _, _ in enemy_deaths if t - WINDOW_S < dt <= t)
        )
        # Distinct players: death intervals of one player can overlap in the payload.
        dead = {slot for dt, dur, slot in match.deaths[team] if dt <= t < dt + dur}
        features[f"{side}_alive"] = float(6 - len(dead))
        for kind, key in (("guardian", "guardians"), ("walker", "walkers"), ("base", "base")):
            features[f"{side}_{key}_lost"] = float(
                sum(1 for own, k, dt in match.objectives if own == team and k == kind and dt <= t)
            )
        features[f"{side}_mid_boss"] = float(
            sum(
                1
                for claimed, dt in match.mid_boss
                if claimed == team and dt + MID_BOSS_CLAIM_DELAY_S <= t
            )
        )
    return features


def extra_state_at(match: NormalizedMatch, index: int) -> dict[str, float]:
    """Contract §6.2 features at snapshot ``index`` (information with time <= t only).

    * ``souls_top_share``: richest player's net worth / team net worth (1/6 if the team has 0).
    * ``souls_spread``: population standard deviation of the six player net worths.
    * ``dead_s``: respawn seconds still to wait, summed over dead players. A player with
      overlapping death intervals counts once, with the latest end.
    * ``rejuv_active``: 1 while a Rejuvenator claim of this side is within its buff window
      ``[kill + claim delay, kill + claim delay + REJUV_DURATION_S)``. The real claim happens
      6.5-10 s after the kill, so the window can be off by a few seconds; early expiry when all
      credits are used is not observable and is ignored.
    """
    t = match.snapshot_times[index]
    out: dict[str, float] = {}
    for team, side in enumerate(SIDES):
        worth = [player[index] for player in match.player_souls[team]]
        total = sum(worth)
        mean = total / len(worth)
        out[f"{side}_souls_top_share"] = max(worth) / total if total > 0 else 1.0 / len(worth)
        out[f"{side}_souls_spread"] = math.sqrt(sum((w - mean) ** 2 for w in worth) / len(worth))
        remaining: dict[int, int] = {}
        for dt, dur, slot in match.deaths[team]:
            if dt <= t < dt + dur:
                remaining[slot] = max(remaining.get(slot, 0), dt + dur - t)
        out[f"{side}_dead_s"] = float(sum(remaining.values()))
        start = MID_BOSS_CLAIM_DELAY_S
        out[f"{side}_rejuv_active"] = float(
            any(
                claimed == team and dt + start <= t < dt + start + REJUV_DURATION_S
                for claimed, dt in match.mid_boss
            )
        )
    return out


# Opt-in Mid Boss recency features (docs/reports/mid-boss.md). Not part of the §2/§6.2 rows
# and used by no shipped model: an experiment adds them with :func:`mid_boss_recency_at`.
MID_BOSS_RECENT_WINDOWS_S: tuple[int, ...] = (120, 180, 300)
MID_BOSS_DECAY_TAUS_S: tuple[int, ...] = (120, 180, 300)


def mid_boss_recency_keys() -> tuple[str, ...]:
    """Contract-style keys produced by :func:`mid_boss_recency_at`."""
    names = [f"mid_boss_recent_{n}s" for n in MID_BOSS_RECENT_WINDOWS_S]
    names += [f"mid_boss_decay_{tau}s" for tau in MID_BOSS_DECAY_TAUS_S]
    return tuple(f"{side}_{name}" for name in names for side in SIDES)


def recent_claims(
    credit_times: list[float] | tuple[float, ...], t: float, window_s: float
) -> float:
    """Claims credited in ``(t - window_s, t]``. ``credit_times`` are the game times at which a
    side's claims became observable: API kill time + :data:`MID_BOSS_CLAIM_DELAY_S` offline, the
    engine's claim time ``ct`` live. A claim credited after ``t`` is never counted."""
    return float(sum(1 for c in credit_times if t - window_s < c <= t))


def decayed_claims(credit_times: list[float] | tuple[float, ...], t: float, tau_s: float) -> float:
    """``sum exp(-(t - c) / tau_s)`` over claims credited at ``c <= t`` (1 at the claim)."""
    return float(sum(math.exp(-(t - c) / tau_s) for c in credit_times if c <= t))


def mid_boss_recency_at(match: NormalizedMatch, index: int) -> dict[str, float]:
    """Recent and exponentially decayed Mid Boss claims per side at snapshot ``index``.

    A claim is credited ``MID_BOSS_CLAIM_DELAY_S`` after the API's kill time, exactly as the
    cumulative ``{side}_mid_boss`` count, so only information with time <= t is used.
    """
    t = match.snapshot_times[index]
    out: dict[str, float] = {}
    for team, side in enumerate(SIDES):
        credits = tuple(
            float(dt + MID_BOSS_CLAIM_DELAY_S) for claimed, dt in match.mid_boss if claimed == team
        )
        for n in MID_BOSS_RECENT_WINDOWS_S:
            out[f"{side}_mid_boss_recent_{n}s"] = recent_claims(credits, t, n)
        for tau in MID_BOSS_DECAY_TAUS_S:
            out[f"{side}_mid_boss_decay_{tau}s"] = decayed_claims(credits, t, tau)
    return out


def snapshot_indices(match: NormalizedMatch) -> list[int]:
    """Snapshots that are safe to emit: never the last sample, never one at/after the end."""
    return [i for i, t in enumerate(match.snapshot_times[:-1]) if 0 < t < match.duration_s]


def snapshot_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per stats snapshot, excluding the final end-of-match sample.

    Each row holds the §2 and §6.2 features plus ``match_id``, ``start_time``, ``duration_s``,
    ``average_badge``, ``min_player_badge``, ``abandons`` and ``label`` (1 = amber won). Only the
    contract features may be fed to a model. Raises :class:`PayloadError` for a payload without
    a winner or with malformed data.
    """
    match = normalize_match(payload)
    if match.winner is None:
        raise PayloadError("no winning team")
    meta = {
        "match_id": match.match_id,
        "start_time": match.start_time,
        "duration_s": match.duration_s,
        "average_badge": match.average_badge,
        "min_player_badge": match.min_player_badge,
        "abandons": match.abandons,
        "label": 1 if match.winner == 0 else 0,
        "label_source": LABEL_SOURCE_API,
    }
    return [
        meta | state_at(match, index) | extra_state_at(match, index)
        for index in snapshot_indices(match)
    ]


def swap_sides(features: dict[str, Any]) -> dict[str, Any]:
    """Mirror a feature mapping: amber <-> sapphire (the label must be flipped by the caller)."""
    swapped = dict(features)
    for key, value in features.items():
        if key.startswith("amber_"):
            swapped["sapphire_" + key[6:]] = value
        elif key.startswith("sapphire_"):
            swapped["amber_" + key[9:]] = value
    return swapped
