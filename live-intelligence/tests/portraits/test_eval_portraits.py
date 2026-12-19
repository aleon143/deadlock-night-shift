"""Rejuvenator scoring in `tools.eval_portraits` (review extras-r2 #15): the claim-time window
is a `weak` proxy, never API credit state, and unreadable boxes abstain."""

from __future__ import annotations

from dlns_live.tools import eval_portraits as ep

MATCH = {"mid_boss": [{"destroyed_time_s": 1000, "team_claimed": 0, "team_killed": 1}]}


def test_proxy_window_is_labelled_weak_and_ignores_spent_credits():
    assert ep.proxy_rejuv_label(MATCH, 0, 1050) == 1  # inside the fixed window
    assert ep.proxy_rejuv_label(MATCH, 0, 1005) == -1  # window edge: not labelled
    assert ep.proxy_rejuv_label(MATCH, 1, 1050) == 0  # other side claimed nothing
    res = ep._prf([True], [1], "weak")
    assert res["label_source"] == "weak"


def test_unreadable_boxes_abstain_and_report_coverage():
    res = ep._prf([True, None, False, None], [1, 1, 0, 0], "manual")
    assert res["labelled"] == 4 and res["abstained"] == 2 and res["coverage"] == 0.5
    assert res["tp"] == 1 and res["fn"] == 0 and res["fp"] == 0
    assert res["n_pos"] == 1 and res["n_neg"] == 1
    assert res["recall"] == 1.0  # the unreadable positive is not a miss


def test_r3_4_after_the_last_labelled_tile_with_no_end_nothing_is_labelled():
    from dlns_live.tools.eval_portraits import manual_rejuv_label

    match = {"mid_boss": [{"destroyed_time_s": 1560}]}
    assert manual_rejuv_label(match, 109130915, "left", 1692) == 1
    assert manual_rejuv_label(match, 109130915, "left", 1693) == -1
