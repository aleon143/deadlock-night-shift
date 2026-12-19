"""Scoring rules of `tools.eval_killfeed` (review extras-r2 #9, #13, #18). Synthetic events:
these test the evaluator's bookkeeping, not the reader's accuracy."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from dlns_live.ml.features import _OBJECTIVE_KIND_BY_ID
from dlns_live.tools import eval_killfeed as ek


def ev(t, victim="sapphire", killer="amber", hero=None, detail="kill"):
    return SimpleNamespace(
        first_seen=t, victim_faction=victim, killer_faction=killer, victim_hero_id=hero,
        killer_hero_id=None, detail=detail,
    )  # fmt: skip


def death(t, hero, victim="sapphire", killer="amber"):
    return {"t": t, "victim_faction": victim, "victim_hero": hero, "killer_faction": killer,
            "killer_hero": 1}  # fmt: skip


def test_objective_8_is_a_walker_like_the_training_extractor():
    assert ek.objective_class(8) == -2
    for oid, kind in _OBJECTIVE_KIND_BY_ID.items():
        want = {"guardian": -1, "walker": -2}.get(kind, -3)
        assert ek.objective_class(oid) == want, oid
    assert ek.objective_class(99) == -3


def test_kill_pairing_never_depends_on_the_hero_read():
    # Two same-side deaths 1 s apart; the hero reads would swap the pairing if they counted.
    deaths = [death(100, hero=7), death(101, hero=9)]
    blind = ek.match_kills([ev(101.0), ev(102.0)], deaths)
    for heroes in ((9, 7), (7, 9), (None, None)):
        events = [ev(101.0, hero=heroes[0]), ev(102.0, hero=heroes[1])]
        assert ek.match_kills(events, deaths) == blind


def test_crowded_windows_are_ambiguous_and_lone_kills_are_not():
    deaths = [death(100, 7), death(101, 9), death(300, 4), death(301, 5, victim="amber")]
    events = [ev(101.0), ev(102.0), ev(301.0), ev(302.0, victim="amber", killer="sapphire")]
    pairs = ek.match_kills(events, deaths)
    amb = ek.ambiguous_pairs(events, deaths, pairs)
    by_death = {j: k for k, (_, j) in enumerate(pairs)}
    assert by_death[0] in amb and by_death[1] in amb  # same side, inside one window
    assert by_death[2] not in amb and by_death[3] not in amb  # other side does not crowd


def test_time_only_pairing_is_available_for_side_sensitivity():
    deaths = [death(100, 7, victim="amber", killer="sapphire")]
    events = [ev(101.0, victim="sapphire", killer="amber")]
    assert ek.match_kills(events, deaths, sides=False) == [(0, 0)]


def test_objective_matching_is_one_to_one_and_type_compatible():
    objectives = [
        {"t": 1436, "owner": "sapphire", "cls": -1},
        {"t": 1439, "owner": "sapphire", "cls": -1},
        {"t": 1758, "owner": "sapphire", "cls": -3},  # core
    ]
    lines = [ev(1439.0, detail="guardian"), ev(1763.5, detail="walker")]
    pairs = ek.match_objectives(lines, objectives)
    assert pairs == [(0, 1)]  # one line, one destruction; the walker line is no core


def test_index_fingerprint_from_index_or_verified_sidecar(tmp_path):
    (tmp_path / "index.json").write_text(json.dumps({"box": [0, 0, 1, 1], "frames": []}))
    assert ek.index_fingerprint(tmp_path) is None
    (tmp_path / ek.SOURCE_SIDECAR).write_text(json.dumps({"fingerprint": "side"}))
    assert ek.index_fingerprint(tmp_path) == "side"
    (tmp_path / "index.json").write_text(
        json.dumps({"box": [0, 0, 1, 1], "source_fingerprint": "own", "frames": []})
    )
    assert ek.index_fingerprint(tmp_path) == "own"


def test_expected_frames_follow_the_dump_sampling():
    al = ek.Alignment({10.0: 1, 11.0: 2, 12.0: 3, 20.0: 9})
    frames = ek.expected_frames(al)
    assert frames[:5] == [(10.0, 1), (10.5, 1.5), (11.0, 2), (11.5, 2.5), (12.0, 3)]
    assert (12.5, 3.5) not in frames  # the clock does not run across 12 -> 13
    assert frames[-1] == (20.0, 9)


@pytest.mark.parametrize("oid", [5, 6, 7, 8])
def test_every_walker_id_labels_walker_icons(oid):
    assert ek.objective_class(oid) == ek.OBJECTIVE_DETAIL_CLASS["walker"]
