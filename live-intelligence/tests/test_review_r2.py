"""Regressions for the Codex cv-engine review, round 2: pipeline, store, sources and tools
(label_source = synthetic). Engine findings are in test_engine_review_r2.py."""

import threading

import pytest
from test_pipeline import Model, feed, make
from test_review_r1 import _souls, _synthetic_match, _synthetic_scan, archive, step  # noqa: F401

from dlns_live import config, run
from dlns_live.db.store import Store
from dlns_live.eval import cv_eval
from dlns_live.pipeline import _latest_only
from dlns_live.tools import enrich, labels, scan, scanio
from dlns_live.video import source as video_source
from dlns_live.video.source import DeviceSource, SourceError, redact

B = "MATCH: 112714806"


def test_r2_1_rerun_in_one_source_leaves_the_stored_match_as_it_was(tmp_path):
    store = Store(tmp_path / "live.sqlite")
    pipeline = make(store)
    for i in range(20):
        step(pipeline, 1000 + i, 5 + i)
    for i in range(200):
        step(pipeline, 1100 + i, 5 + i, match=B)
    store.commit()

    def stored():
        row = store.conn.execute(
            "SELECT first_video_time_s FROM matches WHERE match_id=112714806"
        ).fetchone()
        n = {
            t: store.conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            for t in ("matches", "events", "snapshots", "predictions")
        }
        return row[0], n

    before = stored()
    snaps = [step(pipeline, 1400 + i, i, match=B) for i in range(260)]
    store.commit()
    assert stored() == before
    assert all(s["win_probability"] is None for s in snaps)
    assert snaps[-1]["phase"] == "replay"
    # The first frames after the cut are still 'clock pending'; from then on, no match.
    keys = store.conn.execute(
        "SELECT DISTINCT match_key FROM observations WHERE video_time_ms >= 1405000"
    ).fetchall()
    assert [k[0] for k in keys] == [None]


def test_r2_1_rename_onto_another_stretch_of_video_is_refused(tmp_path):
    store = Store(tmp_path / "live.sqlite")
    store.add_source("src", "file", None)
    base = {
        "source_id": "src",
        "match_id": None,
        "series_id": None,
        "game_number": None,
        "amber_team_id": None,
        "sapphire_team_id": None,
        "amber_name": None,
        "sapphire_name": None,
        "amber_screen": None,
        "side_status": "unverified",
        "side_evidence": {},
    }
    store.put_match(
        {**base, "match_key": "src#1", "first_video_time_s": 100.0, "last_video_time_s": 900.0}
    )
    store.put_match(
        {**base, "match_key": "src#u2", "first_video_time_s": 2000.0, "last_video_time_s": 2100.0}
    )
    with pytest.raises(ValueError, match="that match exists"):
        store.rename_match("src#u2", "src#1")
    assert store.conn.execute("SELECT count(*) FROM matches").fetchone()[0] == 2


def test_r2_2_default_session_ids_never_repeat():
    ids = {run.source_id_for("device:0")[0] for _ in range(200)}
    assert len(ids) == 200
    urls = {run.source_id_for("https://example.invalid/live?x=1")[0] for _ in range(50)}
    assert len(urls) == 50


def test_r2_2_fingerprint_reads_the_middle_and_ignores_the_name(tmp_path):
    head, tail = b"h" * 300_000, b"t" * 300_000
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "finals.mp4").write_bytes(head + b"one" * 1000 + tail)
    (tmp_path / "b" / "finals.mp4").write_bytes(head + b"two" * 1000 + tail)
    (tmp_path / "b" / "renamed.mkv").write_bytes(head + b"one" * 1000 + tail)
    a = run.source_id_for(str(tmp_path / "a" / "finals.mp4"))[0]
    assert a != run.source_id_for(str(tmp_path / "b" / "finals.mp4"))[0]
    assert a == run.source_id_for(str(tmp_path / "b" / "renamed.mkv"))[0]


def test_r2_2_a_second_capture_under_a_reused_id_is_refused(tmp_path):
    db = tmp_path / "live.sqlite"
    store = Store(db)
    feed(make(store, source_id="cam"), 3)
    store.close()
    with pytest.raises(SystemExit, match="already has 3 stored frames"):
        run.main(["--source", "device:99", "--source-id", "cam", "--db", str(db)])


def test_r2_9_a_device_that_stops_delivering_is_an_error(monkeypatch):
    import cv2

    class Capture:
        def __init__(self, *_):
            self.reads = 0

        def set(self, *_):
            return True

        def isOpened(self):  # noqa: N802 (OpenCV's name)
            return True

        def read(self):
            return False, None

        def release(self):
            pass

    monkeypatch.setattr(cv2, "VideoCapture", Capture)
    with pytest.raises(SourceError, match="stopped delivering"):
        list(DeviceSource(0))
    with pytest.raises(SourceError, match="stopped delivering"):
        list(_latest_only(DeviceSource(0)))


def test_r2_10_a_failed_replacement_scan_keeps_the_earlier_one(tmp_path, monkeypatch):
    out = tmp_path / "scan"
    out.mkdir()
    earlier = [{"video_time_s": 1.0, "v": "kept"}]
    scanio.write_rows(out / scanio.OBS, earlier)

    class Broken:
        def __init__(self, *_, **__):
            pass

        def __iter__(self):
            raise SourceError("decoder failed")

    monkeypatch.setattr(scan, "FfmpegSource", Broken)
    for extra in (["--replace"], []):
        with pytest.raises((SourceError, SystemExit)):
            scan.main(["no-such-video.mp4", "--reader", "glyph", "--out", str(out), *extra])
        assert scanio.read_rows(out / scanio.OBS) == earlier


def test_r2_13_a_failed_rebuild_changes_nothing(tmp_path):
    store = Store(tmp_path / "live.sqlite")
    feed(make(store), 10)

    def state():
        return [
            [tuple(r) for r in store.conn.execute(q)]
            for q in (
                "SELECT video_time_ms, match_key, game_time_s FROM observations ORDER BY 1",
                "SELECT match_key, video_time_ms FROM snapshots ORDER BY 2",
                "SELECT event_id FROM events ORDER BY 1",
                "SELECT match_key FROM matches",
            )
        ]

    before = state()

    class Failing(Model):
        def predict(self, features):
            if features["game_time_s"] >= 6:
                raise RuntimeError("model broke")
            return super().predict(features)

    rebuild = make(store, run_id="rebuild")
    rebuild.model = Failing()
    with pytest.raises(RuntimeError, match="model broke"):
        rebuild.resume()
    assert state() == before


def test_r2_14_leaving_early_stops_a_source_blocked_in_a_read():
    class Blocking:
        def __init__(self):
            self.release = threading.Event()
            self.cancelled = False

        def __iter__(self):
            yield 1
            self.release.wait(10)  # a read that does not return by itself

        def cancel(self):
            self.cancelled = True
            self.release.set()

    src = Blocking()
    frames = _latest_only(src)
    assert next(frames) == 1
    frames.close()
    assert src.cancelled


def test_r2_15_urls_in_errors_lose_their_secrets():
    text = "open failed: https://user:pw@example.invalid/live/a.m3u8?token=SECRET#frag (404)"
    out = redact(text)
    assert "SECRET" not in out and "pw@" not in out and "frag" not in out
    assert "https://example.invalid/live/a.m3u8" in out
    assert redact("/Users/x/video.mp4") == "/Users/x/video.mp4"
    assert not hasattr(video_source, "tempfile")  # diagnostics are a bounded tail in memory


def test_r2_16_incomplete_snapshots_are_not_evidence():
    match = _synthetic_match()

    def snap(t, missing=None):
        out = {}
        for k, s in enumerate(("left", "right")):
            out[s] = [_souls(k * 6 + i, t) // 100 * 100 for i in range(6)]
            if missing is not None:
                out[s][missing] = None
        return out

    holes = {180: snap(180, 0), 360: snap(360, 1), 540: snap(540, 2)}
    assert labels.slot_map(match, holes, "left")[0] == {"left": None, "right": None}
    unseen = {180: snap(180, 3), 360: snap(360, 3), 540: snap(540, 3)}
    assert labels.slot_map(match, unseen, "left")[0] == {"left": None, "right": None}
    one_good = {180: snap(180), 360: snap(360, 1)}
    assert labels.slot_map(match, one_good, "left")[0] == {"left": None, "right": None}
    slots, _ = labels.slot_map(match, {180: snap(180), 360: snap(360), 540: snap(540, 2)}, "left")
    assert slots["left"] == [1, 2, 3, 4, 5, 6]


def test_r2_17_a_death_just_before_the_scan_began_is_not_observable(tmp_path, archive):  # noqa: F811
    _synthetic_scan(tmp_path / "scan", 102, 400)  # the death at 100 was never watched
    d = cv_eval.evaluate(tmp_path / "scan", 112691800)["deaths"]
    assert d["api"] == 2 and d["api_in_observed_time"] == 1
    assert d["recall_observed"] == 1.0 and d["recall"] == 0.5


def test_r2_17_no_portrait_readings_means_no_observed_deaths(tmp_path, archive):  # noqa: F811
    _synthetic_scan(tmp_path / "scan", 0, 400)
    rows = scanio.read_rows(tmp_path / "scan" / scanio.OBS)
    for r in rows:
        r["player_dead_p"] = {}
    scanio.write_rows(tmp_path / "scan" / scanio.OBS, rows)
    d = cv_eval.evaluate(tmp_path / "scan", 112691800)["deaths"]
    assert d["api_in_observed_time"] == 0 and d["recall_observed"] is None


def test_r2_18_a_scan_folder_belongs_to_one_recording(tmp_path):
    scanio.bind_source(tmp_path, "aaaa")
    scanio.bind_source(tmp_path, "aaaa")
    with pytest.raises(SystemExit, match="another recording"):
        scanio.bind_source(tmp_path, "bbbb")
    old = tmp_path / "old"
    old.mkdir()
    scanio.write_rows(old / scanio.OBS, [{"video_time_s": 1.0}])
    with pytest.raises(SystemExit, match="not recorded"):
        scanio.bind_source(old, "aaaa")


def test_r2_18_enrichment_is_tied_to_the_file_it_read(tmp_path):
    scanio.write_rows(tmp_path / scanio.OBS, [{"video_time_s": 1.0}])
    made_from = scanio.stamp(tmp_path)
    # The scan replaces obs.jsonl while enrichment is still computing.
    scanio.write_rows(tmp_path / scanio.OBS, [{"video_time_s": 1.0}, {"video_time_s": 2.0}])
    scanio.write_rows(tmp_path / scanio.ENRICHED, [{"video_time_s": 1.0}])
    scanio.mark_enriched(tmp_path, made_from)
    assert not scanio.enrichment_is_current(tmp_path)


def test_r2_19_enrichment_and_temporary_files_stay_inside_the_project(tmp_path):
    with pytest.raises(ValueError, match="outside"):
        enrich.enrich(config.PROJECT_ROOT.parent / "data" / "example")
    target = tmp_path / scanio.OBS
    (tmp_path / (scanio.OBS + ".tmp")).symlink_to(config.PROJECT_ROOT.parent / "escaped.tmp")
    with pytest.raises(ValueError, match="outside"):
        scanio.write_rows(target, [{"video_time_s": 1.0}])
    assert not (config.PROJECT_ROOT.parent / "escaped.tmp").exists()


# --- round 3 -------------------------------------------------------------------------------


def test_r3_6_a_url_cannot_be_scanned_into_a_folder_that_holds_a_recording(tmp_path):
    out = tmp_path / "scan"
    out.mkdir()
    scanio.write_rows(out / scanio.OBS, [{"video_time_s": 1.0}])
    with pytest.raises(SystemExit, match="not a local file"):
        scan.main(["https://example.invalid/v.m3u8", "--reader", "glyph", "--out", str(out)])
    assert scanio.read_rows(out / scanio.OBS) == [{"video_time_s": 1.0}]


def test_r3_6_rows_without_a_recording_marker_are_never_replaced(tmp_path):
    out = tmp_path / "scan"
    out.mkdir()
    scanio.write_rows(out / scanio.OBS, [{"video_time_s": 1.0}])
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x" * 100)
    with pytest.raises(SystemExit, match="not recorded"):
        scan.main([str(video), "--reader", "glyph", "--out", str(out), "--replace"])
    assert scanio.read_rows(out / scanio.OBS) == [{"video_time_s": 1.0}]


def test_r3_17_a_replacement_with_no_frames_keeps_the_earlier_scan(tmp_path, monkeypatch):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x" * 100)
    out = tmp_path / "scan"
    out.mkdir()
    scanio.bind_source(out, run.file_fingerprint(video))
    scanio.write_rows(out / scanio.OBS, [{"video_time_s": 1.0}])

    class Empty:
        def __init__(self, *_, **__):
            pass

        def __iter__(self):
            return iter(())

    monkeypatch.setattr(scan, "FfmpegSource", Empty)
    with pytest.raises(SystemExit, match="no frames"):
        scan.main([str(video), "--reader", "glyph", "--out", str(out), "--replace"])
    assert scanio.read_rows(out / scanio.OBS) == [{"video_time_s": 1.0}]


def test_r3_4_a_structure_event_does_not_bring_back_withheld_features(tmp_path):
    from helpers import ScriptedReader, synthetic_frame

    from dlns_live.video.source import Frame

    class Reader:
        def is_minimap_visible(self, crop):
            return True

        def read(self, crop):
            return []

    class Tracker:
        lost_before_join: dict = {}

        def __init__(self, **_):
            pass

        def counts_known(self):
            return True

        def update(self, structures, t):
            return [("amber:walker:0", t)] if t == 130.0 else []

    pipeline = make(Store(tmp_path / "live.sqlite"), minimap=(Reader(), Tracker))
    snaps = [step(pipeline, 100 + i, i) for i in range(30)]
    assert snaps[-1]["win_probability"] is not None
    reader = ScriptedReader()
    reader.clock = "0:30"
    pipeline.reader = reader
    swapped = pipeline.process_frame(Frame(0, 130.0, synthetic_frame(left="sapphire")))
    assert swapped["win_probability"] is None


def test_r3_7_voiding_the_match_end_removes_the_winner_and_the_stored_outcome(tmp_path):
    from helpers import obs

    from dlns_live.engine.engine import Engine

    board = {
        "winner_screen": "left",
        "faction": {"left": "amber", "right": "sapphire"},
        "match_id": 112691800,
        "game_time_s": 10,
        "names": {},
        "kills": {},
    }

    def stream():
        s = [obs(100 + i, i) for i in range(10)]
        for i in range(3):
            o = obs(120 + i, None, in_game=False)
            o.postgame = board
            s.append(o)
        return s

    engine = Engine("src", None)
    for o in stream():
        engine.process(o)
    end = next(e for e in engine.match.events if e.type == "match_end")
    assert engine.match.winner == "amber"
    engine = Engine("src", None, [{"kind": "void_event", "payload": {"event_id": end.event_id}}])
    for o in stream():
        engine.process(o)
    ends = [e for e in engine.match.events if e.type == "match_end"]
    assert [e.status for e in ends] == ["voided"] and engine.match.winner is None

    store = Store(tmp_path / "live.sqlite")
    store.add_source("src", "file", None)
    store.put_match(
        {
            "match_key": "src#1",
            "source_id": "src",
            "match_id": 112691800,
            "series_id": None,
            "game_number": None,
            "amber_team_id": None,
            "sapphire_team_id": None,
            "amber_name": None,
            "sapphire_name": None,
            "amber_screen": None,
            "side_status": "unverified",
            "side_evidence": {},
            "first_video_time_s": 0.0,
            "last_video_time_s": 1.0,
        }
    )
    store.put_outcome(112691800, "amber", 10, "broadcast")
    store.put_outcome(112691800, "amber", 10, "api")
    store.clear_derived("src")
    left = [r[0] for r in store.conn.execute("SELECT label_source FROM outcomes")]
    assert left == ["api"]


def test_r3_13_resume_can_be_tried_again_after_a_failure(tmp_path):
    store = Store(tmp_path / "live.sqlite")
    feed(make(store), 10)

    class Failing(Model):
        fail = True

        def predict(self, features):
            if self.fail and features["game_time_s"] >= 6:
                raise RuntimeError("model broke")
            return super().predict(features)

    rebuild = make(store, run_id="rebuild")
    rebuild.model = Failing()
    with pytest.raises(RuntimeError):
        rebuild.resume()
    rebuild.model.fail = False
    rebuild.resume()
    assert rebuild._n == 10
    starts = store.conn.execute("SELECT count(*) FROM events WHERE type='match_start'").fetchone()
    assert starts[0] == 1


def test_r3_16_a_cut_through_a_url_cannot_leak_its_query(monkeypatch):
    from collections import deque

    from dlns_live.video.source import redact

    lines = [b"open https://example.invalid/live/file?token=SECRET&x=1 failed\n"]
    lines += [b"e" * 125 + b"\n" for _ in range(10)]
    tail = deque(lines, maxlen=12)
    text = "\n".join(redact(x.decode().rstrip()) for x in tail).strip()[-1500:]
    assert "SECRET" not in text and "token" not in text


def test_structures_lost_before_joining_are_counted_only_once_all_are_known(tmp_path):
    """Codex model-serve r1 #8: joining late must not turn unknown history into zero losses."""

    class Reader:
        def is_minimap_visible(self, crop):
            return True

        def read(self, crop):
            return []

    class Tracker:
        def __init__(self, **_):
            self.lost_before_join, self.n = {}, 0

        def counts_known(self):
            return self.n >= 20

        def update(self, structures, t):
            self.n += 1
            if self.n == 20:
                self.lost_before_join = {"amber:guardian:0": None, "amber:walker:1": None}
            if self.n == 25:
                self.lost_before_join = {"amber:guardian:0": None}
            return []

    pipeline = make(Store(tmp_path / "live.sqlite"), minimap=(Reader(), Tracker))
    snaps = [step(pipeline, 100 + i, 600 + i) for i in range(40)]
    lost = [s["sides"]["amber"]["structures_lost"] for s in snaps]
    assert lost[10] is None
    assert next(x for x in lost if x is not None) == {"guardian": 1, "walker": 1}
    assert snaps[-1]["sides"]["amber"]["structures_lost"] == {"guardian": 1, "walker": 0}
    assert snaps[-1]["sides"]["sapphire"]["structures_lost"] == {}
    assert not [e for e in pipeline.engine.match.events if e.type == "objective"]
