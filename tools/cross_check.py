"""Statistical cross-check of ten real matches against independent sources (plan §11, §17).

The dashboard is judged on statistical accuracy, so our numbers must agree with what other
tools show for the same games, and every disagreement must have a known cause. This script
compares, per player and per match, K/D/A, souls (``net_worth``), damage, healing, hero,
duration and the winning side/team between:

* **ours**: the built DuckDB database (``player_match``, ``match``, ``match_side``), and the
  exported ``pages/match/{id}.json`` (checked against the database, so an export bug shows);
* **dlns-stats**: the server-rendered snapshot table of ``https://dlns-stats.co.uk/matches/{id}``.
  The JSON API under ``/db/`` is disallowed by robots.txt and is **never** called; when a page
  has no server-rendered table it is recorded as unusable and skipped;
* **deadlock-api analytics**: ``/v1/analytics/hero-stats`` and ``/v1/analytics/game-stats``
  restricted to a one-match id window (``min_match_id = max_match_id``), a ±1 day time window,
  ``match_mode=private_lobby``, and the roster's account ids. With a one-id window the sums are
  exactly one match, so they compare value for value (no contamination from other lobbies).

Usage (needs the network; run by hand, never in CI)::

    uv run python tools/cross_check.py --db data/dlns.duckdb --pages site/public/data/pages \\
        --cache /tmp/dlns-cross-check --out /tmp/dlns-cross-check/report.json

Fetched responses are cached under ``--cache``, so reruns make no requests. Requests carry a
generic User-Agent and no personal data; dlns-stats is fetched at most once per 1.5 s and
deadlock-api at most 4 times per second.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

USER_AGENT = "dlns-cross-check/0.1"
DLNS_BASE = "https://dlns-stats.co.uk"
API_BASE = "https://api.deadlock-api.com"
DLNS_INTERVAL_S = 1.5
API_INTERVAL_S = 0.25
TIME_WINDOW_S = 86_400

SIDES = ("amber", "sapphire")
PLAYER_STATS = ("hero_id", "side", "kills", "deaths", "assists", "net_worth", "damage", "healing")
PLAYER_EXTRA_STATS = ("last_hits", "denies", "level")
SIDE_ERROR = "side_attribution"


@dataclass(frozen=True)
class Selected:
    """One match of the sample and why it is in it (the reason goes into the report)."""

    match_id: int
    reason: str
    on_dlns_stats: bool = True


# Chosen to cover the ways a match can be unusual; see docs/research/cross-check.md.
MATCHES: tuple[Selected, ...] = (
    Selected(38787362, "week 1, NA finals g1: earliest weeks, NA, the audit's reference page"),
    Selected(38784717, "week 1, EU finals g2: earliest weeks, EU"),
    Selected(40948993, "week 4, EU finals g2: registry sides flagged as reversed"),
    Selected(47920488, "week 16, EU finals g2: most pauses of a weekly game (12, 280 s)"),
    Selected(70483196, "week 31, EU finals g2: longest weekly game (3056 s)"),
    Selected(111701120, "week 59, NA qualifier g2: recent, shortest eligible game (899 s)"),
    Selected(85620955, "Open 1: eligible_no_sides, shortest counted game (663 s)"),
    Selected(143856448, "week 66: most recent week, eligible_no_sides (no registry sides)"),
    Selected(152324662, "Shift #06 APAC finals g1: API only (not on dlns-stats)", False),
    Selected(152343093, "Shift #06 APAC finals g2: API only (not on dlns-stats)", False),
)


# --------------------------------------------------------------------------- records


@dataclass(frozen=True)
class PlayerLine:
    """One player's line as a source reports it; ``None`` means the source does not show it."""

    account_id: int | None
    hero_id: int | None
    side: str | None = None
    team: str | None = None
    kills: int | None = None
    deaths: int | None = None
    assists: int | None = None
    net_worth: int | None = None
    damage: int | None = None
    healing: int | None = None
    last_hits: int | None = None
    denies: int | None = None
    level: int | None = None
    won: bool | None = None


@dataclass(frozen=True)
class MatchLine:
    """A match as one source reports it. ``teams`` maps side to team name where known."""

    match_id: int
    duration_s: int | None
    winning_side: str | None
    winning_team: str | None
    teams: Mapping[str, str | None]
    players: tuple[PlayerLine, ...]
    start_unix: int | None = None


@dataclass(frozen=True)
class Diff:
    """One disagreement between our value and a source's value, with its likely cause."""

    match_id: int
    source: str
    subject: str
    stat: str
    ours: Any
    theirs: Any
    cause: str = "unexplained"


@dataclass
class Tally:
    """How many values were compared and how many agreed, per (source, stat)."""

    compared: Counter[tuple[str, str]] = field(default_factory=Counter)
    agreed: Counter[tuple[str, str]] = field(default_factory=Counter)

    def add(self, source: str, stat: str, same: bool) -> None:
        self.compared[(source, stat)] += 1
        if same:
            self.agreed[(source, stat)] += 1


# --------------------------------------------------------------------------- ours


def load_ours(con: Any, match_id: int) -> MatchLine:
    """Read one match from the database, using the same columns the export and facts use."""
    row = con.execute(
        "SELECT duration_s, winning_side, epoch(start_time)::BIGINT FROM match WHERE match_id = ?",
        [match_id],
    ).fetchone()
    if row is None:
        raise LookupError(f"match {match_id} is not in the database")
    duration_s, winning_side, start_unix = row
    teams: dict[str, str | None] = {}
    for side, name in con.execute(
        "SELECT ms.side, t.display_name FROM match_side ms "
        "LEFT JOIN team t ON t.team_id = ms.team_id WHERE ms.match_id = ?",
        [match_id],
    ).fetchall():
        teams[side] = name
    players = tuple(
        PlayerLine(
            account_id=r[0],
            hero_id=r[1],
            side=r[2],
            team=teams.get(r[2]),
            kills=r[3],
            deaths=r[4],
            assists=r[5],
            net_worth=r[6],
            damage=r[7],
            healing=r[8],
            last_hits=r[9],
            denies=r[10],
            level=r[11],
            won=r[2] == winning_side,
        )
        for r in con.execute(
            "SELECT account_id, hero_id, side, kills, deaths, assists, net_worth, damage, "
            "healing, last_hits, denies, level FROM player_match WHERE match_id = ? "
            "ORDER BY player_slot",
            [match_id],
        ).fetchall()
    )
    return MatchLine(
        match_id=match_id,
        duration_s=duration_s,
        winning_side=winning_side,
        winning_team=teams.get(winning_side),
        teams=teams,
        players=players,
        start_unix=start_unix,
    )


def load_aliases(con: Any) -> dict[str, set[str]]:
    """Every name a team has been known by (casefolded), so a renamed team still matches."""
    names: dict[str, set[str]] = {}
    for team_name, alias in con.execute(
        "SELECT t.display_name, a.alias FROM team t LEFT JOIN team_alias a USING (team_id)"
    ).fetchall():
        bucket = names.setdefault(team_name.casefold(), {team_name.casefold()})
        if alias:
            bucket.add(alias.casefold())
    return names


def parse_export_page(page: Mapping[str, Any]) -> MatchLine:
    """Turn an exported ``pages/match/{id}.json`` into a MatchLine (to compare with the DB)."""
    header = page["header"]
    teams: dict[str, str | None] = {}
    players: list[PlayerLine] = []
    for side in page["sides"]:
        team = side.get("team")
        teams[side["side"]] = team["name"] if team else None
        for p in side["players"]:
            players.append(
                PlayerLine(
                    account_id=p["player"]["account_id"],
                    hero_id=p["hero"]["hero_id"],
                    side=side["side"],
                    team=teams[side["side"]],
                    kills=p["kills"],
                    deaths=p["deaths"],
                    assists=p["assists"],
                    net_worth=p["net_worth"],
                    damage=p["damage"].get("value"),
                    healing=p["healing"].get("value"),
                    last_hits=p["last_hits"],
                    denies=p["denies"],
                    level=p["level"],
                    won=side["won"],
                )
            )
    winning_side = header["winning_side"]
    return MatchLine(
        match_id=header["match_id"],
        duration_s=header["duration_s"],
        winning_side=winning_side,
        winning_team=teams.get(winning_side),
        teams=teams,
        players=tuple(players),
    )


ROSTER_WINDOW_DAYS = 14

ROSTER_SQL = f"""
SELECT pm.side, other.team_id, COUNT(*) AS appearances
FROM player_match AS pm
JOIN match AS m ON m.match_id = pm.match_id
JOIN player_match AS other ON other.account_id = pm.account_id AND other.match_id <> pm.match_id
JOIN match AS om ON om.match_id = other.match_id
WHERE pm.match_id = ? AND other.team_id IS NOT NULL
    AND abs(epoch(om.start_time) - epoch(m.start_time)) <= {ROSTER_WINDOW_DAYS} * 86400
GROUP BY ALL
"""


def roster_majority(rows: Iterable[tuple[str, str, int]]) -> dict[str, str | None]:
    """Per side, the team its six accounts played for most in the other games nearby.

    The registry's side for a game comes from one feed field; the rosters are independent of
    it. If the accounts on our amber side mostly play for the team the registry puts on
    sapphire, the game row has its sides reversed. A side whose top team has no strict
    majority of the appearances is undecided (None) and not compared.
    """
    by_side: dict[str, Counter[str]] = {}
    for side, team_id, n in rows:
        by_side.setdefault(side, Counter())[team_id] += n
    result: dict[str, str | None] = {}
    for side, counts in by_side.items():
        team_id, top = counts.most_common(1)[0]
        result[side] = team_id if top * 2 > sum(counts.values()) else None
    return result


def compare_rosters(
    match_id: int,
    registry: Mapping[str, str | None],
    majority: Mapping[str, str | None],
    tally: Tally,
) -> list[Diff]:
    """Registry team per side against the roster-majority team per side."""
    diffs: list[Diff] = []
    for side in SIDES:
        ours, theirs = registry.get(side), majority.get(side)
        if ours is None or theirs is None:
            continue
        tally.add("rosters", "team", ours == theirs)
        if ours != theirs:
            diffs.append(
                Diff(match_id, "rosters", f"{side} side", "team", ours, theirs, SIDE_ERROR)
            )
    return diffs


# --------------------------------------------------------------------------- dlns-stats

_ROW = re.compile(
    r"<tr><td><a href=\"/player/(\d+)\">.*?</a></td><td><a href=\"/hero/(\d+)\">.*?</a></td>"
    r"<td>(\d+)/(\d+)/(\d+)</td><td>([\d,]+)</td><td>([\d,]+)</td><td>(Win|Loss)</td></tr>"
)
_TEAM_TABLE = re.compile(r"<h3>(.*?)</h3><table>(.*?)</table>", re.S)
_SUMMARY = re.compile(r"<h1>.*?</h1><p>(.*?)</p>", re.S)
# The summary is "Night Shift · Week 1 · ... · <team> won in 22:50"; the team is the last part.
_WON_IN = re.compile(r"(?:^|·)\s*([^·]+?) won in ((?:\d+:)?\d+:\d\d)\s*$")


def parse_duration(text: str) -> int:
    """``22:50`` or ``1:02:03`` to seconds."""
    seconds = 0
    for part in text.split(":"):
        seconds = seconds * 60 + int(part)
    return seconds


def parse_dlns_page(page_html: str, match_id: int) -> MatchLine | None:
    """Read the server-rendered snapshot of a dlns-stats match page.

    Returns None when the page carries no scoreboard table: then the numbers exist only in
    the client-rendered app, which loads them from the disallowed ``/db/`` API.
    """
    tables = _TEAM_TABLE.findall(page_html)
    if not tables:
        return None
    players: list[PlayerLine] = []
    for raw_team, body in tables:
        team = html.unescape(raw_team).strip()
        for m in _ROW.finditer(body):
            players.append(
                PlayerLine(
                    account_id=int(m.group(1)),
                    hero_id=int(m.group(2)),
                    team=team,
                    kills=int(m.group(3)),
                    deaths=int(m.group(4)),
                    assists=int(m.group(5)),
                    net_worth=int(m.group(6).replace(",", "")),
                    damage=int(m.group(7).replace(",", "")),
                    won=m.group(8) == "Win",
                )
            )
    if not players:
        return None
    duration_s: int | None = None
    winning_team: str | None = None
    summary = _SUMMARY.search(page_html)
    if summary:
        won = _WON_IN.search(html.unescape(summary.group(1)).strip())
        if won:
            winning_team = won.group(1).strip()
            duration_s = parse_duration(won.group(2))
    return MatchLine(
        match_id=match_id,
        duration_s=duration_s,
        winning_side=None,
        winning_team=winning_team,
        teams={},
        players=tuple(players),
    )


# --------------------------------------------------------------------------- deadlock-api


def api_params(match_id: int, start_unix: int, account_ids: Iterable[int]) -> dict[str, str]:
    """The tight filter: one match id, ±1 day, private lobbies, and the given accounts.

    ``min_unix_timestamp`` must be set: the analytics endpoints default to the last 30 days
    and silently return ``[]`` for older matches otherwise.
    """
    return {
        "match_mode": "private_lobby",
        "game_mode": "normal",
        "min_match_id": str(match_id),
        "max_match_id": str(match_id),
        "min_unix_timestamp": str(start_unix - TIME_WINDOW_S),
        "max_unix_timestamp": str(start_unix + TIME_WINDOW_S),
        "account_ids": ",".join(str(a) for a in sorted(account_ids)),
    }


def _round(value: Any) -> int | None:
    return None if value is None else round(float(value))


def build_api_line(
    match_id: int,
    game_stats: Sequence[Mapping[str, Any]],
    hero_stats: Sequence[Mapping[str, Any]],
    per_account: Mapping[int, tuple[Sequence[Mapping[str, Any]], Sequence[Mapping[str, Any]]]],
) -> MatchLine:
    """Combine the analytics responses into one MatchLine.

    ``game_stats`` and ``hero_stats`` are the roster-filtered calls (match totals and one row
    per hero). ``per_account`` holds, per account, its own ``(hero_stats, game_stats)`` rows:
    they tie an account to its hero and give healing, which hero-stats lacks. A player's side
    is the winning side if the hero row has a win, else the other side.
    """
    winning_side: str | None = None
    duration_s: int | None = None
    if game_stats:
        g = game_stats[0]
        duration_s = _round(g.get("avg_duration_s"))
        if g.get("team0_wins") == 1 and g.get("team1_wins") == 0:
            winning_side = "amber"
        elif g.get("team1_wins") == 1 and g.get("team0_wins") == 0:
            winning_side = "sapphire"
    loser = {"amber": "sapphire", "sapphire": "amber"}.get(winning_side or "")

    def side_of(won: bool | None) -> str | None:
        if won is None or winning_side is None:
            return None
        return winning_side if won else loser

    by_hero = {int(h["hero_id"]): h for h in hero_stats}
    players: list[PlayerLine] = []
    seen_heroes: set[int] = set()
    for account_id, (acct_heroes, acct_games) in sorted(per_account.items()):
        hero = acct_heroes[0] if len(acct_heroes) == 1 else None
        game = acct_games[0] if len(acct_games) == 1 else None
        hero_id = int(hero["hero_id"]) if hero else None
        roster_row = by_hero.get(hero_id) if hero_id is not None else None
        if hero_id is not None:
            seen_heroes.add(hero_id)
        won = bool(hero["wins"]) if hero else None
        players.append(
            PlayerLine(
                account_id=account_id,
                hero_id=hero_id,
                side=side_of(won),
                kills=_pick(hero, roster_row, "total_kills"),
                deaths=_pick(hero, roster_row, "total_deaths"),
                assists=_pick(hero, roster_row, "total_assists"),
                net_worth=_pick(hero, roster_row, "total_net_worth"),
                damage=_pick(hero, roster_row, "total_player_damage"),
                healing=_round(game.get("avg_player_healing")) if game else None,
                last_hits=_pick(hero, roster_row, "total_last_hits"),
                denies=_pick(hero, roster_row, "total_denies"),
                level=_round(game.get("avg_ending_level")) if game else None,
                won=won,
            )
        )
    # Heroes the roster call returned that no account claimed (should never happen).
    for hero_id, row in sorted(by_hero.items()):
        if hero_id not in seen_heroes:
            players.append(
                PlayerLine(account_id=None, hero_id=hero_id, kills=_round(row["total_kills"]))
            )
    return MatchLine(
        match_id=match_id,
        duration_s=duration_s,
        winning_side=winning_side,
        winning_team=None,
        teams={},
        players=tuple(players),
    )


def _pick(own: Mapping[str, Any] | None, roster: Mapping[str, Any] | None, key: str) -> int | None:
    """The per-account value; if the roster call disagrees, the roster value is ignored here
    but the mismatch is caught by ``api_self_check``."""
    if own is not None:
        return _round(own.get(key))
    if roster is not None:
        return _round(roster.get(key))
    return None


def api_self_check(
    match_id: int,
    hero_stats: Sequence[Mapping[str, Any]],
    per_account: Mapping[int, tuple[Sequence[Mapping[str, Any]], Sequence[Mapping[str, Any]]]],
) -> list[Diff]:
    """The roster call and the twelve single-account calls must describe the same rows."""
    diffs: list[Diff] = []
    by_hero = {int(h["hero_id"]): h for h in hero_stats}
    for account_id, (acct_heroes, _) in sorted(per_account.items()):
        if len(acct_heroes) != 1:
            diffs.append(Diff(match_id, "api", f"player {account_id}", "rows", 1, len(acct_heroes)))
            continue
        row = acct_heroes[0]
        roster_row = by_hero.get(int(row["hero_id"]))
        if roster_row is None:
            diffs.append(
                Diff(match_id, "api", f"player {account_id}", "roster_hero", row["hero_id"], None)
            )
            continue
        for key in ("total_kills", "total_deaths", "total_assists", "total_net_worth"):
            if row.get(key) != roster_row.get(key):
                diffs.append(
                    Diff(
                        match_id,
                        "api",
                        f"player {account_id}",
                        f"roster_{key}",
                        row.get(key),
                        roster_row.get(key),
                    )
                )
    return diffs


# --------------------------------------------------------------------------- comparison


def _team_matches(ours: str | None, theirs: str | None, aliases: Mapping[str, set[str]]) -> bool:
    if ours is None or theirs is None:
        return ours is None and theirs is None
    known = aliases.get(ours.casefold(), {ours.casefold()})
    return theirs.casefold() in known


def compare(
    ours: MatchLine,
    theirs: MatchLine,
    source: str,
    tally: Tally,
    aliases: Mapping[str, set[str]] | None = None,
) -> list[Diff]:
    """Compare a source's view of a match with ours, value by value.

    Players are paired by account id (every source here has it). A value a source does not
    show (``None``) is not compared. Team names are compared through the alias table and only
    when both sides name a team; ``eligible_no_sides`` games have no team on our side, which
    is a known gap, not a disagreement.
    """
    aliases = aliases or {}
    diffs: list[Diff] = []
    mid = ours.match_id

    def check(subject: str, stat: str, a: Any, b: Any, cause: str = "unexplained") -> None:
        if a is None or b is None:
            return
        same = a == b
        tally.add(source, stat, same)
        if not same:
            diffs.append(Diff(mid, source, subject, stat, a, b, cause))

    check("match", "duration_s", ours.duration_s, theirs.duration_s)
    check("match", "winning_side", ours.winning_side, theirs.winning_side)
    check("match", "players", len(ours.players), len(theirs.players))

    mine = {p.account_id: p for p in ours.players}
    for p in theirs.players:
        subject = f"player {p.account_id}"
        q = mine.get(p.account_id) if p.account_id is not None else None
        if q is None:
            tally.add(source, "account_id", False)
            diffs.append(Diff(mid, source, f"hero {p.hero_id}", "account_id", None, p.account_id))
            continue
        tally.add(source, "account_id", True)
        for stat in PLAYER_STATS + PLAYER_EXTRA_STATS:
            check(subject, stat, getattr(q, stat), getattr(p, stat))
        check(subject, "won", q.won, p.won)

    diffs.extend(_compare_teams(ours, theirs, source, tally, aliases))
    return diffs


def _compare_teams(
    ours: MatchLine,
    theirs: MatchLine,
    source: str,
    tally: Tally,
    aliases: Mapping[str, set[str]],
) -> list[Diff]:
    """Which team the source puts each group of players on, against our side's team.

    dlns-stats groups players under a team heading but never names sides. We take the side
    most of those players have in our data and compare that side's registry team with the
    heading. A mismatch means the registry attached the teams to the wrong sides.
    """
    diffs: list[Diff] = []
    mine = {p.account_id: p for p in ours.players}
    groups: dict[str, list[PlayerLine]] = {}
    for p in theirs.players:
        if p.team is not None:
            groups.setdefault(p.team, []).append(p)
    for team, members in groups.items():
        sides = Counter(mine[p.account_id].side for p in members if p.account_id in mine)
        if not sides:
            continue
        side, _ = sides.most_common(1)[0]
        our_team = ours.teams.get(side or "")
        if our_team is None:
            continue
        same = _team_matches(our_team, team, aliases)
        tally.add(source, "team", same)
        if not same:
            diffs.append(
                Diff(
                    ours.match_id,
                    source,
                    f"{side} side",
                    "team",
                    our_team,
                    team,
                    "side_attribution",
                )
            )
    if ours.winning_team is not None and theirs.winning_team is not None:
        same = _team_matches(ours.winning_team, theirs.winning_team, aliases)
        tally.add(source, "winning_team", same)
        if not same:
            cause = SIDE_ERROR if any(d.stat == "team" for d in diffs) else "unexplained"
            diffs.append(
                Diff(
                    ours.match_id,
                    source,
                    "match",
                    "winning_team",
                    ours.winning_team,
                    theirs.winning_team,
                    cause,
                )
            )
    return diffs


# --------------------------------------------------------------------------- fetching


class Fetcher:
    """GETs with an on-disk cache and a minimum interval per host (only for real requests)."""

    def __init__(self, cache: Path, get: Callable[[str], tuple[int, str]] | None = None) -> None:
        self.cache = cache
        self._get = get or _httpx_get
        self._last: dict[str, float] = {}
        self.requests = 0

    def fetch(self, url: str, key: str, interval_s: float) -> tuple[int, str]:
        path = self.cache / key
        if path.exists():
            head, _, cached = path.read_text(encoding="utf-8").partition("\n")
            return int(head), cached
        check_allowed(url)
        host = url.split("/")[2]
        wait = self._last.get(host, 0.0) + interval_s - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        status, body = self._get(url)
        self._last[host] = time.monotonic()
        self.requests += 1
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{status}\n{body}", encoding="utf-8")
        return status, body


def check_allowed(url: str) -> None:
    """Refuse dlns-stats ``/db/`` URLs: robots.txt disallows them, whatever the caller wants."""
    if url.startswith(DLNS_BASE + "/db/") or url.startswith(DLNS_BASE + "/db?"):
        raise ValueError(f"{url}: dlns-stats /db/ is disallowed by robots.txt")


def _httpx_get(url: str) -> tuple[int, str]:
    import httpx

    check_allowed(url)
    response = httpx.get(url, headers={"User-Agent": USER_AGENT}, timeout=30.0)
    return response.status_code, response.text


def fetch_dlns(fetcher: Fetcher, match_id: int) -> tuple[str, MatchLine | None]:
    """Fetch and parse one dlns-stats match page; the status string explains a None."""
    status, body = fetcher.fetch(
        f"{DLNS_BASE}/matches/{match_id}", f"dlns/{match_id}.html", DLNS_INTERVAL_S
    )
    if status != 200:
        return f"HTTP {status}", None
    line = parse_dlns_page(body, match_id)
    if line is None:
        return "no server-rendered scoreboard (data only via disallowed /db/)", None
    return "ok", line


def _api_json(fetcher: Fetcher, endpoint: str, params: Mapping[str, str], key: str) -> Any:
    url = f"{API_BASE}{endpoint}?{urlencode(params)}"
    status, body = fetcher.fetch(url, key, API_INTERVAL_S)
    if status != 200:
        raise RuntimeError(f"{url}: HTTP {status}: {body[:200]}")
    return json.loads(body)


def fetch_api(fetcher: Fetcher, ours: MatchLine) -> tuple[MatchLine, list[Diff]]:
    """Run the roster-filtered and the single-account analytics calls for one match."""
    assert ours.start_unix is not None
    mid = ours.match_id
    roster = [p.account_id for p in ours.players if p.account_id is not None]
    params = api_params(mid, ours.start_unix, roster)
    game = _api_json(fetcher, "/v1/analytics/game-stats", params, f"api/{mid}/game-stats.json")
    heroes = _api_json(fetcher, "/v1/analytics/hero-stats", params, f"api/{mid}/hero-stats.json")
    per_account: dict[int, tuple[Any, Any]] = {}
    for account_id in roster:
        one = api_params(mid, ours.start_unix, [account_id])
        per_account[account_id] = (
            _api_json(
                fetcher, "/v1/analytics/hero-stats", one, f"api/{mid}/hero-stats-{account_id}.json"
            ),
            _api_json(
                fetcher, "/v1/analytics/game-stats", one, f"api/{mid}/game-stats-{account_id}.json"
            ),
        )
    line = build_api_line(mid, game, heroes, per_account)
    return line, api_self_check(mid, heroes, per_account)


# --------------------------------------------------------------------------- report


def render_markdown(
    results: Sequence[Mapping[str, Any]], tally: Tally, diffs: Sequence[Diff]
) -> str:
    """A summary for docs/research/cross-check.md: per-stat agreement, then every diff."""
    lines = ["| Match | dlns-stats | API | Export | Diffs |", "|---|---|---|---|---|"]
    for r in results:
        n = sum(1 for d in diffs if d.match_id == r["match_id"])
        lines.append(
            f"| {r['match_id']} | {r['dlns_status']} | {r['api_status']} | "
            f"{r['export_status']} | {n} |"
        )
    lines += ["", "| Source | Stat | Compared | Agreed |", "|---|---|---|---|"]
    for source, stat in sorted(tally.compared):
        lines.append(
            f"| {source} | {stat} | {tally.compared[(source, stat)]} | "
            f"{tally.agreed[(source, stat)]} |"
        )
    lines += ["", "| Match | Source | Subject | Stat | Ours | Theirs | Cause |"]
    lines.append("|---|---|---|---|---|---|---|")
    for d in diffs:
        lines.append(
            f"| {d.match_id} | {d.source} | {d.subject} | {d.stat} | {d.ours} | {d.theirs} | "
            f"{d.cause} |"
        )
    return "\n".join(lines) + "\n"


def run(
    db: Path,
    pages: Path | None,
    fetcher: Fetcher,
    matches: Sequence[Selected] = MATCHES,
    *,
    use_dlns: bool = True,
    use_api: bool = True,
) -> tuple[list[dict[str, Any]], Tally, list[Diff]]:
    """Compare every selected match with every usable source."""
    import duckdb

    con = duckdb.connect(str(db), read_only=True)
    try:
        aliases = load_aliases(con)
        tally = Tally()
        diffs: list[Diff] = []
        results: list[dict[str, Any]] = []
        for sel in matches:
            ours = load_ours(con, sel.match_id)
            result: dict[str, Any] = {
                "match_id": sel.match_id,
                "reason": sel.reason,
                "duration_s": ours.duration_s,
                "winning_side": ours.winning_side,
                "teams": dict(ours.teams),
            }
            page_path = pages / "match" / f"{sel.match_id}.json" if pages else None
            if page_path and page_path.exists():
                page = json.loads(page_path.read_text(encoding="utf-8"))
                diffs += compare(ours, parse_export_page(page), "export", tally, aliases)
                result["export_status"] = "ok"
            else:
                result["export_status"] = "not given"
            if not use_dlns:
                result["dlns_status"] = "skipped"
            elif not sel.on_dlns_stats:
                result["dlns_status"] = "not on dlns-stats"
            else:
                status, line = fetch_dlns(fetcher, sel.match_id)
                result["dlns_status"] = status
                if line is not None:
                    diffs += compare(ours, line, "dlns-stats", tally, aliases)
            registry = dict(
                con.execute(
                    "SELECT side, team_id FROM match_side WHERE match_id = ?", [sel.match_id]
                ).fetchall()
            )
            majority = roster_majority(con.execute(ROSTER_SQL, [sel.match_id]).fetchall())
            result["roster_majority"] = majority
            diffs += compare_rosters(sel.match_id, registry, majority, tally)
            if use_api:
                line, self_diffs = fetch_api(fetcher, ours)
                result["api_status"] = "ok" if line.players else "no rows"
                diffs += self_diffs
                diffs += compare(ours, line, "api", tally, aliases)
            else:
                result["api_status"] = "skipped"
            results.append(result)
        return results, tally, diffs
    finally:
        con.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--db", type=Path, default=Path("data/dlns.duckdb"))
    parser.add_argument("--pages", type=Path, default=Path("site/public/data/pages"))
    parser.add_argument("--cache", type=Path, default=Path("/tmp/dlns-cross-check"))
    parser.add_argument("--out", type=Path, default=None, help="write the JSON report here")
    parser.add_argument("--no-dlns", action="store_true", help="skip dlns-stats pages")
    parser.add_argument("--no-api", action="store_true", help="skip deadlock-api analytics")
    args = parser.parse_args(argv)

    fetcher = Fetcher(args.cache)
    results, tally, diffs = run(
        args.db,
        args.pages,
        fetcher,
        use_dlns=not args.no_dlns,
        use_api=not args.no_api,
    )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        report = {
            "matches": results,
            "tally": [
                {"source": s, "stat": k, "compared": n, "agreed": tally.agreed[(s, k)]}
                for (s, k), n in sorted(tally.compared.items())
            ],
            "diffs": [asdict(d) for d in diffs],
        }
        args.out.write_text(json.dumps(report, indent=1, default=str) + "\n", encoding="utf-8")
    sys.stdout.write(render_markdown(results, tally, diffs))
    sys.stdout.write(f"\n{fetcher.requests} network requests (rest from cache)\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
