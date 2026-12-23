"""Team strength in the background (`ml/team_shadow.py`) on synthetic results and frames."""

import gzip
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from dlns_live.db.store import Store
from dlns_live.ml import team_shadow as ts
from dlns_live.ml.features import PayloadError
from dlns_live.ml.model import TierModel, anti_names

DAY = 86400
T0 = 1_800_000_000  # the freeze


def tiers():
    out = {}
    for t in (1, 2, 3):
        n = 3 * len(anti_names(t))
        coef = np.zeros(n)
        coef[0] = 1.0
        out[t] = TierModel(t, "logistic", coef=coef, scale=np.ones(n))
    return out


def frozen(results=(), **kw):
    head = {"features": ["elo_diff"], "a": 1.0, "coef": [2.0, 1.0], "b": 0.0}
    return {
        "model_version": "v6+team1", "base_model_version": "v6", "base_digest":
        ts.base_digest(tiers()), "frozen_at": T0, "k": 64.0, "half_life_days": None, "cap": 300.0,
        "heads": {str(t): head for t in (1, 2, 3)}, "slopes_without": {"1": 1, "2": 1, "3": 1},
        "results": [list(r) for r in results],
    } | kw  # fmt: skip


def shadow(results=(), later=None, **kw):
    return ts.TeamShadow(frozen(results, **kw), tiers(), later or {})


def game(i, start, won=1, a="a", b="b", length=1800):
    return (i, start, start + length, a, b, won)


FEATURES = {"game_time_s": 60.0, "amber_souls": 5000.0, "sapphire_souls": 4000.0}


def test_a_result_counts_from_the_end_of_the_game_and_never_for_itself():
    s = shadow([game(1, T0)])
    assert s.gap(9, "a", "b", T0 + 1800) == 0.0  # ended at this very second
    assert s.gap(9, "a", "b", T0 + 1801) == pytest.approx(64 / 400)
    assert s.gap(1, "a", "b", T0 + 1801) == 0.0
    assert s.gap(9, "c", "d", T0 + 1801) == 0.0  # teams without a result


def test_the_result_of_an_earlier_game_the_same_evening_is_used_once():
    s = shadow([game(1, T0 - DAY)])
    evening = {2: ts._result(T0, T0 + 1800, "a", "b", True)}
    more = s.gap(3, "a", "b", T0 + 2000, evening)
    assert more > s.gap(3, "a", "b", T0 + 2000)
    archived = shadow([game(1, T0 - DAY)], {2: evening[2]})
    assert archived.gap(3, "a", "b", T0 + 2000, evening) == more


def test_the_frozen_or_archived_result_wins_over_the_one_read_from_the_broadcast():
    s = shadow([game(1, T0)])
    wrong = {1: ts._result(T0, T0 + 1800, "a", "b", False)}
    assert s.gap(3, "a", "b", T0 + DAY, wrong) == s.gap(3, "a", "b", T0 + DAY) > 0


def test_the_gap_is_capped_and_swapping_sides_mirrors_the_probability():
    s = shadow([game(i, T0 + i * DAY) for i in range(60)])
    late = T0 + 90 * DAY
    assert s.gap(99, "a", "b", late) == 0.75
    assert s.gap(99, "b", "a", late) == -0.75
    mirrored = FEATURES | {"amber_souls": 4000.0, "sapphire_souls": 5000.0}
    p = s.predict(FEATURES, 1, 0.75)
    assert p == pytest.approx(1 - s.predict(mirrored, 1, -0.75))
    assert p > s.predict(FEATURES, 1, 0.0)
    assert s.predict(FEATURES, 0, 0.75) is None


def test_it_refuses_another_base_model_and_never_stops_the_start(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(ts, "dlns_registry_dir", lambda: tmp_path / "none")
    monkeypatch.setattr(ts, "dlns_archive_dir", lambda: tmp_path / "none")
    file = tmp_path / "f.json"
    model = SimpleNamespace(bundle=SimpleNamespace(tiers=tiers()))
    file.write_text(json.dumps(frozen([game(1, T0)])))
    assert len(ts.load_shadow(model, file).results) == 1  # no archive: the frozen results
    file.write_text(json.dumps(frozen(base_digest="other")))
    assert ts.load_shadow(model, file) is None
    assert ts.load_shadow(object(), file) is None
    assert "off" in capsys.readouterr().out


def test_the_committed_file_is_complete():
    data = json.loads(ts.FILE.read_text())
    assert data["cap"] == ts.CAP and data["C"] == ts.C
    assert set(data["heads"]) == {"1", "2", "3"}
    assert all(r[2] <= data["frozen_at"] for r in data["results"])
    assert len({r[0] for r in data["results"]}) == len(data["results"])


def test_archived_results_skip_the_known_the_unidentified_and_the_broken(tmp_path, monkeypatch):
    rows = ["match_id,amber_team,sapphire_team,status"]
    rows += ["1,a,b,eligible", "2,a,b,eligible", "3,,,eligible_no_sides", "4,a,b,eligible"]
    rows += ["5,a,b,eligible", "6,a,b,void"]
    (tmp_path / "games.csv").write_text("\n".join(rows))
    for i in (1, 2, 3, 4, 6):
        with gzip.open(tmp_path / f"{i}.json.gz", "wt") as fh:
            json.dump({"id": i}, fh)

    def fake(payload):
        if payload["id"] == 4:
            raise PayloadError("broken")
        return SimpleNamespace(winner=1, start_time=T0, duration_s=100)

    monkeypatch.setattr(ts, "normalize_match", fake)
    found = ts.archived_results([1], tmp_path, tmp_path)
    assert list(found) == [2] and found[2].amber_won is False and found[2].end == T0 + 100


def evening_store(side_status="confirmed", kickoff=True, sapphire="b"):
    store = Store(":memory:")
    c = store.conn
    c.execute("INSERT INTO sources VALUES ('s', 'device', NULL, NULL, 'now')")
    c.execute(
        "INSERT INTO matches (match_key, source_id, match_id, amber_team_id, sapphire_team_id, "
        "side_status) VALUES ('s#7', 's', 7, 'a', ?, ?)",
        (sapphire, side_status),
    )
    store.put_outcome(7, "sapphire", 1500, "broadcast")
    if kickoff:
        c.execute("INSERT INTO meta VALUES ('kickoff_utc:s:7', ?)", (str(T0),))
    return store


def test_the_evening_results_come_from_confirmed_live_games_only():
    found = ts.results_of_evening(evening_store().conn)
    assert found == {7: ts._result(T0, T0 + 1500, "a", "b", False)}
    assert ts.results_of_evening(evening_store(side_status="conflict").conn) == {}
    assert ts.results_of_evening(evening_store(kickoff=False).conn) == {}  # a recording
    assert ts.results_of_evening(evening_store(sapphire=None).conn) == {}


# -- scoring --------------------------------------------------------------------------------


def snapshots(n, start=T0):
    rng = np.random.default_rng(1)
    rows = []
    for i in range(n):
        for t in (180, 360, 900):
            rows.append(
                {"match_id": i, "group": f"g{i // 2}", "start_time": start + i * DAY,
                 "game_time_s": t, "duration_s": 1800, "label": int(rng.random() < 0.7)}
            )  # fmt: skip
    return pd.DataFrame(rows)


def columns(frame, better):
    """The background model shown as surer of the winner by ``better`` in logit."""
    side = np.where(frame["label"] == 1, 1, -1)
    for t in (1, 2):
        frame[f"live_{t}"] = 0.5
        frame[f"team_{t}"] = 1 / (1 + np.exp(-better * side))
    return frame


def test_the_rule():
    good, bad = columns(snapshots(40), 0.3), columns(snapshots(40), -0.3)
    assert ts.decide(good, 70)[0] == "go on"  # too early to call it better
    assert ts.decide(good, 200)[0].startswith("better")
    assert ts.decide(bad, 70)[0].startswith("worse")
    same = columns(snapshots(40), 0.0)
    assert ts.decide(same, 200)[0] == "go on"
    assert ts.decide(same, 400)[0].startswith("not shown")
    late = good.copy()
    k = late["game_time_s"] >= ts.EARLY_S  # better early, much worse afterwards
    for column in ("team_1", "team_2"):
        late.loc[k, column] = np.where(late.loc[k, "label"] == 1, 0.05, 0.95)
    assert ts.decide(late, 200)[0] == "go on"


def full(frame):
    for key in {k for m in tiers().values() for k in m.required_keys()} - {"game_time_s"}:
        frame[key] = 1000.0
    return frame


def scored(n, monkeypatch, start=T0):
    frame = full(snapshots(n, start))
    later = {i: ts._result(start + i * DAY, start + i * DAY + 1800, "a", "b", i % 3 > 0)
             for i in range(n)}  # fmt: skip
    live = SimpleNamespace(bundle=SimpleNamespace(tiers=tiers()))
    return shadow([], later), live, frame


def test_nothing_is_shown_before_a_look_and_a_look_uses_its_first_matches(monkeypatch):
    monkeypatch.setattr(ts, "LOOKS", (4, 8, 12))
    s, live, frame = scored(3, monkeypatch)
    assert ts.score(s, live, frame) == {
        "model_version": "v6+team1", "new rated matches": 3, "next look at": 4
    }  # fmt: skip
    s, live, frame = scored(7, monkeypatch)
    out = ts.score(s, live, frame)
    assert out["look"] == 4 and out["next look at"] == 8
    assert out["whole game"][2]["matches"] == 4


def test_only_rated_matches_after_the_freeze_count(monkeypatch):
    s, live, frame = scored(6, monkeypatch, start=T0 - 2 * DAY)
    del s.results[5]  # teams unknown
    rows = ts.score_rows(s, live, frame)
    assert list(rows["match_id"].unique()) == [2, 3, 4]
    # Each match is rated on the games before it: match 2 knows 0 (lost) and 1 (won).
    assert rows.groupby("match_id")["gap"].first()[2] == s.gap(2, "a", "b", T0)


def test_the_scorer_and_the_analyzer_give_the_same_probability(monkeypatch):
    s, live, frame = scored(6, monkeypatch)
    rows = ts.score_rows(s, live, frame)
    for r in rows.to_dict("records"):
        for t in (1, 2, 3):
            assert s.predict(r, t, r["gap"]) == pytest.approx(r[f"team_{t}"], abs=1e-12)
