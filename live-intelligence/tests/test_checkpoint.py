"""The saved state of a live session (`checkpoint.py`): a resume from it gives exactly what an
uninterrupted run gives, and it is not used when anything it depends on has changed. Synthetic
observations (label_source = synthetic)."""

import json
import pickle

import pytest
from helpers import ScriptedReader, game, obs
from test_kill_gap import write_bundle

from dlns_live import checkpoint
from dlns_live import pipeline as pipeline_module
from dlns_live.db.store import Store
from dlns_live.ml.inference import load_model
from dlns_live.pipeline import CHECKPOINT_EVERY, Pipeline
from dlns_live.serve import StateBus
from dlns_live.vision.layout import DLNS_2026
from dlns_live.vision.minimap import MinimapReader, StructureTracker

CAM = "device:7@20261221T200000-aaaaaaaa"
GAME_2 = 112714806


@pytest.fixture(autouse=True)
def no_archive(monkeypatch):
    monkeypatch.setattr(pipeline_module, "_archived_start", lambda match_id: None)


def evening():
    """Two games with a break; the first game's ID is readable only after 30 s."""
    unread = game(100, 0, 30, static=False)
    first = game(130, 30, 170) + game(300, 200, 40, dead={("right", 2)}) + game(340, 240, 60)
    desk = [obs(400 + i, None, in_game=False) for i in range(70)]
    second = game(470, 0, 90, match_id=GAME_2, left="sapphire")
    second += game(560, 90, 60, match_id=GAME_2, left="sapphire", dead={("left", 4)})
    out = unread + first + desk + second
    for o in out:
        if o.in_game:
            o.structures, o.minimap_fills = [], [0.9, 0.2]
    return out


@pytest.fixture
def start(tmp_path):
    model = load_model(write_bundle(tmp_path / "model"))

    def go(db, **kw):
        store = Store(tmp_path / db)
        store.add_source(CAM, "device", None)
        kw = {"model": model, "fps": 1.0, "keep_capture_clock": True} | kw
        minimap = (MinimapReader.load_default(), StructureTracker)
        return Pipeline(
            CAM, store, DLNS_2026, ScriptedReader(), minimap=minimap, bus=StateBus(),
            commit_every=1, **kw,
        )  # fmt: skip

    return go


def feed(p, observations):
    for o in observations:
        p._advance(o, persist_obs=True, publish=True)
        p._n += 1
    return p


def rows(p):
    """Every derived row, without what names the process or the moment."""
    out = {}
    for table in ("matches", "events", "snapshots", "predictions", "observations", "outcomes"):
        found = []
        for r in p.store.conn.execute(f"SELECT * FROM {table}"):
            d = {k: v for k, v in dict(r).items() if k not in ("run_id", "processed_at")}
            if table == "snapshots":
                s = json.loads(d["state"])
                del s["wall_time"]
                d["state"] = json.dumps(s, sort_keys=True)
            found.append(json.dumps(d, sort_keys=True))
        out[table] = sorted(found)
    return out


def test_restarts_at_any_frame_leave_what_an_uninterrupted_run_leaves(start):
    seen = evening()
    whole = feed(start("whole.sqlite"), seen)
    p = start("killed.sqlite")
    done = 0
    for cut in [*range(CHECKPOINT_EVERY, len(seen), 13), len(seen)]:
        feed(p, seen[done:cut])
        done = cut
        history = p.bus.history()
        p.store.conn.close()  # killed: no last commit
        p = start("killed.sqlite")
        assert p.resume_from_checkpoint()
        # The graph has every point it had. It may also have the running game's points from
        # before its ID was read: a live bus starts the graph again when the ID appears.
        restored = p.bus.history()
        assert restored[len(restored) - len(history) :] == history
        assert all(t < 34 for t, _ in restored[: len(restored) - len(history)])
        assert p.bus.stats()["published"] == 0
        assert p._n == cut
    assert rows(p) == rows(whole)
    assert p.engine.match.match_id == GAME_2 and p.engine.finished_ids == {112691800}
    assert p.engine.match.kills == whole.engine.match.kills == {"amber": 1, "sapphire": 0}
    assert p.minimap[0].learned() == whole.minimap[0].learned() is not None
    assert p._structure_feed.match is p.engine.match and p._stored[0] is p.engine.match


def test_only_the_frames_after_the_saved_state_are_read_again(start, monkeypatch):
    p = feed(start("a.sqlite"), evening())
    n = p._n
    p.store.conn.close()
    p = start("a.sqlite")
    replayed = []
    monkeypatch.setattr(
        Pipeline, "_replay_stored", lambda self, o, f=Pipeline._replay_stored: (
            replayed.append(o.video_time_s), f(self, o))
    )  # fmt: skip
    changes = p.store.conn.total_changes
    assert p.resume_from_checkpoint()
    assert len(replayed) == n % CHECKPOINT_EVERY < n
    assert p.store.conn.total_changes == changes  # nothing is written


@pytest.mark.parametrize("change", ["fps", "code", "correction", "registry", "damaged", "none"])
def test_saved_state_is_not_used_when_what_it_depends_on_changed(start, monkeypatch, change):
    seen = evening()
    p = feed(start("a.sqlite"), seen)
    before = rows(p)
    p.store.conn.close()
    p = start("a.sqlite", **({"fps": 2.0} if change == "fps" else {}))
    db = p.store.conn
    if change == "code":
        monkeypatch.setattr(checkpoint, "_code_digest", lambda: "other")
    elif change == "correction":
        p.engine.corrections = [{"kind": "void_event", "payload": {"event_id": "x"}}]
    elif change == "registry":
        db.execute("INSERT INTO teams (team_id, display_name) VALUES ('new', 'New')")
    elif change == "damaged":
        db.execute("UPDATE checkpoints SET state = substr(state, 1, 500)")
    assert p.resume_from_checkpoint() is (change == "none")
    if change == "damaged":
        p.resume(continuing=True)  # what `run --resume` does next
        assert rows(p) == before and p._n == len(seen)


def test_a_session_that_had_ended_is_rebuilt_in_full(start):
    p = feed(start("a.sqlite"), evening())
    p.finish()
    p.store.commit()
    p.store.conn.close()
    assert not start("a.sqlite").resume_from_checkpoint()


def test_files_and_unsaved_sessions_have_no_saved_state(start):
    p = feed(start("a.sqlite", keep_capture_clock=False), evening())
    assert not p.store.conn.execute("SELECT 1 FROM checkpoints").fetchall()
    assert not p.resume_from_checkpoint()


def test_state_that_cannot_be_saved_does_not_stop_the_run(start, monkeypatch, capsys):
    def broken(state, store):
        raise TypeError("cannot pickle")

    monkeypatch.setattr(checkpoint, "dumps", broken)
    p = feed(start("a.sqlite"), evening())
    assert p._n == len(evening()) and capsys.readouterr().out.count("state not saved") == 1


@pytest.mark.parametrize(
    "payload", [b"cos\nsystem\n(S'true'\ntR.", b"cdlns_live.engine.engine\nhashlib\n."]
)
def test_loading_refuses_anything_but_the_analyzers_own_classes(payload):
    with pytest.raises(pickle.UnpicklingError, match="not part of"):
        checkpoint.loads(payload, None)


# --- Claude r1 #2, #3 -------------------------------------------------------------------------


def test_a_frame_interrupted_while_it_is_written_leaves_nothing(start, monkeypatch):
    seen = evening()
    whole = feed(start("whole.sqlite"), seen)
    at = whole.store.conn.execute(
        "SELECT min(video_time_s) FROM events WHERE type='death'"
    ).fetchone()[0]
    p = start("a.sqlite")
    put = Store.put_event

    def interrupted(self, row):
        if row["type"] == "death":
            raise KeyboardInterrupt
        return put(self, row)

    monkeypatch.setattr(Store, "put_event", interrupted)
    with pytest.raises(KeyboardInterrupt):
        feed(p, seen)
    p.store.commit()  # as `Pipeline.run` and `run.main` do on the way out
    done = p.store.conn.execute("SELECT count(*) FROM observations").fetchone()[0]
    assert seen[done].video_time_s >= at
    p.store.conn.close()
    monkeypatch.setattr(Store, "put_event", put)
    p = start("a.sqlite")
    assert p.resume_from_checkpoint()
    assert rows(feed(p, seen[done:])) == rows(whole)


def test_a_changed_data_file_changes_the_code_digest(tmp_path, monkeypatch):
    package = tmp_path / "pkg"
    for name in ("engine/e.py", "vision/v.py", "vision/minimap_model.json", "db/store.py",
                 "pipeline.py", "checkpoint.py"):  # fmt: skip
        (package / name).parent.mkdir(parents=True, exist_ok=True)
        (package / name).write_text("1")
    monkeypatch.setattr(checkpoint, "PACKAGE", package)
    digest = checkpoint._code_digest.__wrapped__
    seen = {digest()}
    for name in ("vision/minimap_model.json", "db/store.py", "engine/e.py"):
        (package / name).write_text("2")
        seen.add(digest())
    assert len(seen) == 4


def test_a_key_that_cannot_be_made_stops_neither_the_run_nor_a_resume(start, monkeypatch):
    p = feed(start("a.sqlite"), evening()[:60])
    p.store.conn.close()

    def unreadable(*args, **kw):
        raise OSError("unreadable")

    monkeypatch.setattr(checkpoint, "fingerprint", unreadable)
    assert not start("a.sqlite").resume_from_checkpoint()
    assert feed(start("b.sqlite"), evening()[:60])._n == 60
