"""`scripts/kill_sensitivity.py` pure logic on synthetic frames (label_source = synthetic)."""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

_spec = importlib.util.spec_from_file_location(
    "kill_sensitivity", Path(__file__).parents[1] / "scripts" / "kill_sensitivity.py"
)
ks = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ks)


def frame():
    return pd.DataFrame(
        {
            "amber_kills": [0.0, 4.0, 10.0],
            "amber_kills_180s": [0.0, 1.0, 3.0],
            "sapphire_kills": [2.0, 2.0, 8.0],
            "sapphire_kills_180s": [2.0, 0.0, 1.0],
            "game_time_s": [180.0, 600.0, 1500.0],  # row 0: the first snapshot
        }
    )


def test_old_error_moves_only_the_cumulative_count_and_clamps_at_zero():
    out = ks.perturb_kills(frame(), {"amber": -2}, "old")
    assert out["amber_kills"].tolist() == [0.0, 2.0, 8.0]
    assert out["amber_kills_180s"].tolist() == [0.0, 1.0, 3.0]
    assert out["sapphire_kills"].tolist() == [2.0, 2.0, 8.0]


def test_recent_error_moves_the_window_by_the_applied_change_within_bounds():
    out = ks.perturb_kills(frame(), {"amber": -2, "sapphire": 3}, "recent")
    # amber: applied change 0, -2, -2; window clamped to [0, kills]
    assert out["amber_kills"].tolist() == [0.0, 2.0, 8.0]
    assert out["amber_kills_180s"].tolist() == [0.0, 0.0, 1.0]
    assert out["sapphire_kills"].tolist() == [5.0, 5.0, 11.0]
    assert out["sapphire_kills_180s"].tolist() == [5.0, 3.0, 4.0]


def test_per_row_deltas_and_input_untouched():
    f = frame()
    out = ks.perturb_kills(f, {"sapphire": np.array([-5, 0, 1])}, "old")
    assert out["sapphire_kills"].tolist() == [0.0, 2.0, 9.0]
    assert f["sapphire_kills"].tolist() == [2.0, 2.0, 8.0]


def test_unknown_window_is_refused():
    with pytest.raises(ValueError):
        ks.perturb_kills(frame(), {"amber": 1}, "sometime")


def test_phases_split_at_ten_and_twenty_minutes():
    assert ks.phase_of([0, 599, 600, 1199, 1200, 3000]).tolist() == [
        "early",
        "early",
        "mid",
        "mid",
        "late",
        "late",
    ]


def test_summary_and_empty_summary():
    s = ks.summarize([0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
    assert (s["n"], s["median"], s["p90"], s["max"]) == (11, 0.5, 0.9, 1.0)
    assert ks.summarize([]) == {"n": 0, "median": None, "p90": None, "max": None}


def test_scenarios_cover_both_sides_both_signs_and_two_sided_errors():
    names = {name: (group, da, ds) for name, group, da, ds in ks.scenarios()}
    assert names["amber-3"] == ("one_side_k3", -3, 0)
    assert names["sapphire+5"] == ("one_side_k5", 0, 5)
    assert sum(g == "one_side_k1" for g, _, _ in names.values()) == 4
    assert names["amber+1_sapphire-1"] == ("both_opposite_1", 1, -1)


def test_side_errors_from_k11_rows():
    rows = [{"kills": {"amber": 36, "sapphire": 16}, "api_kills": {"amber": 37, "sapphire": 18}}]
    assert ks.side_errors(rows) == [1, 2]


# --- Codex late r1 #10: removals only where the kills exist ---------------------------------


def test_an_old_removal_needs_old_kills_and_a_recent_one_recent_kills():
    f = frame()  # amber kills 0, 4, 10 with 0, 1, 3 recent (old: 0, 3, 7)
    assert ks.applicable(f, {"amber": -3}, "old").tolist() == [False, True, True]
    assert ks.applicable(f, {"amber": -2}, "recent").tolist() == [False, False, True]
    # Codex late r2 #9: no old kill can be added at the first snapshot (no time before it).
    assert ks.applicable(f, {"amber": 5}, "old").tolist() == [False, True, True]
    assert ks.applicable(f, {"amber": 5}, "recent").tolist() == [True, True, True]


def test_no_applicable_perturbation_leaves_total_below_recent():
    f = frame()
    for name, _group, da, ds in ks.scenarios():
        for window in ks.WINDOWS:
            deltas = {"amber": da, "sapphire": ds}
            ok = ks.applicable(f, deltas, window)
            out = ks.perturb_kills(f, deltas, window)[ok]
            for side in ks.SIDES:
                assert (out[f"{side}_kills"] >= out[f"{side}_kills_180s"]).all(), name
                assert (out[f"{side}_kills_180s"] >= 0).all(), name


def test_opposite_errors_up_to_three_kills_are_simulated():
    names = {name: (group, da, ds) for name, group, da, ds in ks.scenarios()}
    assert names["amber+3_sapphire-3"] == ("both_opposite_3", 3, -3)
    assert names["both-2"] == ("both_same_2", -2, -2)


def test_api_kills_at_counts_the_other_sides_deaths():
    from types import SimpleNamespace

    norm = SimpleNamespace(deaths={0: [(100, 10, 1), (300, 10, 2)], 1: [(50, 10, 7)]})
    k = ks.api_kills_at(norm, 300)
    assert k == {
        "amber_kills": 1.0,
        "amber_kills_180s": 0.0,
        "sapphire_kills": 2.0,
        "sapphire_kills_180s": 1.0,
    }


# --- Codex late r2 #8: mixed-age errors ------------------------------------------------------


def test_mixed_error_moves_total_by_both_and_window_by_recent():
    f = frame()
    out = ks.perturb_mixed(f, "amber", -3, 6)  # cumulative +3: three old gone, six recent extra
    assert out["amber_kills"].tolist() == [3.0, 7.0, 13.0]
    assert out["amber_kills_180s"].tolist() == [6.0, 7.0, 9.0]
    assert ks.applicable_mixed(f, "amber", -3, 6).tolist() == [False, True, True]
    assert ks.applicable_mixed(f, "amber", 3, -1).tolist() == [False, True, True]
    assert ks.applicable_mixed(f, "amber", 0, -2).tolist() == [False, False, True]


def test_no_applicable_mixed_error_breaks_the_counts():
    f = frame()
    for c in ks.MIXED:
        for r in ks.MIXED:
            for side in ks.SIDES:
                ok = ks.applicable_mixed(f, side, c - r, r)
                out = ks.perturb_mixed(f, side, c - r, r)[ok]
                assert (out[f"{side}_kills"] >= out[f"{side}_kills_180s"]).all(), (c, r)
                assert (out[f"{side}_kills_180s"] >= 0).all(), (c, r)


def test_interval_decides_zero_before_rounding():
    # Codex late r3 #6: a lower end of 3e-6 rounded to 5 places read as 0.
    out = ks._interval({"diff": 0.00012723, "lo": 0.00000302, "hi": 0.00024327})
    assert out["excludes_zero"] and out["lo"] == 3.02e-06
    assert not ks._interval({"diff": 0.0, "lo": -1e-4, "hi": 1e-4})["excludes_zero"]


def test_two_sided_grid_uses_joint_eligibility_and_records_both_differences():
    class Tier:
        def predict_frame(self, f):
            # A toy model reading both differences.
            kd = f["amber_kills"] - f["sapphire_kills"]
            rd = f["amber_kills_180s"] - f["sapphire_kills_180s"]
            return 0.5 + 0.01 * kd + 0.02 * rd

    from types import SimpleNamespace

    bundle = SimpleNamespace(tiers={2: Tier(), 3: Tier()})
    out = ks.two_sided_table(bundle, frame())
    case = out["cases"]["amber-3/+3_sapphire-3/+0"]  # Codex's example
    assert case["kill_diff_error"] == 3 and case["recent_diff_error"] == 3
    # Joint eligibility: amber needs 3 old kills and sapphire 3 old kills: only row 2.
    assert case["tier3"]["n"] == 1
    assert out["within_target"]["tier3"]["worst_p90"] >= case["tier3"]["p90"]
