"""The background model inside the pipeline: stored, never shown, never in the way."""

import copy
import sqlite3

import pytest
from test_pipeline import Bus, Model, feed, make

from dlns_live.db.store import Store


class ContextModel(Model):
    def predict(self, features, context=None):
        return self._P()


class Shadow:
    model_version = "v6+team1"

    def __init__(self, fail=False):
        self.fail, self.gaps = fail, []

    def gap(self, match_id, amber, sapphire, start, evening):
        self.gaps.append((match_id, amber, sapphire, start))
        return 0.5

    def predict(self, features, tier, gap):
        if self.fail:
            raise RuntimeError("broken")
        return 0.9


def run(tmp_path, name, shadow, teams=("a", "b"), variant=None, live=True):
    store = Store(tmp_path / f"{name}.sqlite")
    bus = Bus()
    p = make(store, bus=bus, live_capture=live)
    p.model, p.shadow = ContextModel(), shadow
    if variant:
        p.model._P = type("P", (Model._P,), {"variant": variant})
    p.engine.context = lambda: dict(zip(("amber_team", "sapphire_team"), teams, strict=True))
    feed(p, 12)
    shown = copy.deepcopy(bus.snapshots)
    for s in shown:
        s.pop("wall_time")
        s["health"] = {k: v for k, v in s["health"].items() if not k.endswith("_ms")}
    stored = dict(
        store.conn.execute("SELECT model_version, count(*) FROM predictions GROUP BY 1").fetchall()
    )
    return shown, stored


@pytest.fixture(autouse=True)
def fixed_time(monkeypatch):
    from dlns_live import pipeline as pl

    monkeypatch.setattr(pl, "_archived_start", lambda match_id: None)
    monkeypatch.setattr(pl.time, "time", lambda: 2_000_000_000)


def test_what_is_shown_is_the_same_with_and_without_it(tmp_path):
    shadow = Shadow()
    without, live_only = run(tmp_path, "a", None)
    shown, both = run(tmp_path, "b", shadow)
    assert shown == without and "team1" not in str(shown)
    assert both["test-model"] == live_only["test-model"]
    assert both["v6+team1"] > 0
    assert len(shadow.gaps) == 1  # rated once a match, not once a frame


def test_a_failure_leaves_the_live_prediction_alone(tmp_path, capsys):
    without, live_only = run(tmp_path, "a", None)
    shown, stored = run(tmp_path, "b", Shadow(fail=True))
    assert shown == without and stored == live_only
    assert capsys.readouterr().out.count("in the background: off") == 1


@pytest.mark.parametrize("kw", [{"teams": ("a", None)}, {"variant": "structures"}, {"live": False}])
def test_silent_without_teams_kickoff_or_a_tier_model(tmp_path, kw):
    assert "v6+team1" not in run(tmp_path, "a", Shadow(), **kw)[1]


def test_a_full_disk_is_the_frames_failure(tmp_path):
    """SQLite may undo the whole transaction then; the frame must not go on (Claude r6 #7)."""
    store = Store(tmp_path / "a.sqlite")
    p = make(store, live_capture=True)
    p.model, p.shadow = ContextModel(), Shadow()
    p.engine.context = lambda: {"amber_team": "a", "sapphire_team": "b"}

    def full(features, tier, gap):
        store.conn.execute("ROLLBACK")
        raise sqlite3.OperationalError("database or disk is full")

    p.shadow.predict = full
    with pytest.raises(sqlite3.OperationalError):
        feed(p, 12)
