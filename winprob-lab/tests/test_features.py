from __future__ import annotations

import datetime
from typing import Any

import pytest
from conftest import archive_payloads

from winprob_lab.features import (
    SIDES,
    normalize,
    snapshot_indices,
    snapshot_rows,
    state_at,
    swap_payload,
    truncate_payload,
)


def test_hand_computed_state(match_payload: dict[str, Any]) -> None:
    match = normalize(match_payload)
    assert snapshot_indices(match) == [0, 1, 2]  # 600 is the end-of-match sample
    s = state_at(match, 1)  # t = 360
    assert s["game_time_s"] == 360.0
    # souls: six players, 1000 * 2 + 10 * slot (+ 400 for amber)
    assert s["amber_souls"] == 6 * 2400 + 10 * (1 + 2 + 3 + 4 + 5 + 6)
    assert s["sapphire_souls"] == 6 * 2000 + 10 * (7 + 8 + 9 + 10 + 11 + 12)
    # gained since the 180 s sample, scaled to 180 s: 6 * 1200 and 6 * 1000
    assert s["amber_souls_180s"] == 7200.0
    assert s["sapphire_souls_180s"] == 6000.0
    assert (s["amber_kills"], s["sapphire_kills"]) == (2.0, 0.0)
    assert s["amber_kills_180s"] == 1.0  # only the death at 350 is inside (180, 360]
    assert (s["amber_alive"], s["sapphire_alive"]) == (6.0, 5.0)  # slot 7 is dead until 380
    assert (s["amber_guardians_lost"], s["sapphire_guardians_lost"]) == (1.0, 2.0)
    assert s["sapphire_walkers_lost"] == 0.0  # falls at 400
    assert (s["amber_mid_boss"], s["sapphire_mid_boss"]) == (1.0, 0.0)  # 345 + 10 <= 360
    assert s["amber_levels"] == 6 * 7.0
    assert s["sapphire_levels"] == 6 * 6.0
    assert s["amber_boss_damage"] == 6 * 100.0
    assert s["sapphire_boss_damage"] == 6 * 50.0
    assert s["amber_health"] == 6 * 800 + 21.0

    late = state_at(match, 2)  # t = 540
    assert (late["sapphire_base_lost"], late["sapphire_barracks_lost"]) == (2.0, 1.0)
    assert (late["sapphire_shrines_lost"], late["sapphire_patron_lost"]) == (1.0, 1.0)
    assert late["sapphire_walkers_lost"] == 1.0
    assert late["sapphire_mid_boss"] == 0.0  # killed at 535, visible only from 545
    assert late["amber_alive"] == 5.0
    assert late["amber_creep_deaths"] == 1.0
    assert late["sapphire_kills"] == 1.0  # v5 counts every death of the other side


def test_bulk_and_match_shapes_agree(
    match_payload: dict[str, Any], bulk_payload: dict[str, Any]
) -> None:
    a, b = snapshot_rows(match_payload), snapshot_rows(bulk_payload)
    start = int(datetime.datetime(2026, 12, 1, tzinfo=datetime.UTC).timestamp())
    assert a[0]["start_time"] == b[0]["start_time"] == start
    assert a == b


def _swapped(state: dict[str, Any]) -> dict[str, Any]:
    out = dict(state)
    for key, value in state.items():
        for side, other in (SIDES, SIDES[::-1]):
            if key.startswith(side + "_"):
                out[other + key[len(side) :]] = value
    return out


def test_side_swap_swaps_every_input(match_payload: dict[str, Any]) -> None:
    rows = snapshot_rows(match_payload)
    mirrored = snapshot_rows(swap_payload(match_payload))
    for row, other in zip(rows, mirrored, strict=True):
        assert other["label"] == 1 - row["label"]
        expected = _swapped(row) | {"label": other["label"]}
        assert other == expected


def _assert_no_leak(payload: dict[str, Any]) -> int:
    match = normalize(payload)
    checked = 0
    for index in snapshot_indices(match):
        t = match.snapshot_times[index]
        cut = normalize(truncate_payload(payload, t))
        assert cut.snapshot_times[index] == t
        assert state_at(cut, index) == state_at(match, index), (match.match_id, t)
        checked += 1
    return checked


def test_no_leak_synthetic(match_payload: dict[str, Any], bulk_payload: dict[str, Any]) -> None:
    assert _assert_no_leak(match_payload) == 3
    assert _assert_no_leak(bulk_payload) == 3


def test_truncation_really_removes_the_future(match_payload: dict[str, Any]) -> None:
    cut = normalize(truncate_payload(match_payload, 360))
    assert cut.winner is None
    assert all(dt <= 360 for _, _, dt in cut.objectives)
    assert all(d.t_s <= 360 for side in cut.deaths for d in side)
    assert [dt for _, dt in cut.mid_boss] == [345]


def test_no_leak_on_the_archive() -> None:
    payloads = archive_payloads(40)
    if not payloads:
        pytest.skip("the Night Shift archive is not on this machine")
    assert sum(_assert_no_leak(p) for p in payloads) > 200
