"""D38: nobody dies before `NO_DEATH_BEFORE_S`, and the API check of that assumption.
Synthetic streams and payloads (label_source = synthetic)."""

import pytest
from helpers import REGISTRY, game, obs

from dlns_live.engine.engine import NO_DEATH_BEFORE_S, Engine
from dlns_live.eval.no_early_death import check


def run(stream):
    engine = Engine("test", REGISTRY, None)
    return engine, [engine.process(o) for o in stream]


def assumptions(engine):
    return [e for e in engine.match.events if e.type == "assumption"]


def test_the_floor_is_the_api_bound():
    # Earliest first death over 548 DLNS matches is 36 s; none at or before 30 s.
    assert NO_DEATH_BEFORE_S == 30


def test_a_game_picked_up_before_the_floor_keeps_its_kill_count():
    engine, ticks = run(game(1000, 25, 40))
    assert engine.match.kills_complete is True
    assert ticks[-1].features["amber_kills"] == 0.0
    (a,) = assumptions(engine)
    assert a.evidence["reason"] == "unread_portrait"
    assert a.evidence["no_death_before_s"] == NO_DEATH_BEFORE_S
    assert a.evidence["label_source"] == "weak"
    assert any(a in t.new_events for t in ticks)  # published, so the store keeps it
    assert ticks[-1].state["sides"]["amber"]["kills_assume_no_death_before_s"] == 30


def test_a_game_picked_up_after_the_floor_does_not():
    engine, ticks = run(game(1000, 31, 40))
    assert engine.match.kills_complete is False
    assert ticks[-1].features["amber_kills"] is None
    assert assumptions(engine) == []
    assert ticks[-1].state["sides"]["amber"]["kills_assume_no_death_before_s"] is None


def test_a_game_picked_up_at_the_start_needs_no_assumption():
    engine, _ = run(game(1000, 3, 40))
    assert engine.match.kills_complete is True
    assert assumptions(engine) == []


def test_a_portrait_dead_at_first_sight_before_the_floor_is_a_misreading():
    # Week 52, 100502891: one portrait read dead (p 0.72) at 0:14 on its first frame.
    stream = [obs(1000 + i, 14 + i, dead={("right", 0)}) for i in range(4)]
    stream += game(1004, 18, 40)
    engine, ticks = run(stream)
    assert engine.match.kills_complete is True
    assert engine.match.kills == {"amber": 0, "sapphire": 0}
    assert len(assumptions(engine)) == 1  # first reason here: picked up after 12 s


def test_dead_at_first_sight_is_the_recorded_reason_when_it_comes_first():
    stream = [obs(1000 + i, 8 + i, dead={("right", 0)}) for i in range(4)] + game(1004, 12, 30)
    engine, _ = run(stream)
    assert engine.match.kills_complete is True
    assert [a.evidence["reason"] for a in assumptions(engine)] == ["dead_at_first_sight"]


def test_a_portrait_dead_at_first_sight_after_the_floor_still_breaks_the_count():
    stream = game(1000, 3, 30) + [obs(1030 + i, 33 + i, dead={("right", 0)}) for i in range(4)]
    # Slot right 0 is unread until then, so its first reading comes after the floor.
    for o in stream[:30]:
        o.player_dead_p["right"][0] = None
    engine, _ = run(stream)
    assert engine.match.kills_complete is False


@pytest.mark.parametrize(("resume_clock", "complete"), [(25, True), (45, False)])
def test_a_coverage_gap_that_ends_before_the_floor_hides_no_death(resume_clock, complete):
    stream = game(1000, 3, 5) + game(1000 + 5 + 15, resume_clock, 10)
    engine, _ = run(stream)
    assert engine.match.kills_complete is complete
    assert bool(assumptions(engine)) is complete


def test_one_assumption_event_per_match():
    stream = [obs(1000 + i, 14 + i, dead={("right", 0)}) for i in range(4)]
    stream += game(1004, 18, 5) + game(1004 + 5 + 15, 26, 10)
    engine, _ = run(stream)
    assert len(assumptions(engine)) == 1


# --- the API check -------------------------------------------------------------------------


def payload(times):
    """Twelve players, six a side, slots 1-12 as in every archived payload; the first one died
    at `times`."""
    players = [
        {"player_slot": k, "account_id": 1000 + k, "team": k % 2, "death_details": []}
        for k in range(1, 13)
    ]
    players[0]["death_details"] = [{"game_time_s": t} for t in times]
    return {"players": players}


def test_check_passes_when_the_api_has_no_early_death():
    r = check(True, payload([36, 300]))
    assert r == {
        "assumed": True,
        "no_death_before_s": 30,
        "api_first_death_s": 36,
        "violated": False,
        "label_source": "api",
    }


def test_check_flags_a_death_at_or_before_the_floor():
    assert check(True, payload([30, 300]))["violated"] is True
    assert check(True, payload([12]))["violated"] is True


def test_check_is_silent_for_matches_that_did_not_assume():
    assert check(False, payload([5]))["violated"] is False


def test_check_refuses_unavailable_death_data():
    p = payload([300])
    del p["players"][3]["death_details"]
    with pytest.raises(ValueError):
        check(True, p)


@pytest.mark.parametrize("players", [[], None, "eleven"])
def test_check_refuses_an_incomplete_roster(players):
    # Codex week-52 r1 #10: `{}` was reported as a held API check.
    p = payload([300])
    p["players"] = p["players"][:11] if players == "eleven" else players
    with pytest.raises(ValueError):
        check(True, p)


def test_the_store_check_stores_nothing_for_an_unusable_payload():
    from dlns_live.eval.no_early_death import check_store

    store = _stored(game(1000, 25, 40))
    (r,) = check_store(store, load=lambda _mid: {})
    assert r["status"] == "unusable"
    n = store.conn.execute("SELECT COUNT(*) FROM evaluation_results").fetchone()[0]
    assert n == 0


def _stored(stream):
    from dlns_live.db.store import Store
    from dlns_live.pipeline import Pipeline
    from dlns_live.vision.layout import DLNS_2026

    p = Pipeline("src", Store(":memory:"), DLNS_2026, None)
    p.engine = Engine("src", REGISTRY)
    for o in stream:
        p._advance(o, persist_obs=True, publish=False)
    return p.store


@pytest.mark.parametrize(("first_death", "status"), [(36, "held"), (20, "violated")])
def test_the_store_check_marks_each_assuming_match(first_death, status):
    from dlns_live.eval.no_early_death import check_store

    store = _stored(game(1000, 25, 40))  # picked up at 0:25: relies on the floor
    loaded = []
    results = check_store(store, load=lambda mid: loaded.append(mid) or payload([first_death]))
    assert loaded == [112691800]
    assert [r["status"] for r in results] == [status]
    row = store.conn.execute(
        "SELECT value, label_source FROM evaluation_results "
        "WHERE eval_id='no_early_death' AND scope='src#112691800' AND metric='violated'"
    ).fetchone()
    assert tuple(row) == (float(status == "violated"), "api")


def test_the_store_check_skips_matches_that_did_not_assume_and_unarchived_ones():
    from dlns_live.eval.no_early_death import check_store

    assert check_store(_stored(game(1000, 3, 40)), load=lambda mid: payload([5])) == []

    def missing(mid):
        raise FileNotFoundError(mid)

    (r,) = check_store(_stored(game(1000, 25, 40)), load=missing)
    assert r["status"] == "not_archived"


# --- Codex week-52 r3 #9: slot, account and death-time types ----------------------------------


@pytest.mark.parametrize("slot", ["2", -5, 0, 13, [], True, None, 2.0])
def test_check_refuses_a_slot_outside_the_integers_1_to_12(slot):
    from dlns_live.eval.no_early_death import check_store

    p = payload([18])
    p["players"][0] = dict(p["players"][2], player_slot=slot, account_id=99)  # same team
    with pytest.raises(ValueError):
        check(True, p)
    (r,) = check_store(_stored(game(1000, 25, 40)), load=lambda _mid: p)
    assert r["status"] == "unusable"


@pytest.mark.parametrize("account", [[], {}, None, True, "1001"])
def test_check_refuses_a_malformed_account_id(account):
    from dlns_live.eval.no_early_death import check_store

    p = payload([18])
    p["players"][4]["account_id"] = account
    with pytest.raises(ValueError):
        check(True, p)
    (r,) = check_store(_stored(game(1000, 25, 40)), load=lambda _mid: p)
    assert r["status"] == "unusable"


def test_check_refuses_a_repeated_account_id():
    p = payload([300])
    p["players"][5]["account_id"] = p["players"][6]["account_id"]
    with pytest.raises(ValueError):
        check(True, p)


@pytest.mark.parametrize("t", [True, False, 18.5, "18", None, [18]])
def test_check_refuses_a_malformed_death_time(t):
    from dlns_live.eval.no_early_death import check_store

    p = payload([300])
    p["players"][3]["death_details"] = [{"game_time_s": t}]
    with pytest.raises(ValueError):
        check(True, p)
    (r,) = check_store(_stored(game(1000, 25, 40)), load=lambda _mid: p)
    assert r["status"] == "unusable"


def test_check_accepts_an_integral_float_death_time():
    r = check(True, payload([18.0, 300]))
    assert r["api_first_death_s"] == 18 and type(r["api_first_death_s"]) is int
    assert r["violated"] is True


# --- Codex late r1 #11: an unreadable archive file is unusable, through the real loader ------


def _corrupt_deflate() -> bytes:
    import gzip

    body = bytearray(gzip.compress(b"{}"))
    body[10] = 0x07  # first DEFLATE block header: invalid block type (Codex late r2 #5)
    return bytes(body)


def _truncated() -> bytes:
    import gzip

    return gzip.compress(b'{"match_info": {}}' * 50)[:-12]


@pytest.mark.parametrize(
    "raw",
    [b"{}", b"[]", b"{not json", b"\x00\x01 not gzip", _corrupt_deflate(), _truncated()],
)
def test_an_unreadable_archive_removes_the_earlier_result(tmp_path, raw):
    import gzip
    import json

    from dlns_live.eval.no_early_death import check_store
    from dlns_live.tools.labels import load_match

    store = _stored(game(1000, 25, 40))
    (match_id,) = store.conn.execute("SELECT match_id FROM matches").fetchone()
    path = tmp_path / f"{match_id}.json.gz"
    path.write_bytes(gzip.compress(json.dumps({"match_info": payload([300])}).encode()))

    def load(mid):
        return load_match(mid, tmp_path)

    (r,) = check_store(store, load=load)
    assert r["status"] == "held"
    raw_file = raw.startswith(b"\x00") or raw.startswith(b"\x1f\x8b")
    path.write_bytes(raw if raw_file else gzip.compress(raw))
    (r,) = check_store(store, load=load)
    assert r["status"] == "unusable"
    assert "unreadable archive" in r["reason"]
    assert store.conn.execute("SELECT COUNT(*) FROM evaluation_results").fetchone()[0] == 0
