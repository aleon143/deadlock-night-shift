"""Model inputs at every stats snapshot of a match, read from the database.

The same rules as the research features (``dlns_live.ml.features``), from the tables ``build``
loaded out of the same payloads:

* **Snapshots** are the stats sample times. Every sample except the last one is used if
  ``0 < t < duration``: the last is the end-of-match sample and would give the result away.
* **Souls**: the sum of the six players' ``net_worth`` at the snapshot; souls in the last
  180 s are scaled from the gain since the previous sample (``0`` before the first).
* **Kills**: deaths of the other side's players with ``t_s <= t``, and within ``(t - 180, t]``.
* **Alive**: six minus the distinct players of the side dead at ``t``
  (``t_s <= t < t_s + death_duration_s``).
* **Structures lost**: guardians, walkers and base structures (base guardians and shrines) the
  side owned and lost by ``t``; patron phases are not counted.
* **Mid Boss**: claims credited 10 s after the kill (when a viewer can see the claimant).

A match gets no timeline (``unavailable``) when a side does not have six players, a snapshot
does not have all twelve players, a death has no recorded duration, or no snapshot is usable.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

import duckdb

from dlns.winprob.model import MID_BOSS_CLAIM_DELAY_S, SIDES, WINDOW_S

#: Objective kinds counted as structures lost, mapped to the model's three groups.
STRUCTURE_GROUP = {
    "guardian": "guardians",
    "walker": "walkers",
    "base_guardian": "base",
    "shrine": "base",
}

MATCHES_SQL = """
SELECT match_id, duration_s FROM v_match_scope ORDER BY match_id
"""

TEAM_SIZES_SQL = """
SELECT match_id,
    COUNT(*) FILTER (WHERE side = 'amber') AS amber,
    COUNT(*) FILTER (WHERE side = 'sapphire') AS sapphire
FROM player_match
WHERE match_id IN (SELECT match_id FROM v_match_scope)
GROUP BY match_id
"""

SNAPSHOTS_SQL = """
SELECT sn.match_id, sn.t_s,
    SUM(sn.net_worth) FILTER (WHERE pm.side = 'amber') AS amber,
    SUM(sn.net_worth) FILTER (WHERE pm.side = 'sapphire') AS sapphire,
    COUNT(*) FILTER (WHERE pm.side = 'amber') AS amber_players,
    COUNT(*) FILTER (WHERE pm.side = 'sapphire') AS sapphire_players
FROM snapshot AS sn
JOIN player_match AS pm ON pm.match_id = sn.match_id AND pm.account_id = sn.account_id
WHERE sn.match_id IN (SELECT match_id FROM v_match_scope)
GROUP BY sn.match_id, sn.t_s
ORDER BY sn.match_id, sn.t_s
"""

DEATHS_SQL = """
SELECT d.match_id, pm.side, pm.player_slot, d.t_s, d.death_duration_s, killer.side
FROM death AS d
JOIN player_match AS pm ON pm.match_id = d.match_id AND pm.account_id = d.account_id
LEFT JOIN player_match AS killer
    ON killer.match_id = d.match_id AND killer.player_slot = d.killer_slot
WHERE d.match_id IN (SELECT match_id FROM v_match_scope)
ORDER BY d.match_id, d.t_s, pm.player_slot
"""

OBJECTIVES_RECORDED_SQL = """
SELECT DISTINCT match_id FROM objective WHERE match_id IN (SELECT match_id FROM v_match_scope)
"""

OBJECTIVES_SQL = """
SELECT match_id, lost_by_side, taken_by_side, kind, lane, destroyed_s
FROM objective
WHERE match_id IN (SELECT match_id FROM v_match_scope) AND destroyed_s IS NOT NULL
ORDER BY match_id, destroyed_s, raw_team, raw_objective_id
"""

MID_BOSS_SQL = """
SELECT match_id, claimed_by_side, t_s
FROM mid_boss
WHERE match_id IN (SELECT match_id FROM v_match_scope)
ORDER BY match_id, kill_index
"""


@dataclass(frozen=True)
class Death:
    side: str  # the side of the player who died
    slot: int
    t_s: int
    duration_s: int
    #: The killing player's side; ``None`` for a non-hero unit (``killer_slot`` 0) or none
    #: recorded. The model counts every death of the other side (research parity); key moments
    #: count only kills by a player of the other side.
    killer_side: str | None = None


@dataclass(frozen=True)
class Structure:
    lost_by_side: str
    taken_by_side: str
    kind: str
    lane: str | None
    t_s: int


@dataclass(frozen=True)
class MidBossClaim:
    claimed_by_side: str
    t_s: int  # the kill time; the claim is credited MID_BOSS_CLAIM_DELAY_S later

    @property
    def credited_s(self) -> int:
        return self.t_s + MID_BOSS_CLAIM_DELAY_S


@dataclass(frozen=True)
class Timeline:
    """What the model needs from one match, in time order."""

    match_id: int
    duration_s: int
    sample_times: tuple[int, ...]  # every stats sample, the end-of-match one included
    souls: Mapping[str, tuple[int, ...]]  # side -> team souls per sample
    deaths: tuple[Death, ...] = ()
    structures: tuple[Structure, ...] = ()
    mid_boss: tuple[MidBossClaim, ...] = ()

    def snapshot_indices(self) -> list[int]:
        """Samples the model may see: never the last one, never one at or after the end."""
        return [i for i, t in enumerate(self.sample_times[:-1]) if 0 < t < self.duration_s]

    def lead_at(self, index: int) -> int:
        """Amber souls minus sapphire souls at sample ``index``."""
        return self.souls["amber"][index] - self.souls["sapphire"][index]

    def state_at(self, index: int) -> dict[str, float]:
        """The model inputs at sample ``index``, from information with time ``<= t`` only."""
        t = self.sample_times[index]
        prev_t = self.sample_times[index - 1] if index > 0 else 0
        state: dict[str, float] = {"game_time_s": float(t)}
        for side in SIDES:
            other = SIDES[1 - SIDES.index(side)]
            souls = self.souls[side][index]
            prev = self.souls[side][index - 1] if index > 0 else 0
            state[f"{side}_souls"] = float(souls)
            state[f"{side}_souls_180s"] = (souls - prev) * WINDOW_S / (t - prev_t)
            enemy = [d for d in self.deaths if d.side == other]
            state[f"{side}_kills"] = float(sum(1 for d in enemy if d.t_s <= t))
            state[f"{side}_kills_180s"] = float(sum(1 for d in enemy if t - WINDOW_S < d.t_s <= t))
            dead = {
                d.slot for d in self.deaths if d.side == side and d.t_s <= t < d.t_s + d.duration_s
            }
            state[f"{side}_alive"] = float(6 - len(dead))
            for group in ("guardians", "walkers", "base"):
                state[f"{side}_{group}_lost"] = float(
                    sum(
                        1
                        for s in self.structures
                        if s.lost_by_side == side
                        and STRUCTURE_GROUP.get(s.kind) == group
                        and s.t_s <= t
                    )
                )
            state[f"{side}_mid_boss"] = float(
                sum(1 for c in self.mid_boss if c.claimed_by_side == side and c.credited_s <= t)
            )
        return state


@dataclass(frozen=True)
class Unavailable:
    """Why a match has no timeline (logged in tests; the page shows ``not_recorded``)."""

    reason: str


def _grouped(con: duckdb.DuckDBPyConnection, sql: str) -> dict[int, list[tuple[Any, ...]]]:
    groups: dict[int, list[tuple[Any, ...]]] = defaultdict(list)
    for row in con.execute(sql).fetchall():
        groups[int(row[0])].append(tuple(row[1:]))
    return groups


def load_timelines(con: duckdb.DuckDBPyConnection) -> dict[int, Timeline | Unavailable]:
    """A timeline, or the reason there is none, for every counted match."""
    sizes = {int(m): (int(a), int(s)) for m, a, s in con.execute(TEAM_SIZES_SQL).fetchall()}
    snapshots = _grouped(con, SNAPSHOTS_SQL)
    deaths = _grouped(con, DEATHS_SQL)
    structures = _grouped(con, OBJECTIVES_SQL)
    mid_boss = _grouped(con, MID_BOSS_SQL)
    recorded = {int(m) for (m,) in con.execute(OBJECTIVES_RECORDED_SQL).fetchall()}
    out: dict[int, Timeline | Unavailable] = {}
    for match_id, duration_s in con.execute(MATCHES_SQL).fetchall():
        if int(match_id) not in recorded:
            # No objective rows at all: structure losses are unknown, not zero (research parity).
            out[int(match_id)] = Unavailable("no objective data")
            continue
        out[int(match_id)] = _timeline(
            int(match_id),
            int(duration_s),
            sizes.get(int(match_id), (0, 0)),
            snapshots.get(int(match_id), []),
            deaths.get(int(match_id), []),
            structures.get(int(match_id), []),
            mid_boss.get(int(match_id), []),
        )
    return out


def _timeline(
    match_id: int,
    duration_s: int,
    sizes: tuple[int, int],
    snapshots: list[tuple[Any, ...]],
    deaths: list[tuple[Any, ...]],
    structures: list[tuple[Any, ...]],
    mid_boss: list[tuple[Any, ...]],
) -> Timeline | Unavailable:
    if sizes != (6, 6):
        return Unavailable("a side does not have six players")
    if any((a, s) != (6, 6) for _, _, _, a, s in snapshots):
        return Unavailable("a stats sample is missing players")
    if any(row[3] is None for row in deaths):
        return Unavailable("a death has no recorded duration")
    timeline = Timeline(
        match_id=match_id,
        duration_s=duration_s,
        sample_times=tuple(int(row[0]) for row in snapshots),
        souls={
            "amber": tuple(int(row[1]) for row in snapshots),
            "sapphire": tuple(int(row[2]) for row in snapshots),
        },
        deaths=tuple(
            Death(str(side), int(slot), int(t), int(dur), None if killer is None else str(killer))
            for side, slot, t, dur, killer in deaths
        ),
        structures=tuple(
            Structure(str(lost), str(taken), str(kind), None if lane is None else str(lane), int(t))
            for lost, taken, kind, lane, t in structures
        ),
        mid_boss=tuple(MidBossClaim(str(side), int(t)) for side, t in mid_boss),
    )
    if not timeline.snapshot_indices():
        return Unavailable("no stats sample before the end of the match")
    return timeline


def iter_states(timeline: Timeline) -> Iterator[tuple[int, dict[str, float]]]:
    """``(sample index, state)`` for every snapshot the model may see, in time order."""
    for index in timeline.snapshot_indices():
        yield index, timeline.state_at(index)
