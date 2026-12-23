"""`scripts/alive_accuracy.py` pure logic on synthetic data (label_source = synthetic)."""

import importlib.util
from pathlib import Path

import pandas as pd

_spec = importlib.util.spec_from_file_location(
    "alive_accuracy", Path(__file__).parents[1] / "scripts" / "alive_accuracy.py"
)
aa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(aa)


def test_api_alive_counts_distinct_players_in_half_open_intervals():
    deaths = [(100, 10, 1), (105, 10, 1), (108, 4, 2)]  # slot 1 twice, overlapping
    assert aa.api_alive_at(deaths, 99) == 6
    assert aa.api_alive_at(deaths, 100) == 5
    assert aa.api_alive_at(deaths, 108) == 4  # slot 1 counted once
    assert aa.api_alive_at(deaths, 112) == 5  # slot 2 back at 108 + 4
    assert aa.api_alive_at(deaths, 114) == 5  # slot 1 still dead from the second death
    assert aa.api_alive_at(deaths, 115) == 6


def test_error_distribution_clips_to_plus_minus_three():
    assert aa.error_distribution([0, 0, 1, -1, 4, -5, 2]) == {
        "-3": 1,
        "-2": 0,
        "-1": 1,
        "0": 2,
        "1": 1,
        "2": 1,
        "3": 1,
    }


def test_unit_events_split_multi_steps_and_skip_gaps_and_unknowns():
    series = {10: 6, 11: 4, 12: None, 13: 3, 14: 3, 20: 5, 21: 6}
    # 10->11 two drops; 11->13 crosses an unknown; 14->20 is a 6 s gap; 20->21 one rise.
    assert aa.unit_events(series, max_gap=3) == [(11, -1), (11, -1), (21, 1)]


def test_pair_events_matches_nearest_same_sign_within_window():
    api = [(100, -1), (200, 1), (300, -1)]
    engine = [(102, -1), (101, 1), (199, 1), (203, 1), (340, -1)]
    lags, missed, extra = aa.pair_events(api, engine, window=(-10, 20))
    assert lags == [2, -1]  # the rise at 101 is the wrong sign for the drop at 100
    assert missed == [2]  # 340 is 40 s late: outside the window
    assert extra == [1, 3, 4]


def test_pair_events_does_not_reuse_an_engine_event():
    lags, missed, _ = aa.pair_events([(100, -1), (101, -1)], [(102, -1)], window=(-10, 20))
    assert lags == [2] and missed == [1]


def test_fights_need_three_deaths_in_fifteen_seconds_and_chain_the_rest():
    deaths = [(t, 30, i) for i, t in enumerate([100, 105, 112, 125, 300, 310, 330])]
    # 100/105/112 within 15 s; 125 chains on (13 s after 112). 300/310 only two in 15 s.
    assert aa.fights(deaths) == [(100, 125, 4)]


def test_gross_runs_join_short_gaps_and_keep_the_largest_error():
    engine = {1: 3, 2: 6, 3: None, 4: 5, 5: 3, 10: 0}
    api = {1: 3, 2: 2, 3: 2, 4: 2, 5: 3, 10: 3}
    assert aa.gross_runs(engine, api) == [
        {"start_s": 2, "end_s": 4, "seconds": 2, "max_error": 4},
        {"start_s": 10, "end_s": 10, "seconds": 1, "max_error": -3},
    ]


def test_perturb_alive_clamps_to_zero_and_six():
    frame = pd.DataFrame({"amber_alive": [0.0, 3.0, 6.0], "sapphire_alive": [6.0, 6.0, 1.0]})
    out = aa.perturb_alive(frame, {"amber": 2, "sapphire": -2})
    assert out["amber_alive"].tolist() == [2.0, 5.0, 6.0]
    assert out["sapphire_alive"].tolist() == [4.0, 4.0, 0.0]
    assert frame["amber_alive"].tolist() == [0.0, 3.0, 6.0]  # input untouched


def test_accuracy_separates_unknown_from_known():
    out = aa.accuracy([(None, 6), (6, 6), (5, 6), (6, 4)])
    assert out["unknown"] == 1 and out["known"] == 3
    assert out["exact"] == 1 and out["exact_share"] == round(1 / 3, 4)
    assert out["within_1_share"] == round(2 / 3, 4)
    assert out["error"]["2"] == 1 and out["error"]["-1"] == 1


def test_phase_bins():
    assert [aa.phase_of(t) for t in (0, 599, 600, 1199, 1200, 1800)] == [
        "0-10",
        "0-10",
        "10-20",
        "10-20",
        "20-30",
        "30+",
    ]


def test_titan_uncertain_covers_titan_fall_to_api_respawn_of_the_dead_only():
    # slot 1 dead 1700-1770 spans the titan fall at 1735; slot 2 (1600-1650) is back before
    # it, slot 3 dies after it (its timer is already the post-cut one).
    deaths = [(1700, 70, 1), (1600, 50, 2), (1740, 60, 3)]
    out = aa.titan_uncertain(deaths, [1735])
    assert out == set(range(1735, 1770))
    assert aa.titan_uncertain(deaths, []) == set()
    # two dead at the fall: the window runs to the later API respawn
    assert max(aa.titan_uncertain([(1700, 70, 1), (1720, 65, 2)], [1735])) == 1784


_bspec = importlib.util.spec_from_file_location(
    "badge_misses", Path(__file__).parents[1] / "scripts" / "badge_misses.py"
)
bm = importlib.util.module_from_spec(_bspec)
_bspec.loader.exec_module(bm)


def test_badge_over_count_ignores_the_lag_window_and_unknowns():
    assert bm.over_count(5, [4, 4, 5, 5]) is False  # API had 5 within the lag window
    assert bm.over_count(5, [4, 4, 4, 4]) is True
    assert bm.over_count(None, [0, 0, 0, 0]) is False


def test_badge_runs_join_short_gaps():
    assert bm.runs([5, 1, 2, 4, 9]) == [(1, 5), (9, 9)]
    assert bm.runs([]) == []


# --- Codex late r1 #8: nothing is scored after the API's recorded end -----------------------


def _tick(match_id, t):
    from types import SimpleNamespace

    return SimpleNamespace(
        match=SimpleNamespace(match_id=match_id),
        phase="in_game",
        clock=SimpleNamespace(game_time_s=float(t)),
        features={"amber_alive": 6},
    )


def test_engine_series_stops_at_the_api_end():
    ticks = [_tick(7, t) for t in (1756, 1757, 1758, 1765)] + [_tick(8, 1700)]
    assert sorted(aa._engine_series(ticks, 7)) == [1756, 1757, 1758, 1765]
    assert sorted(aa._engine_series(ticks, 7, until_s=1758)) == [1756, 1757]


def test_engine_vs_api_counts_seconds_after_the_end_apart(monkeypatch):
    import sys
    from types import ModuleType, SimpleNamespace

    norm = SimpleNamespace(
        duration_s=110,
        deaths={0: [(100, 30, 1)], 1: []},  # the API respawn arithmetic runs past the end
        objectives=[],
    )
    feats = ModuleType("dlns_live.ml.features")
    feats.normalize_match = lambda payload: norm
    labels = ModuleType("dlns_live.tools.labels")
    labels.load_match = lambda match_id: {}
    monkeypatch.setitem(sys.modules, "dlns_live.ml.features", feats)
    monkeypatch.setitem(sys.modules, "dlns_live.tools.labels", labels)
    ticks = [_tick(7, t) for t in range(95, 120)]
    for tk in ticks:
        tk.features = {"amber_alive": 5 if 100 <= tk.clock.game_time_s < 130 else 6}
        tk.features["sapphire_alive"] = 6
        tk.features["amber_kills"] = tk.features["sapphire_kills"] = 0
    g = aa.engine_vs_api(7, ticks)
    assert g["last_s"] == 109
    assert g["engine_seconds_after_api_end"] == 10
    assert g["game_seconds"] == 15


def _fake_api(monkeypatch, norm):
    import sys
    from types import ModuleType

    feats = ModuleType("dlns_live.ml.features")
    feats.normalize_match = lambda payload: norm
    labels = ModuleType("dlns_live.tools.labels")
    labels.load_match = lambda match_id: {}
    monkeypatch.setitem(sys.modules, "dlns_live.ml.features", feats)
    monkeypatch.setitem(sys.modules, "dlns_live.tools.labels", labels)


def test_tolerance_does_not_take_the_api_past_its_end(monkeypatch):
    # Codex late r2 #6: one amber death at 100 for 10 s, match ends at 110. At 109 the engine
    # shows 6 alive, the API 5; the respawn the API arithmetic puts at 110 is not truth.
    from types import SimpleNamespace

    norm = SimpleNamespace(duration_s=110, deaths={0: [(100, 10, 1)], 1: []}, objectives=[])
    _fake_api(monkeypatch, norm)
    tk = _tick(7, 109)
    tk.features = {"amber_alive": 6, "sapphire_alive": 6, "amber_kills": 0, "sapphire_kills": 0}
    g = aa.engine_vs_api(7, [tk])
    amber = g["sides"]["amber"]
    assert amber["exact"] == 0
    assert amber["within_1s_share"] == 0.0


def test_a_fight_tail_stops_at_the_api_end(monkeypatch):
    from types import SimpleNamespace

    # Three amber deaths at 100-104 (a fight), the match ends at 106: the 5 s tail would
    # reach 109.
    deaths = [(100, 30, 1), (102, 30, 2), (104, 30, 3)]
    norm = SimpleNamespace(duration_s=106, deaths={0: deaths, 1: []}, objectives=[])
    _fake_api(monkeypatch, norm)
    ticks = []
    for t in range(95, 112):
        tk = _tick(7, t)
        alive = 6 - sum(1 for d, _, _ in deaths if d <= t)
        tk.features = {"amber_alive": alive, "sapphire_alive": 6}
        tk.features["amber_kills"] = tk.features["sapphire_kills"] = 0
        ticks.append(tk)
    g = aa.engine_vs_api(7, ticks)
    (fight,) = g["fights"]
    assert fight["seconds"] == 6  # 100..105, not 100..109
    assert fight["api_min_alive"] == 3


def test_no_second_before_the_end_is_unscorable_not_an_error(monkeypatch):
    from types import SimpleNamespace

    norm = SimpleNamespace(duration_s=100, deaths={0: [], 1: []}, objectives=[])
    _fake_api(monkeypatch, norm)
    ticks = [_tick(7, t) for t in (100, 101)]
    for tk in ticks:
        tk.features = {"amber_alive": 6, "sapphire_alive": 6, "amber_kills": 0}
        tk.features["sapphire_kills"] = 0
    g = aa.engine_vs_api(7, ticks)
    assert g["game_seconds"] == 0
    assert g["sides"]["amber"]["unscorable"] and g["sides"]["amber"]["known"] == 0


def test_a_scan_with_nothing_scoreable_reports_unscorable_end_to_end(monkeypatch):
    # Codex late r3 #4: only ticks after the API end. The per-second cost and the outcome
    # draw must report "unscorable" instead of raising.
    import sys
    from types import SimpleNamespace

    import numpy as np

    import dlns_live.ml.evaluate  # noqa: F401  (loaded before the features module is faked)

    norm = SimpleNamespace(duration_s=100, deaths={0: [], 1: []}, objectives=[])
    _fake_api(monkeypatch, norm)
    feats = sys.modules["dlns_live.ml.features"]
    feats.ALL_FEATURE_KEYS, feats.WINDOW_S = (), 180
    feats.snapshot_rows = lambda payload: [{"game_time_s": 0.0}]
    ticks = [_tick(7, 9999)]
    ticks[0].features = {"amber_alive": 6, "sapphire_alive": 6}
    out = aa.per_second_cost(None, {7: "scan"}, {"scan": ticks})
    assert out == {"label_source": "api", "seconds": 0, "unscorable": True}

    class Tier:
        def predict_frame(self, frame):
            return np.full(len(frame), 0.5)

    bundle = SimpleNamespace(tiers={2: Tier(), 3: Tier()})
    test = pd.DataFrame(
        {
            "label": [1, 0, 1, 0],
            "match_id": [1, 1, 2, 2],
            "amber_alive": [6.0] * 4,
            "sapphire_alive": [6.0] * 4,
        }
    )
    zero = {str(k): 0 for k in range(-3, 4)}
    res = aa.outcome_metrics(bundle, test, zero, seed=1)
    assert res["engine_error_draw"].startswith("unscorable")
    assert "random_sign_1|tier3" in res
