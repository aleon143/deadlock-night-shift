"""SLMN.GG drafts: turn their records plus our match heroes into ``drafts.csv`` rows.

The module is pure except :func:`fetch_records`, which takes an ``httpx.Client`` (the CLI is
``tools/fetch_drafts.py``). A game is drafted only when both teams have 1-3 bans (equal counts)
and one SLMN team's six picks equal our amber heroes while the other's equal our sapphire heroes.
Everything else is skipped with a :class:`SkipReason` so a refresh can name it.
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence, Set
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import batched
from pathlib import Path
from typing import Any, Literal

import httpx

THEME_ID = "recSFVu5OQeJ24lBL"
THINGS_URL = "https://data.slmn.gg/things"
BATCH_SIZE = 100
CSV_HEADER = ("match_id", "order", "side", "kind", "hero_id")
MAX_BANS = 3
PICKS_PER_SIDE = 6

Side = Literal["amber", "sapphire"]
Kind = Literal["ban", "pick"]
#: Amber / sapphire -> the six hero ids that side played in our match data.
SideHeroes = Mapping[str, frozenset[int]]
Record = dict[str, Any]


@dataclass(frozen=True)
class DraftRow:
    """One ban or pick of one game; ``order`` is the draft step, or None when unknown."""

    match_id: int
    order: int | None
    side: Side
    kind: Kind
    hero_id: int


class SkipReason(StrEnum):
    """Why a SLMN game did not become draft rows."""

    NO_DRAFT = "no_draft"
    NOT_IN_REGISTRY = "not_in_registry"
    NOT_ARCHIVED = "not_archived"
    PICKS_MISMATCH = "picks_mismatch"
    BAN_SHAPE = "ban_shape"
    DUPLICATE_CODE = "duplicate_code"
    UNKNOWN_HERO = "unknown_hero"


@dataclass
class DraftReport:
    """Outcome of one assembly: drafted match ids and skipped (replay code, reason) pairs."""

    written: list[int] = field(default_factory=list)
    skipped: list[tuple[str, SkipReason]] = field(default_factory=list)


@dataclass
class SlmnRecords:
    """SLMN records by record id: ``matches`` (series), ``games`` (maps) and ``heroes``."""

    matches: dict[str, Record] = field(default_factory=dict)
    games: dict[str, Record] = field(default_factory=dict)
    heroes: dict[str, Record] = field(default_factory=dict)


class SlmnFetchError(RuntimeError):
    """The SLMN walk came back empty or incomplete; writing drafts from it would erase some."""


def _links(record: Mapping[str, Any], key: str) -> list[str]:
    value = record.get(key)
    return [str(v) for v in value] if isinstance(value, list) else []


def _unpack(payload: Any) -> list[Record]:
    """Records of one ``/things`` response: a list, a dict holding a list, or id -> record."""
    if isinstance(payload, dict):
        lists = [v for v in payload.values() if isinstance(v, list)]
        payload = lists[0] if lists else [v for v in payload.values() if isinstance(v, dict)]
    return [r for r in payload if isinstance(r, dict) and "id" in r]


def _fetch(
    client: httpx.Client, ids: Iterable[str], *, complete: str | None = None
) -> dict[str, Record]:
    """Fetch records by id; with ``complete`` (a level name) every requested id must come back."""
    out: dict[str, Record] = {}
    wanted = set(ids)
    ids = wanted
    for chunk in batched(sorted(set(ids)), BATCH_SIZE):
        response = client.post(THINGS_URL, json={"ids": ",".join(chunk)})
        response.raise_for_status()
        got = _unpack(response.json())
        for record in got:
            out[str(record["id"])] = record
        if len(got) < len(chunk):
            print(f"warning: asked for {len(chunk)} SLMN records, got {len(got)}", file=sys.stderr)
    missing = sorted(wanted - out.keys())
    if complete and missing:
        shown = ", ".join(missing[:5]) + (" ..." if len(missing) > 5 else "")
        raise SlmnFetchError(f"SLMN returned no {complete} record for {len(missing)} ids: {shown}")
    return out


def fetch_records(client: httpx.Client, theme_id: str = THEME_ID) -> SlmnRecords:
    """Walk theme -> event -> matches -> games -> heroes through the batch endpoint."""
    themes = _fetch(client, [theme_id])
    if not themes:
        raise SlmnFetchError(f"SLMN theme {theme_id} not found")
    events = _fetch(
        client, (i for t in themes.values() for i in _links(t, "event")), complete="event"
    )
    if not events:
        raise SlmnFetchError("SLMN theme returned no events")
    matches = _fetch(
        client, (i for e in events.values() for i in _links(e, "matches")), complete="match"
    )
    if not matches:
        raise SlmnFetchError("SLMN events returned no matches")
    games = _fetch(
        client, (i for m in matches.values() for i in _links(m, "maps")), complete="game"
    )
    if not games:
        raise SlmnFetchError("SLMN matches listed no games")
    hero_ids = {
        i
        for g in games.values()
        for key in (
            "team_1_bans",
            "team_2_bans",
            "team_1_picks",
            "team_2_picks",
            "team_1_ordered_heroes",
            "team_2_ordered_heroes",
        )
        for i in _links(g, key)
    }
    return SlmnRecords(
        matches=matches, games=games, heroes=_fetch(client, hero_ids, complete="hero")
    )


def _hero_ids(records: SlmnRecords, game: Record, key: str) -> list[int] | None:
    """Game-engine hero ids of a link list, or None when a record is missing or malformed."""
    out: list[int] = []
    for rec_id in _links(game, key):
        hero = records.heroes.get(rec_id)
        value = _positive_int(hero.get("internal_game_id")) if hero else None
        if value is None:
            return None
        out.append(value)
    return out


def _positive_int(value: object) -> int | None:
    """A positive integer, or a decimal string of one; None for anything else."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        return int(value) if int(value) > 0 else None
    return None


def _ordered_steps(
    game: Record,
    match: Record | None,
    bans: Mapping[int, list[int]],
    ordered: Mapping[int, list[int]],
    picks: Mapping[int, list[int]],
) -> list[tuple[int, Kind, int]] | None:
    """Draft steps as (SLMN team, kind, hero id), or None when order cannot be trusted."""
    raw = match.get("pick_ban_order") if match else None
    if not isinstance(raw, str) or not raw.strip():
        return None
    if any(len(ordered[t]) != PICKS_PER_SIDE or set(ordered[t]) != set(picks[t]) for t in (1, 2)):
        return None
    flip = bool(game.get("flip_pick_ban_order"))
    seen = {(t, k): 0 for t in (1, 2) for k in ("ban", "pick")}
    steps: list[tuple[int, Kind, int]] = []
    for token in (t.strip() for t in raw.split(",")):
        kind_text, team_text = token[:-1], token[-1:]
        if kind_text not in ("ban", "pick") or team_text not in ("1", "2"):
            return None
        kind: Kind = "ban" if kind_text == "ban" else "pick"
        team = int(team_text)
        if flip:
            team = 3 - team
        pool = bans[team] if kind == "ban" else ordered[team]
        index = seen[(team, kind)]
        if index >= len(pool):
            return None
        steps.append((team, kind, pool[index]))
        seen[(team, kind)] += 1
    if any(seen[(t, "ban")] != len(bans[t]) or seen[(t, "pick")] != PICKS_PER_SIDE for t in (1, 2)):
        return None
    return steps


def assemble_drafts(
    records: SlmnRecords, sides: Mapping[int, SideHeroes], counted: Set[int]
) -> tuple[list[DraftRow], DraftReport]:
    """Validate every SLMN game against our match data and expand it to draft rows."""
    report = DraftReport()
    rows: list[DraftRow] = []
    code_of = {gid: str(g.get("replay_code") or gid) for gid, g in records.games.items()}
    code_counts = Counter(code_of.values())

    def skip(code: str, reason: SkipReason) -> None:
        report.skipped.append((code, reason))

    for game_id in sorted(records.games, key=lambda g: (code_of[g], g)):
        game, code = records.games[game_id], code_of[game_id]
        if code_counts[code] > 1:
            skip(code, SkipReason.DUPLICATE_CODE)
            continue
        if not code.isdecimal() or int(code) not in counted:
            skip(code, SkipReason.NOT_IN_REGISTRY)
            continue
        match_id = int(code)
        bans = {t: _hero_ids(records, game, f"team_{t}_bans") for t in (1, 2)}
        picks = {t: _hero_ids(records, game, f"team_{t}_picks") for t in (1, 2)}
        ordered = {t: _hero_ids(records, game, f"team_{t}_ordered_heroes") for t in (1, 2)}
        n1, n2 = len(_links(game, "team_1_bans")), len(_links(game, "team_2_bans"))
        if n1 == 0 and n2 == 0:
            skip(code, SkipReason.NO_DRAFT)
            continue
        if n1 != n2 or not 1 <= n1 <= MAX_BANS:
            skip(code, SkipReason.BAN_SHAPE)
            continue
        if match_id not in sides:
            skip(code, SkipReason.NOT_ARCHIVED)
            continue
        if any(v is None for v in (*bans.values(), *picks.values())):
            skip(code, SkipReason.UNKNOWN_HERO)
            continue
        ban_lists = {t: v for t, v in bans.items() if v is not None}
        pick_lists = {t: v for t, v in picks.items() if v is not None}
        team_side = _team_sides(pick_lists, sides[match_id])
        if team_side is None:
            skip(code, SkipReason.PICKS_MISMATCH)
            continue
        every_hero = [h for lists in (ban_lists, pick_lists) for ids in lists.values() for h in ids]
        if len(set(every_hero)) != len(every_hero):
            skip(code, SkipReason.BAN_SHAPE)
            continue
        order_lists = {t: v if v is not None else [] for t, v in ordered.items()}
        steps = _ordered_steps(
            game,
            records.matches.get(next(iter(_links(game, "match")), "")),
            ban_lists,
            order_lists,
            pick_lists,
        )
        if steps is not None:
            game_rows = [
                DraftRow(match_id, n, team_side[team], kind, hero)
                for n, (team, kind, hero) in enumerate(steps, start=1)
            ]
        else:
            game_rows = [
                DraftRow(match_id, None, team_side[t], kind, hero)
                for t in (1, 2)
                for kind, pool in _kind_pools(ban_lists[t], pick_lists[t])
                for hero in pool
            ]
        rows.extend(game_rows)
        report.written.append(match_id)
    report.written.sort()
    return rows, report


def _kind_pools(bans: list[int], picks: list[int]) -> list[tuple[Kind, list[int]]]:
    return [("ban", bans), ("pick", picks)]


def _team_sides(picks: Mapping[int, list[int]], heroes: SideHeroes) -> dict[int, Side] | None:
    """SLMN team number -> our side, when each team's six picks equal one side's heroes."""
    amber, sapphire = heroes["amber"], heroes["sapphire"]
    one, two = frozenset(picks[1]), frozenset(picks[2])
    if any(len(p) != PICKS_PER_SIDE for p in picks.values()):
        return None
    if one == amber and two == sapphire:
        return {1: "amber", 2: "sapphire"}
    if one == sapphire and two == amber:
        return {1: "sapphire", 2: "amber"}
    return None


def write_drafts_csv(path: Path, rows: Sequence[DraftRow]) -> None:
    """Write ``rows`` sorted by match, order, side, kind and hero; empty cell for no order."""
    ordered = sorted(
        rows,
        key=lambda r: (
            r.match_id,
            r.order is None,
            r.order or 0,
            r.side,
            r.kind,
            r.hero_id,
        ),
    )
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(CSV_HEADER)
        for r in ordered:
            writer.writerow(
                [r.match_id, "" if r.order is None else r.order, r.side, r.kind, r.hero_id]
            )


__all__ = (
    "DraftReport",
    "DraftRow",
    "SideHeroes",
    "SkipReason",
    "SlmnFetchError",
    "SlmnRecords",
    "assemble_drafts",
    "fetch_records",
    "write_drafts_csv",
)
