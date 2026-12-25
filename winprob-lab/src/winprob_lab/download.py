"""Resumable download of ranked Eternus matches with the richer per-player state fields.

Adapted from the live-intelligence research project, ``src/dlns_live/acquire/highrank.py`` at
commit fd292eed: same endpoint, eligibility checks, day-by-day walk, page cache, deterministic
day files and manifest. Changed here:

* the stored-field **allowlist** is wider (per-snapshot player state such as level, health,
  damage and farm counters; ``hero_id``; item purchase and sale times; the first-damage time of
  objectives), still applied before anything is written, and still without any ``account_id``,
  name, country or rank of a player;
* a client-side **budget guard**: the API charges 2.7 units per compressed megabyte ClickHouse
  reads on this route (limit 65,000 units per hour and IP); the downloader keeps its own
  use under ``--hourly-units`` in any sliding hour, because the API sends no budget header here;
* the data root is ``data/winprob-lab`` of the repository (``WINPROB_LAB_DATA`` overrides it).

Layout under ``<data_root>/api_rich/<stratum>/``::

    days/<YYYY-MM-DD>.ndjson.gz   validated matches of one UTC day, sorted by match_id
    pages/<YYYY-MM-DD>/*.ndjson.gz  projected response cache of a day in progress
    state.json                    per-day status, counts, sha256
    manifest.json                 reproducible dataset manifest

Usage::

    uv run python -m winprob_lab.download download --end 2026-12-24 --days 95
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shutil
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from winprob_lab.client import ApiError, PoliteClient
from winprob_lab.paths import data_root

BULK_PATH = "/v1/matches/metadata"
ETERNUS_MIN_BADGE = 110  # tier 11 (Eternus), verified against /v1/assets/ranks
MAX_BADGE = 116
UNITS_PER_MB = 2.7  # charge of GET /v1/matches/metadata per compressed megabyte read


@dataclass(frozen=True)
class Stratum:
    """A rank stratum. Strata are stored in separate directories and are never mixed."""

    name: str
    min_badge: int
    max_badge: int

    def query(self) -> dict[str, object]:
        return {
            "match_mode": "ranked",
            "game_mode": "normal",
            "min_average_badge": self.min_badge,
            "max_average_badge": self.max_badge,
            "include_info": "true",
            "include_more_info": "true",
            "include_objectives": "true",
            "include_mid_boss": "true",
            "include_player_info": "true",
            "include_player_stats": "true",
            "include_player_death_details": "true",
            "include_player_items": "true",
            "order_by": "match_id",
            "order_direction": "asc",
            "format": "ndjson",
        }


STRATA = {
    # Primary and only training stratum: lobby average Eternus.
    "eternus": Stratum("eternus", ETERNUS_MIN_BADGE, MAX_BADGE),
    # Secondary, clearly separate stratum (next tier down). Not downloaded by default.
    "ascendant": Stratum("ascendant", 100, 106),
}


# Only these fields are ever written to disk. In particular no ``account_id``, name, country,
# rank or any other property of a person: the model needs player slots and heroes, not people.
MATCH_FIELDS = (
    "match_id", "start_time", "winning_team", "duration_s", "match_outcome", "match_mode",
    "game_mode", "average_badge", "not_scored",
)  # fmt: skip
PLAYER_FIELDS = ("player_slot", "team", "abandon_match_time_s", "hero_id")
# Per-snapshot player state. Every field is a counter or a level as of ``time_stamp_s``.
STAT_FIELDS = (
    "time_stamp_s", "net_worth", "level", "max_health", "ability_points", "weapon_power",
    "tech_power", "kills", "deaths", "assists", "creep_kills", "neutral_kills", "denies",
    "possible_creeps", "player_damage", "player_damage_taken", "boss_damage", "creep_damage",
    "neutral_damage", "player_healing", "self_healing", "teammate_healing", "damage_mitigated",
    "damage_absorbed", "gold_player", "gold_player_orbs", "gold_lane_creep",
    "gold_lane_creep_orbs", "gold_neutral_creep", "gold_neutral_creep_orbs", "gold_boss",
    "gold_boss_orb", "gold_treasure", "gold_denied", "gold_death_loss", "shots_hit",
    "shots_missed",
)  # fmt: skip
DEATH_FIELDS = ("game_time_s", "death_duration_s", "killer_player_slot")
ITEM_FIELDS = ("game_time_s", "item_id", "sold_time_s")
# Not the objective's damage totals: they are end-of-match sums and would leak.
OBJECTIVE_FIELDS = ("team", "team_objective", "destroyed_time_s", "first_damage_time_s")
MID_BOSS_FIELDS = ("team_killed", "team_claimed", "destroyed_time_s")
PLAYER_LISTS = (("stats", STAT_FIELDS), ("death_details", DEATH_FIELDS), ("items", ITEM_FIELDS))


def _pick(obj: Any, fields: tuple[str, ...]) -> Any:
    return {k: obj[k] for k in fields if k in obj} if isinstance(obj, dict) else obj


def _pick_list(value: Any, fields: tuple[str, ...]) -> Any:
    return [_pick(item, fields) for item in value] if isinstance(value, list) else value


def project_match(match: Any) -> Any:
    """Reduce an API match to the allowlisted fields. Non-objects are returned unchanged."""
    if not isinstance(match, dict):
        return match
    out = _pick(match, MATCH_FIELDS)
    for key, fields in (("objectives", OBJECTIVE_FIELDS), ("mid_boss", MID_BOSS_FIELDS)):
        if key in match:
            out[key] = _pick_list(match[key], fields)
    if "players" in match:
        players = match["players"]
        out["players"] = players
        if isinstance(players, list):
            out["players"] = []
            for player in players:
                kept = _pick(player, PLAYER_FIELDS)
                if isinstance(player, dict):
                    for key, fields in PLAYER_LISTS:
                        if key in player:
                            kept[key] = _pick_list(player[key], fields)
                out["players"].append(kept)
    return out


def project_line(line: str) -> str:
    """One NDJSON line reduced to the allowlist; an unparseable line becomes ``null``."""
    try:
        return json.dumps(project_match(json.loads(line)), separators=(",", ":"), sort_keys=True)
    except json.JSONDecodeError:
        return "null"


def parse_start_time(value: object) -> datetime | None:
    """Bulk rows carry ``"YYYY-MM-DD HH:MM:SS"`` (UTC, verified); per-match payloads an epoch."""
    try:
        if isinstance(value, int | float) and not isinstance(value, bool):
            return datetime.fromtimestamp(int(value), UTC)
        if isinstance(value, str):
            return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
    except (ValueError, OverflowError, OSError):
        return None
    return None


def validate_match(match: Any, stratum: Stratum, day: date | None = None) -> str | None:
    """Return ``None`` when the bulk payload is eligible and complete, else a rejection reason."""
    if not isinstance(match, dict):
        return "not_an_object"
    if not isinstance(match.get("match_id"), int):
        return "bad_match_id"
    start = parse_start_time(match.get("start_time"))
    if start is None:
        return "bad_start_time"
    if day is not None and start.date() != day:
        return "outside_day_window"
    if match.get("match_mode") != "Ranked":
        return "not_ranked"
    if match.get("game_mode") != "Normal":
        return "not_normal_mode"
    badge = match.get("average_badge")
    if not isinstance(badge, int) or isinstance(badge, bool):
        return "badge_unknown"
    if not stratum.min_badge <= badge <= stratum.max_badge:
        return "badge_out_of_stratum"
    if match.get("winning_team") not in ("Team0", "Team1"):
        return "no_winner"
    if match.get("match_outcome") != "TeamWin":
        return "outcome_not_team_win"
    if match.get("not_scored") is not False:
        return "not_scored"
    duration = match.get("duration_s")
    if not isinstance(duration, int) or duration <= 0:
        return "bad_duration"
    players = match.get("players")
    if not isinstance(players, list) or len(players) != 12:
        return "not_12_players"
    if Counter(p.get("team") for p in players) != {"Team0": 6, "Team1": 6}:
        return "not_6v6"
    times: tuple[int, ...] | None = None
    for player in players:
        stats = player.get("stats")
        if not isinstance(stats, list) or not stats:
            return "missing_stats"
        try:
            own = tuple(int(s["time_stamp_s"]) for s in stats)
            if any(not isinstance(s["net_worth"], int) for s in stats):
                return "bad_net_worth"
        except (KeyError, TypeError, ValueError):
            return "bad_stats"
        if times is None:
            times = own
        elif own != times:
            return "misaligned_stats"
        if not isinstance(player.get("death_details"), list):
            return "missing_death_details"
    if not isinstance(match.get("objectives"), list) or not match["objectives"]:
        return "missing_objectives"
    if not isinstance(match.get("mid_boss"), list):
        return "missing_mid_boss"
    return None


# -- small file helpers -----------------------------------------------------------------------


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _gzip_bytes(text: str) -> bytes:
    # mtime=0 keeps the bytes (and therefore the sha256) reproducible.
    return gzip.compress(text.encode(), compresslevel=6, mtime=0)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_ndjson_gz(path: Path) -> list[dict[str, Any]]:
    with gzip.open(path, "rt") as fh:
        return [json.loads(line) for line in fh if line.strip()]


# -- downloader -------------------------------------------------------------------------------


class HighRankDownloader:
    def __init__(
        self,
        client: PoliteClient,
        stratum: Stratum,
        root: Path | None = None,
        page_size: int = 50,
        log: Any = print,
        hourly_units: float = 40000.0,
    ) -> None:
        self.client = client
        self.stratum = stratum
        self.root = (root or data_root() / "api_rich") / stratum.name
        self.page_size = page_size
        self.log = log
        self.hourly_units = hourly_units
        self._spent: list[tuple[float, float]] = []  # (monotonic time, units) per request
        self.state_path = self.root / "state.json"
        self.state: dict[str, Any] = {"stratum": stratum.name, "days": {}}
        if self.state_path.exists():
            self.state = json.loads(self.state_path.read_text())

    # state ----------------------------------------------------------------------------------

    def _save_state(self) -> None:
        _atomic_write(self.state_path, json.dumps(self.state, indent=1, sort_keys=True).encode())

    def total_matches(self) -> int:
        return sum(d["matches"] for d in self.state["days"].values() if d.get("complete"))

    # budget ---------------------------------------------------------------------------------

    def units_last_hour(self) -> float:
        now = time.monotonic()
        self._spent = [(t, u) for t, u in self._spent if now - t < 3600.0]
        return sum(u for _, u in self._spent)

    def _wait_for_budget(self) -> None:
        """Sleep until this downloader's own use in the last hour is under ``hourly_units``."""
        while self._spent and self.units_last_hour() >= self.hourly_units:
            wait = 3600.0 - (time.monotonic() - self._spent[0][0]) + 1.0
            self.log(f"budget: {self.units_last_hour():.0f} units in the last hour; waiting")
            time.sleep(max(wait, 1.0))

    # pages ----------------------------------------------------------------------------------

    def _fetch_page(self, day: date, cursor: int) -> list[str]:
        """Lines of one page, from the on-disk response cache when present."""
        # The page size is part of the cache identity: a page cached with another size would
        # make the "short page = last page" rule wrong.
        name = f"{cursor:012d}-n{self.page_size}.ndjson.gz"
        page_path = self.root / "pages" / day.isoformat() / name
        if page_path.exists():
            with gzip.open(page_path, "rt") as fh:
                return [line for line in fh.read().splitlines() if line.strip()]
        start = int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp())
        params = self.stratum.query() | {
            "min_unix_timestamp": start,
            "max_unix_timestamp": start + 86399,
            "min_match_id": cursor,
            "limit": self.page_size,
        }
        self._wait_for_budget()
        before = self.client.stats.ch_compressed_bytes
        try:
            text = self.client.get(BULK_PATH, params=params).text
        except ApiError as exc:
            if exc.status != 404:  # 404 {"error": "No matches found"} is an empty page
                raise
            text = ""
        read_mb = (self.client.stats.ch_compressed_bytes - before) / 1e6
        self._spent.append((time.monotonic(), read_mb * UNITS_PER_MB))
        # Projected before the first disk write: raw responses never touch the disk.
        lines = [project_line(line) for line in text.splitlines() if line.strip()]
        _atomic_write(page_path, _gzip_bytes("\n".join(lines) + ("\n" if lines else "")))
        return lines

    def download_day(self, day: date) -> dict[str, Any]:
        """Fetch, validate, deduplicate and store one UTC day. Idempotent."""
        key = day.isoformat()
        done = self.state["days"].get(key)
        day_path = self.root / "days" / f"{key}.ndjson.gz"
        if done and done.get("complete") and day_path.exists():
            return done
        matches: dict[int, str] = {}
        rejected: Counter[str] = Counter()
        cursor, pages, duplicates = 0, 0, 0
        while True:
            lines = self._fetch_page(day, cursor)
            pages += 1
            max_id: int | None = None
            for line in lines:
                try:
                    match = json.loads(line)
                except json.JSONDecodeError:
                    rejected["invalid_json"] += 1
                    continue
                if isinstance(match, dict) and isinstance(match.get("match_id"), int):
                    max_id = max(max_id or 0, match["match_id"])
                reason = validate_match(match, self.stratum, day)
                if reason:
                    rejected[reason] += 1
                elif match["match_id"] in matches:
                    duplicates += 1
                else:
                    matches[match["match_id"]] = json.dumps(
                        project_match(match), separators=(",", ":"), sort_keys=True
                    )
            if len(lines) < self.page_size:
                break
            if max_id is None or max_id < cursor:
                # A full page without a usable id: the cursor cannot advance safely.
                raise ApiError(f"{key}: full page at cursor {cursor} has no match id to page on")
            cursor = max_id + 1  # an id equal to the (inclusive) cursor is a valid advance
        body = "".join(matches[i] + "\n" for i in sorted(matches))
        _atomic_write(day_path, _gzip_bytes(body))
        record = {
            "complete": True,
            "matches": len(matches),
            "rejected": dict(sorted(rejected.items())),
            "duplicates": duplicates,
            "pages": pages,
            "bytes": day_path.stat().st_size,
            "sha256": sha256_file(day_path),
            "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        self.state["days"][key] = record
        self._save_state()
        shutil.rmtree(self.root / "pages" / key, ignore_errors=True)
        return record

    def run(self, end: date, days: int, max_matches: int) -> None:
        """Walk backwards from ``end`` (inclusive) over ``days`` complete UTC days."""
        self.state["request"] = {
            "endpoint": BULK_PATH,
            "query": self.stratum.query(),
            "page_size": self.page_size,
            "end_day": end.isoformat(),
            "days": days,
            "max_matches": max_matches,
        }
        self._save_state()
        for offset in range(days):
            if self.total_matches() >= max_matches:
                self.log(f"reached max_matches={max_matches}; stopping")
                break
            day = end - timedelta(days=offset)
            record = self.download_day(day)
            self.log(
                f"{day} matches={record['matches']} rejected={record['rejected']} "
                f"total={self.total_matches()} requests={self.client.stats.requests} "
                f"units_1h={self.units_last_hour():.0f} "
                f"retries={self.client.stats.retries}"
            )
        write_manifest(self.root)


def write_manifest(root: Path) -> dict[str, Any]:
    """Write ``manifest.json``: query, counts and a sha256 per data file (recomputed from disk)."""
    state = json.loads((root / "state.json").read_text())
    files = []
    rejected: Counter[str] = Counter()
    for key in sorted(state["days"]):
        record = state["days"][key]
        path = root / "days" / f"{key}.ndjson.gz"
        if not record.get("complete") or not path.exists():
            continue
        rejected.update(record.get("rejected", {}))
        files.append(
            {
                "file": f"days/{key}.ndjson.gz",
                "day": key,
                "matches": record["matches"],
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "fetched_at": record.get("fetched_at"),
            }
        )
    manifest = {
        "schema": "winprob-lab/rich-manifest/1",
        "source": "https://api.deadlock-api.com (community Deadlock API, no API key)",
        "stratum": state.get("stratum"),
        "request": state.get("request"),
        "stored_fields": {
            "match": list(MATCH_FIELDS),
            "player": list(PLAYER_FIELDS),
            "stats": list(STAT_FIELDS),
            "death_details": list(DEATH_FIELDS),
            "items": list(ITEM_FIELDS),
            "objectives": list(OBJECTIVE_FIELDS),
            "mid_boss": list(MID_BOSS_FIELDS),
        },
        "eligibility": (
            "match_mode == Ranked, game_mode == Normal, match_outcome == TeamWin, "
            "not_scored == false, 12 players (6 per team), aligned stats snapshots, "
            "lobby average_badge within the stratum bounds"
        ),
        "matches": sum(f["matches"] for f in files),
        "days": len(files),
        "first_day": files[0]["day"] if files else None,
        "last_day": files[-1]["day"] if files else None,
        "rejected": dict(sorted(rejected.items())),
        "files": files,
    }
    digest = hashlib.sha256(
        json.dumps([(f["file"], f["sha256"]) for f in files]).encode()
    ).hexdigest()
    manifest["content_sha256"] = digest
    manifest["written_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    _atomic_write(root / "manifest.json", json.dumps(manifest, indent=1).encode())
    return manifest


def iter_matches(root: Path):
    """Yield every stored match of a stratum directory in (day, match_id) order."""
    for path in sorted((root / "days").glob("*.ndjson.gz")):
        yield from read_ndjson_gz(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    dl = sub.add_parser("download", help="download (or resume) a stratum")
    dl.add_argument("--stratum", choices=sorted(STRATA), default="eternus")
    dl.add_argument("--days", type=int, default=120)
    dl.add_argument(
        "--end", type=date.fromisoformat, default=None, help="last UTC day (default: yesterday)"
    )
    dl.add_argument("--max-matches", type=int, default=20000)
    dl.add_argument("--page-size", type=int, default=50)
    dl.add_argument("--min-interval", type=float, default=3.0, help="seconds between requests")
    dl.add_argument("--hourly-units", type=float, default=40000.0, help="own budget per hour")
    mf = sub.add_parser("manifest", help="rewrite manifest.json from disk")
    mf.add_argument("--stratum", choices=sorted(STRATA), default="eternus")
    args = parser.parse_args(argv)

    stratum = STRATA[args.stratum]
    if args.command == "manifest":
        manifest = write_manifest(data_root() / "api_rich" / stratum.name)
        print(json.dumps({k: v for k, v in manifest.items() if k != "files"}, indent=1))
        return 0

    def log(message: str) -> None:
        print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)

    with PoliteClient(min_interval_s=args.min_interval) as client:
        downloader = HighRankDownloader(
            client, stratum, page_size=args.page_size, log=log, hourly_units=args.hourly_units
        )
        state_end = (downloader.state.get("request") or {}).get("end_day")
        # Resuming keeps the original end day so the dataset definition stays fixed.
        end = args.end or (
            date.fromisoformat(state_end)
            if state_end
            else datetime.now(UTC).date() - timedelta(days=1)
        )
        log(f"stratum={stratum.name} end={end} days={args.days} root={downloader.root}")
        downloader.run(end, args.days, args.max_matches)
        log(f"done: {downloader.total_matches()} matches; stats={client.stats}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
