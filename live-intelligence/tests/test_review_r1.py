"""Regressions for the Codex cv-engine review, round 1: pipeline, store, sources and tools
(label_source = synthetic). Engine findings are in test_engine_review.py."""

import dataclasses
import gzip
import json
import sys
from types import SimpleNamespace

import pytest
from helpers import ScriptedReader, obs, synthetic_frame
from test_pipeline import Model, feed, make

from dlns_live import config
from dlns_live.db.store import Store
from dlns_live.eval import cv_eval
from dlns_live.pipeline import _latest_only
from dlns_live.run import build_reader, source_id_for
from dlns_live.tools import labels, scanio, train_dead
from dlns_live.video.source import FfmpegSource, Frame, SourceError
from dlns_live.vision.hud import FieldObs


def step(pipeline, v, clock, match="MATCH: 112691800"):
    reader = ScriptedReader()
    reader.clock = clock if isinstance(clock, str) else f"{clock // 60}:{clock % 60:02d}"
    reader.match = match
    pipeline.reader = reader
    return pipeline.process_frame(Frame(0, float(v), synthetic_frame()))


def test_r1_1_many_consecutive_games_each_keep_their_own_rows(tmp_path):
    store = Store(tmp_path / "live.sqlite")
    pipeline = make(store)
    games = 30
    # IDs that differ in many digits, as IDs of different games do (a near miss of an
    # earlier game's ID is read as that game: decision D22).
    ids = [100000000 + (g * 48271 * 9973) % 899999999 for g in range(games)]
    for g in range(games):
        for i in range(8):
            step(pipeline, g * 60 + i, i, match=f"MATCH: {ids[g]}")
    store.commit()
    rows = store.conn.execute("SELECT match_key, match_id FROM matches").fetchall()
    assert sorted(r["match_id"] for r in rows) == sorted(ids)
    starts = store.conn.execute(
        "SELECT match_key, count(*) AS n FROM events WHERE type='match_start' GROUP BY 1"
    ).fetchall()
    assert len(starts) == games and all(r["n"] == 1 for r in starts)
    # No frame of one game is stored under another. Frames seen while a new ID was still
    # unconfirmed belong to no match.
    rows = store.conn.execute(
        "SELECT match_key, video_time_ms FROM observations WHERE match_key IS NOT NULL"
    ).fetchall()
    for r in rows:
        game_index = r["video_time_ms"] // 60000
        assert r["match_key"] == f"src#{ids[game_index]}"
    assert len({r["match_key"] for r in rows}) == games


def test_r1_2_files_are_identified_by_content_not_name(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "finals.mp4").write_bytes(b"one" * 1000)
    (tmp_path / "b" / "finals.mp4").write_bytes(b"two" * 1000)
    (tmp_path / "b" / "moved.mp4").write_bytes(b"one" * 1000)
    a, kind = source_id_for(str(tmp_path / "a" / "finals.mp4"))
    b, _ = source_id_for(str(tmp_path / "b" / "finals.mp4"))
    assert kind == "file" and a != b
    assert a == source_id_for(str(tmp_path / "a" / "finals.mp4"))[0]  # stable: resumable
    assert a.split("-")[-1] == source_id_for(str(tmp_path / "b" / "moved.mp4"))[0].split("-")[-1]


def test_r1_2_each_capture_session_gets_its_own_id():
    first, kind = source_id_for("device:0", session="20261219T010000")
    second, _ = source_id_for("device:0", session="20261219T020000")
    assert kind == "device" and first != second and first.startswith("device:0@")
    u1, kind = source_id_for("https://example.invalid/live.m3u8?token=1", session="s1")
    u2, _ = source_id_for("https://example.invalid/live.m3u8?token=2", session="s2")
    assert kind == "live" and u1 != u2 and u1.split("@")[0] == u2.split("@")[0]


def test_r1_9_paused_game_publishes_no_probability_and_resumes(tmp_path):
    pipeline = make(Store(tmp_path / "live.sqlite"))
    snaps = [step(pipeline, 100 + i, i) for i in range(6)]
    assert snaps[-1]["win_probability"] is not None
    paused = [step(pipeline, 106 + i, 5) for i in range(8)]
    assert paused[-1]["phase"] == "paused" and paused[-1]["win_probability"] is None
    resumed = [step(pipeline, 114 + i, 6 + i) for i in range(4)]
    assert resumed[-1]["phase"] == "in_game" and resumed[-1]["win_probability"] is not None


def test_r1_10_late_match_id_leaves_one_consistent_key_everywhere(tmp_path):
    store = Store(tmp_path / "live.sqlite")
    pipeline = make(store)
    for i in range(10):
        step(pipeline, 100 + i, i, match="")
    for i in range(10, 20):
        step(pipeline, 100 + i, i)
    store.commit()
    key = "src#112691800"
    assert [r[0] for r in store.conn.execute("SELECT match_key FROM matches")] == [key]
    for table in ("events", "snapshots", "predictions", "observations"):
        keys = {r[0] for r in store.conn.execute(f"SELECT DISTINCT match_key FROM {table}")}
        assert keys == {key}, table
    states = [json.loads(r[0]) for r in store.conn.execute("SELECT state FROM snapshots")]
    assert len(states) >= 15
    assert {s["match_key"] for s in states} == {key}
    assert {s["match_id"] for s in states} == {112691800}


def test_r1_10_rebuild_rewrites_what_was_concluded_about_each_frame(tmp_path):
    store = Store(tmp_path / "live.sqlite")
    feed(make(store), 10)
    store.conn.execute("UPDATE observations SET match_key='src#u9', game_time_s=999")
    store.clear_derived("src")
    make(store, run_id="rebuild").resume()
    rows = store.conn.execute(
        "SELECT match_key, game_time_s FROM observations ORDER BY video_time_ms"
    ).fetchall()
    assert {r["match_key"] for r in rows} == {"src#112691800"}
    assert rows[-1]["game_time_s"] == 9


def test_r1_10_voided_event_stays_voided_when_the_match_id_arrives_late(tmp_path):
    from helpers import game
    from test_engine_review import deaths, run

    stream = game(1000, 35, 5) + game(1005, 40, 8, dead={("left", 3)})
    engine, _ = run(stream)
    void = [{"kind": "void_event", "payload": {"event_id": deaths(engine)[0].event_id}}]
    late = game(1000, 35, 5, static=False) + game(1005, 40, 8, dead={("left", 3)})
    engine, _ = run(late, corrections=void)
    assert [e.status for e in deaths(engine)] == ["voided"]
    assert engine.match.kills == {"amber": 0, "sapphire": 0}


def test_r1_11_missing_video_is_an_error_not_an_empty_source(tmp_path):
    with pytest.raises(SourceError, match="no-such-file"):
        list(FfmpegSource(str(tmp_path / "no-such-file.mp4"), hwaccel=False))


def test_r1_11_producer_failure_reaches_the_consumer():
    def frames():
        yield 1
        raise RuntimeError("device lost")

    seen = []
    with pytest.raises(RuntimeError, match="device lost"):
        for item in _latest_only(frames()):
            seen.append(item)
    assert seen in ([1], [])


def test_r1_13_no_trusted_clock_for_five_seconds_is_stale(tmp_path):
    pipeline = make(Store(tmp_path / "live.sqlite"))
    for i in range(8):
        step(pipeline, 100 + i, i)
    snaps = [step(pipeline, 108 + i, "??") for i in range(8)]
    assert snaps[2]["health"]["status"] == "live" and snaps[2]["health"]["stale_s"] == 3.0
    assert snaps[-1]["health"]["status"] == "stale" and snaps[-1]["health"]["stale_s"] == 8.0
    assert snaps[-1]["win_probability"] is None
    back = [step(pipeline, 116 + i, 16 + i) for i in range(6)]
    assert back[-1]["health"]["status"] == "live" and back[-1]["health"]["stale_s"] == 0.0


def test_r1_13_clock_never_confirmed_is_unreliable(tmp_path):
    pipeline = make(Store(tmp_path / "live.sqlite"))
    snaps = [step(pipeline, 100 + i, "??") for i in range(4)]
    assert snaps[-1]["health"]["status"] == "unreliable"


def test_r1_14_resume_keeps_the_static_field_schedule(tmp_path):
    whole = make(Store(tmp_path / "a.sqlite"))
    feed(whole, 8)
    store = Store(tmp_path / "b.sqlite")
    feed(make(store), 8)
    resumed = make(store, run_id="second")
    resumed.resume()
    assert resumed._n == whole._n == 8


def _synthetic_match():
    """Twelve players with distinct, steadily growing souls; one death per team."""
    players = []
    for team in (0, 1):
        for i in range(6):
            n = team * 6 + i
            players.append(
                {
                    "player_slot": n + 1,
                    "team": team,
                    "stats": [
                        {"time_stamp_s": t, "net_worth": _souls(n, t)} for t in (180, 360, 540)
                    ],
                    "death_details": [],
                }
            )
    players[2]["death_details"] = [{"game_time_s": 100, "death_duration_s": 20}]
    players[10]["death_details"] = [{"game_time_s": 250, "death_duration_s": 20}]
    return {"players": players, "duration_s": 600, "winning_team": 0, "mid_boss": []}


def _souls(n, t):
    return (n + 2) * 400 + t * (n + 3)


def _synthetic_scan(scan_dir, start, end):
    rows = []
    for t in range(start, end):
        dead = set()
        if 100 <= t < 120:
            dead.add(("left", 2))
        if 250 <= t < 270:
            dead.add(("right", 4))
        o = obs(5000 + t, t, dead=dead)
        totals = {}
        for k, screen in enumerate(("left", "right")):
            shown = [_souls(k * 6 + i, t) // 100 * 100 for i in range(6)]
            o.player_souls[screen] = [FieldObs(v, "", 1.0) for v in shown]
            totals[screen] = sum(_souls(k * 6 + i, t) for i in range(6)) // 1000 * 1000
            o.team_souls[screen] = FieldObs(totals[screen], "", 1.0)
        rows.append(dataclasses.asdict(o))
    scan_dir.mkdir()
    scanio.write_rows(scan_dir / scanio.OBS, rows)


@pytest.fixture
def archive(tmp_path, monkeypatch):
    with gzip.open(tmp_path / "112691800.json.gz", "wt") as fh:
        json.dump({"match_info": _synthetic_match()}, fh)
    monkeypatch.setenv("DLNS_ARCHIVE_DIR", str(tmp_path))
    return tmp_path


def test_r1_16_slot_map_without_evidence_is_unresolved():
    match = _synthetic_match()
    assert labels.slot_map(match, {}, "left") == ({"left": None, "right": None}, 0)
    one = {
        180: {
            s: [_souls(k * 6 + i, 180) for i in range(6)] for k, s in enumerate(("left", "right"))
        }
    }
    assert labels.slot_map(match, one, "left")[0] == {"left": None, "right": None}  # one snapshot
    two = {
        t: {
            s: [_souls(k * 6 + i, t) // 100 * 100 for i in range(6)]
            for k, s in enumerate(("left", "right"))
        }
        for t in (180, 360)
    }
    assert labels.slot_map(match, two, None)[0] == {"left": None, "right": None}  # sides unknown
    slots, _ = labels.slot_map(match, two, "left")
    assert slots == {"left": [1, 2, 3, 4, 5, 6], "right": [7, 8, 9, 10, 11, 12]}


def test_r1_16_identical_players_cannot_be_told_apart():
    match = _synthetic_match()
    for p in match["players"][:6]:
        p["stats"] = [{"time_stamp_s": t, "net_worth": 5000} for t in (180, 360)]
    same = {t: {"left": [5000] * 6, "right": [5000] * 6} for t in (180, 360)}
    assert labels.slot_map(match, same, "left")[0]["left"] is None


def test_r1_17_a_match_cannot_be_both_trained_on_and_held_out(tmp_path):
    with pytest.raises(SystemExit, match="both --game and --test"):
        train_dead.main(
            ["--game", "scan:112691800", "--test", "other:112691800", "--out", str(tmp_path / "m")]
        )


def test_r1_17_frames_are_chosen_by_match_segment_and_trusted_clock(tmp_path, archive):
    _synthetic_scan(tmp_path / "scan", 0, 400)
    rows = scanio.read_rows(tmp_path / "scan" / scanio.OBS)
    # A second game later in the same scan must contribute nothing to the first one's frames.
    other = [dataclasses.asdict(obs(9000 + i, i, match_id=112714806)) for i in range(60)]
    frames = labels.match_frames(rows + other, 112691800)
    assert frames and {round(row["video_time_s"]) - 5000 for row, _, _ in frames} <= set(range(400))
    assert all(row["video_time_s"] - 5000 == t for row, t, _ in frames)
    assert labels.match_frames(rows + other, 555) == []


def test_r1_18_reversed_sides_are_not_counted_as_correct():
    slots = {"left": [1, 2, 3, 4, 5, 6], "right": [7, 8, 9, 10, 11, 12]}
    api = [(100, 3, 0), (250, 11, 1)]
    good = [
        SimpleNamespace(
            subject="slot:left:2",
            game_time_s=100,
            affected_side="amber",
            side="sapphire",
            status="confirmed",
        ),
        SimpleNamespace(
            subject="slot:right:4",
            game_time_s=251,
            affected_side="sapphire",
            side="amber",
            status="confirmed",
        ),
    ]
    used, errors, false_pos, wrong = cv_eval.match_deaths(good, api, slots)
    assert (len(used), errors, false_pos, wrong) == (2, [0, 1], [], [])
    for e in good:
        e.affected_side, e.side = e.side, e.affected_side
    _, _, _, wrong = cv_eval.match_deaths(good, api, slots)
    assert len(wrong) == 2


def test_r1_18_recall_is_reported_for_the_observed_part_too(tmp_path, archive):
    _synthetic_scan(tmp_path / "scan", 150, 400)  # joined after the first death
    result = cv_eval.evaluate(tmp_path / "scan", 112691800)
    d = result["deaths"]
    assert d["api"] == 2 and d["api_in_observed_time"] == 1
    assert d["matched"] == 1 and d["attribution_correct"] == 1 and d["misattributed"] == []
    assert d["recall"] == 0.5 and d["recall_observed"] == 1.0
    assert result["coverage"]["first_game_time_s"] >= 150
    assert result["kills_complete"] is False


def test_r1_19_scan_rows_merge_by_timestamp_and_stale_enrichment_is_refused(tmp_path):
    a = [{"video_time_s": 1.0, "v": "old"}, {"video_time_s": 2.0, "v": "old"}]
    b = [{"video_time_s": 2.0, "v": "new"}, {"video_time_s": 3.0, "v": "new"}]
    merged = scanio.merge_rows(a, b)
    assert [(r["video_time_s"], r["v"]) for r in merged] == [
        (1.0, "old"),
        (2.0, "new"),
        (3.0, "new"),
    ]
    assert scanio.merge_rows(merged, b) == merged  # running the same scan twice adds nothing

    scanio.write_rows(tmp_path / scanio.OBS, a)
    scanio.write_rows(tmp_path / scanio.ENRICHED, a)
    scanio.mark_enriched(tmp_path, scanio.stamp(tmp_path))
    assert scanio.observations(tmp_path) == a
    scanio.write_rows(tmp_path / scanio.OBS, merged)
    with pytest.raises(RuntimeError, match="enrich"):
        scanio.observations(tmp_path)
    assert scanio.observations(tmp_path, enriched=False) == merged


def test_r1_20_output_paths_outside_the_project_are_refused(tmp_path):
    outside = config.PROJECT_ROOT.parent / "data" / "example.sqlite"
    with pytest.raises(ValueError, match="outside"):
        config.writable_path(outside)
    with pytest.raises(ValueError, match="outside"):
        Store(config.PROJECT_ROOT / ".." / "data" / "example.sqlite")
    assert not outside.exists()
    link = tmp_path / "link"
    link.symlink_to(config.PROJECT_ROOT.parent)
    with pytest.raises(ValueError, match="outside"):
        config.writable_path(link / "data" / "x.json")
    assert config.writable_path(tmp_path / "ok.sqlite") == (tmp_path / "ok.sqlite").resolve()
    assert config.writable_path(config.DATA_ROOT / "x.sqlite").name == "x.sqlite"


def test_r1_21_unavailable_reader_fails_with_instructions(monkeypatch):
    monkeypatch.setitem(sys.modules, "dlns_live.vision.glyph", None)
    with pytest.raises(SystemExit, match="--reader vision"):
        build_reader("glyph")


def test_model_is_not_asked_while_paused(tmp_path):
    calls = []

    class Counting(Model):
        def predict(self, features):
            calls.append(features["game_time_s"])
            return super().predict(features)

    pipeline = make(Store(tmp_path / "live.sqlite"))
    pipeline.model = Counting()
    for i in range(6):
        step(pipeline, 100 + i, i)
    n = len(calls)
    for i in range(6):
        step(pipeline, 106 + i, 5)
    assert len(calls) <= n + 3  # only until the pause is recognised
