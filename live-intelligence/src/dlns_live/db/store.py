"""SQLite store for the live system. Every write is an upsert keyed on stable identifiers,
so processing the same footage twice leaves the same rows."""

from __future__ import annotations

import contextlib
import csv
import json
import sqlite3
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path
from typing import Any

from dlns_live.config import writable_path
from dlns_live.vision.parse import normalize_name

SCHEMA_VERSION = "1"


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            self.path = str(writable_path(self.path))
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        schema = resources.files("dlns_live.db").joinpath("schema.sql").read_text()
        self.conn.executescript(schema)
        self.conn.execute(
            "INSERT OR IGNORE INTO meta VALUES ('schema_version', ?)", (SCHEMA_VERSION,)
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.commit()
        self.conn.close()

    def commit(self) -> None:
        self.conn.commit()

    @contextlib.contextmanager
    def whole_frame(self):
        """Writes inside are undone together if one fails or is interrupted; the transaction
        around them stays open, and committing it stays the caller's business."""
        if not self.conn.in_transaction:
            self.conn.execute("BEGIN")
        self.conn.execute("SAVEPOINT frame")
        try:
            yield
        except BaseException:
            self.conn.execute("ROLLBACK TO frame")
            self.conn.execute("RELEASE frame")
            raise
        self.conn.execute("RELEASE frame")

    def _upsert(self, table: str, row: dict[str, Any], keys: tuple[str, ...]) -> None:
        cols = list(row)
        updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c not in keys)
        sql = (
            f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)}) "
            f"ON CONFLICT ({', '.join(keys)}) DO "
            + (f"UPDATE SET {updates}" if updates else "NOTHING")
        )
        self.conn.execute(sql, [row[c] for c in cols])

    # --- reference data -------------------------------------------------------------------

    def load_registry(self, registry_dir: Path) -> None:
        """Copy teams, aliases, series, games and patches from the dashboard registry.
        The registry is only read. Its match list originates from dlns-stats."""

        def rows(name: str) -> list[dict[str, str]]:
            path = registry_dir / name
            if not path.exists():
                return []
            with open(path, encoding="utf-8", newline="") as fh:
                return list(csv.DictReader(fh))

        for r in rows("teams.csv"):
            self._upsert(
                "teams", {"team_id": r["team_id"], "display_name": r["display_name"]}, ("team_id",)
            )
            for alias in (r["team_id"], r["display_name"]):
                self._upsert(
                    "team_aliases",
                    {"alias_key": normalize_name(alias), "team_id": r["team_id"]},
                    ("alias_key",),
                )
        for r in rows("team_aliases.csv"):
            alias = r.get("alias") or r.get("name") or ""
            if alias and r.get("team_id"):
                self._upsert(
                    "team_aliases",
                    {"alias_key": normalize_name(alias), "team_id": r["team_id"]},
                    ("alias_key",),
                )
        for r in rows("series.csv"):
            self._upsert(
                "series",
                {
                    "series_id": r["series_id"],
                    "event_id": r["event_id"],
                    "team_a": r["team_a"],
                    "team_b": r["team_b"],
                    "format": r["format"],
                },
                ("series_id",),
            )
        for r in rows("games.csv"):
            if not r["match_id"]:
                continue
            self._upsert(
                "registry_games",
                {
                    "match_id": int(r["match_id"]),
                    "series_id": r["series_id"] or None,
                    "game_number": int(r["game_number"]) if r["game_number"] else None,
                    "amber_team": r["amber_team"] or None,
                    "sapphire_team": r["sapphire_team"] or None,
                    "status": r["status"],
                },
                ("match_id",),
            )
        for r in rows("patches.csv"):
            self._upsert(
                "patches",
                {
                    "patch_id": r["patch_id"],
                    "label": r["label"],
                    "effective_utc": r["effective_utc"],
                },
                ("patch_id",),
            )
        self.conn.commit()

    def registry_game(self, match_id: int) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM registry_games WHERE match_id=?", (match_id,)
        ).fetchone()

    def team_for_name(self, name: str) -> str | None:
        row = self.conn.execute(
            "SELECT team_id FROM team_aliases WHERE alias_key=?", (normalize_name(name),)
        ).fetchone()
        return row["team_id"] if row else None

    def team_name(self, team_id: str | None) -> str | None:
        if team_id is None:
            return None
        row = self.conn.execute(
            "SELECT display_name FROM teams WHERE team_id=?", (team_id,)
        ).fetchone()
        return row["display_name"] if row else None

    # --- pipeline writes ------------------------------------------------------------------

    def add_source(self, source_id: str, kind: str, uri: str | None, title: str | None = None):
        self.conn.execute(
            "INSERT OR IGNORE INTO sources VALUES (?,?,?,?,?)",
            (source_id, kind, uri, title, now_iso()),
        )

    def add_run(self, run_id: str, source_id: str, **info: Any) -> None:
        self._upsert(
            "runs",
            {
                "run_id": run_id,
                "source_id": source_id,
                "started_at": now_iso(),
                "code_version": info.get("code_version"),
                "layout": info.get("layout"),
                "reader": info.get("reader"),
                "model_version": info.get("model_version"),
                "params": json.dumps(info.get("params") or {}, sort_keys=True),
            },
            ("run_id",),
        )

    def mark_finished(self, source_id: str, video_time_s: float) -> None:
        """The recording of `source_id` reached its end (not an interruption): a rebuild
        settles it again (Codex week-52 r3 #7)."""
        self.conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)",
            (f"finished:{source_id}", str(video_time_s)),
        )

    def clear_finished(self, source_id: str) -> None:
        """The source is being replaced or continued: it has not ended (Codex week-52 r4 F)."""
        self.conn.execute("DELETE FROM meta WHERE key=?", (f"finished:{source_id}",))

    def finished(self, source_id: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM meta WHERE key=?", (f"finished:{source_id}",)
        ).fetchone()
        return row is not None

    # A live session's frames carry the clocks of their capture, so that a later process can
    # measure how long the feed went unread before its own first frame (`run --resume`).

    def put_capture_clock(self, source_id: str, video_time_s: float, wall_s: float, mono_s: float):
        """The clocks at the newest stored frame of `source_id`: one row, replaced per frame."""
        self.conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)",
            (
                f"capture_clock:{source_id}",
                json.dumps({"video_time_s": video_time_s, "wall_s": wall_s, "mono_s": mono_s}),
            ),
        )

    def last_frame(self, source_id: str) -> dict[str, Any] | None:
        """The newest stored frame of a source: its video time and when it was captured.
        `mono_s` is None for a session stored before capture clocks were kept; its wall time
        is then when the frame was processed, which is a little later than its capture."""
        row = self.conn.execute(
            "SELECT video_time_ms, processed_at FROM observations WHERE source_id=? "
            "ORDER BY video_time_ms DESC LIMIT 1",
            (source_id,),
        ).fetchone()
        if row is None:
            return None
        v = row["video_time_ms"] / 1000
        beat = self.conn.execute(
            "SELECT value FROM meta WHERE key=?", (f"capture_clock:{source_id}",)
        ).fetchone()
        if beat is not None:
            clock = json.loads(beat[0])
            if round(clock["video_time_s"] * 1000) == row["video_time_ms"]:
                return {"video_time_s": v, "wall_s": clock["wall_s"], "mono_s": clock["mono_s"]}
        wall = datetime.fromisoformat(row["processed_at"]).timestamp()
        return {"video_time_s": v, "wall_s": wall, "mono_s": None}

    def put_checkpoint(self, source_id: str, video_time_ms: int, key: str, blob: bytes) -> None:
        """The analyzer's state after the frame at `video_time_ms`: one per session."""
        self.conn.execute(
            "INSERT OR REPLACE INTO checkpoints VALUES (?,?,?,?)",
            (source_id, video_time_ms, key, blob),
        )

    def checkpoint(self, source_id: str, key: str) -> tuple[int, bytes] | None:
        """(video time in ms, state), if the stored one was made under the same `key` and its
        frame is stored."""
        row = self.conn.execute(
            "SELECT c.video_time_ms, c.state FROM checkpoints c JOIN observations o "
            "USING (source_id, video_time_ms) WHERE c.source_id=? AND c.key=?",
            (source_id, key),
        ).fetchone()
        return (row[0], row[1]) if row else None

    def drop_checkpoint(self, source_id: str) -> None:
        self.conn.execute("DELETE FROM checkpoints WHERE source_id=?", (source_id,))

    def snapshots_of(self, match_key: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT state FROM snapshots WHERE match_key=? ORDER BY video_time_ms", (match_key,)
        )
        return [json.loads(r[0]) for r in rows]

    def set_origin(self, source_id: str, origin: str) -> None:
        """What a capture session was recorded from (`device:0`, `url:<digest>`)."""
        self.conn.execute(
            "INSERT OR IGNORE INTO meta VALUES (?, ?)", (f"origin:{source_id}", origin)
        )

    def origin(self, source_id: str) -> str | None:
        row = self.conn.execute(
            "SELECT value FROM meta WHERE key=?", (f"origin:{source_id}",)
        ).fetchone()
        if row is not None:
            return row[0]
        return source_id.split("@")[0] if "@" in source_id else None  # the default ID's form

    def source_kind(self, source_id: str) -> str | None:
        row = self.conn.execute(
            "SELECT kind FROM sources WHERE source_id=?", (source_id,)
        ).fetchone()
        return row[0] if row else None

    def sessions_of(self, origin: str) -> list[str]:
        """Stored capture sessions of one origin that have frames, newest frame first."""
        ids = [r[0] for r in self.conn.execute("SELECT DISTINCT source_id FROM observations")]
        ids = [i for i in ids if self.origin(i) == origin]
        return sorted(ids, key=lambda i: self.last_frame(i)["wall_s"], reverse=True)  # type: ignore[index]

    def put_match(self, row: dict[str, Any]) -> None:
        row = dict(row)
        if isinstance(row.get("side_evidence"), dict | list):
            row["side_evidence"] = json.dumps(row["side_evidence"], sort_keys=True)
        self._upsert("matches", row, ("match_key",))

    def rename_match(self, old_key: str, new_key: str, match_id: int | None = None) -> None:
        """A game tracked before its match ID was confirmed gets its real key.

        If a match with that key is already stored, the rename is allowed only when the
        provisional segment begins inside the stored match's span of video: the same frames
        processed a second time. Its rows then replace their earlier copies. Any other
        collision is two different stretches of video claiming one match, and is refused."""
        old = self.conn.execute(
            "SELECT first_video_time_s FROM matches WHERE match_key=?", (old_key,)
        ).fetchone()
        taken = self.conn.execute(
            "SELECT first_video_time_s, last_video_time_s FROM matches WHERE match_key=?",
            (new_key,),
        ).fetchone()
        if taken is not None:
            same = old is not None and taken[0] <= old[0] <= (taken[1] or taken[0])
            if not same:
                raise ValueError(f"cannot rename {old_key} to {new_key}: that match exists")
            self.conn.execute("DELETE FROM matches WHERE match_key=?", (old_key,))
        else:
            self.conn.execute(
                "UPDATE matches SET match_key=? WHERE match_key=?", (new_key, old_key)
            )
        for table in ("events", "snapshots", "predictions", "observations"):
            self.conn.execute(
                f"UPDATE OR REPLACE {table} SET match_key=? WHERE match_key=?", (new_key, old_key)
            )
        # The state JSON stored with each snapshot names its match too.
        self.conn.execute(
            "UPDATE snapshots SET state=json_set(state, '$.match_key', ?, '$.match_id', ?) "
            "WHERE match_key=?",
            (new_key, match_id, new_key),
        )

    def update_observation_meta(
        self,
        source_id: str,
        video_time_ms: int,
        match_key: str | None,
        clock_status: str | None,
        game_time_s: int | None,
    ) -> None:
        """Rewrite what the engine concluded about a stored frame (a rebuild after a
        correction changes it); the raw payload stays as read."""
        self.conn.execute(
            "UPDATE observations SET match_key=?, clock_status=?, game_time_s=? "
            "WHERE source_id=? AND video_time_ms=?",
            (match_key, clock_status, game_time_s, source_id, video_time_ms),
        )

    def put_observation(self, row: dict[str, Any]) -> None:
        self._upsert("observations", row, ("source_id", "video_time_ms"))

    def put_event(self, row: dict[str, Any]) -> None:
        row = dict(row)
        row["evidence"] = json.dumps(row.get("evidence") or {}, sort_keys=True)
        row.setdefault("processed_at", now_iso())
        self._upsert("events", row, ("event_id",))

    def put_snapshot(
        self,
        match_key: str,
        video_time_ms: int,
        run_id: str,
        game_time_s: int | None,
        state: dict,
        features: dict | None,
    ) -> None:
        self._upsert(
            "snapshots",
            {
                "match_key": match_key,
                "video_time_ms": video_time_ms,
                "run_id": run_id,
                "game_time_s": game_time_s,
                "state": json.dumps(state, sort_keys=True),
                "features": json.dumps(features, sort_keys=True) if features is not None else None,
            },
            ("match_key", "video_time_ms"),
        )

    def put_prediction(
        self,
        match_key: str,
        video_time_ms: int,
        model_version: str,
        tier: int | None,
        p_amber: float,
    ) -> None:
        self._upsert(
            "predictions",
            {
                "match_key": match_key,
                "video_time_ms": video_time_ms,
                "model_version": model_version,
                "tier": tier,
                "p_amber": p_amber,
            },
            ("match_key", "video_time_ms", "model_version"),
        )

    def put_outcome(
        self, match_id: int, winner_side: str, duration_s: int | None, label_source: str
    ) -> None:
        self._upsert(
            "outcomes",
            {
                "match_id": match_id,
                "winner_side": winner_side,
                "duration_s": duration_s,
                "label_source": label_source,
            },
            ("match_id", "label_source"),
        )

    def put_evaluation(
        self,
        eval_id: str,
        scope: str,
        metric: str,
        value: float | None,
        n: int | None,
        label_source: str,
        details: dict | None = None,
    ) -> None:
        self._upsert(
            "evaluation_results",
            {
                "eval_id": eval_id,
                "run_at": now_iso(),
                "scope": scope,
                "metric": metric,
                "value": value,
                "n": n,
                "label_source": label_source,
                "details": json.dumps(details, sort_keys=True) if details else None,
            },
            ("eval_id", "scope", "metric"),
        )

    def register_model(self, model_version: str, path: str, manifest: dict) -> None:
        self._upsert(
            "model_versions",
            {
                "model_version": model_version,
                "path": path,
                "manifest": json.dumps(manifest, sort_keys=True),
                "registered_at": now_iso(),
            },
            ("model_version",),
        )

    def add_correction(
        self,
        correction_id: str,
        source_id: str,
        kind: str,
        payload: dict,
        author: str | None = None,
    ) -> None:
        self._upsert(
            "corrections",
            {
                "correction_id": correction_id,
                "source_id": source_id,
                "kind": kind,
                "payload": json.dumps(payload, sort_keys=True),
                "author": author,
                "created_at": now_iso(),
                "active": 1,
            },
            ("correction_id",),
        )

    def corrections(self, source_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM corrections WHERE source_id=? AND active=1 ORDER BY correction_id",
            (source_id,),
        ).fetchall()
        return [{**dict(r), "payload": json.loads(r["payload"])} for r in rows]

    def clear_derived(self, source_id: str) -> None:
        """Drop everything derived for a source (events, snapshots, predictions, matches) so
        a rebuild from stored observations starts clean. Observations and corrections stay."""
        keys = [
            r[0]
            for r in self.conn.execute(
                "SELECT match_key FROM matches WHERE source_id=?", (source_id,)
            )
        ]
        for table in ("events", "snapshots", "predictions"):
            self.conn.executemany(f"DELETE FROM {table} WHERE match_key=?", [(k,) for k in keys])
        # Outcomes read off this source's scoreboard are derived too. One that another
        # source also shows is kept; API and manual outcomes are never touched.
        self.conn.execute(
            "DELETE FROM outcomes WHERE label_source='broadcast' AND match_id IN "
            "(SELECT match_id FROM matches WHERE source_id=?) AND match_id NOT IN "
            "(SELECT match_id FROM matches WHERE source_id<>? AND match_id IS NOT NULL)",
            (source_id, source_id),
        )
        self.conn.execute("DELETE FROM matches WHERE source_id=?", (source_id,))
