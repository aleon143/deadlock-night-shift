"""Engine use of the second-iteration readers (contract 6.3), label_source = synthetic."""

from helpers import REGISTRY, game, obs

from dlns_live.engine.engine import Engine
from dlns_live.vision.hud import FieldObs


def run(stream, corrections=None):
    engine = Engine("test", REGISTRY, corrections)
    return engine, [engine.process(o) for o in stream]


def portraits(hero=None, respawn=None, rejuv=None):
    def one(i):
        return {
            "hero_id": None if hero is None else hero + i,
            "hero_conf": 1.0,
            "respawn_s": respawn,
            "respawn_conf": 1.0,
            "rejuv": rejuv,
            "rejuv_conf": 1.0,
        }

    return [one(i) for i in range(6)]


def test_dead_time_sums_the_countdowns_of_dead_players_only():
    stream = game(1000, 0, 10) + game(1010, 10, 10, dead={("left", 2)})
    for o in stream[10:]:
        o.portraits = {"left": portraits(respawn=20), "right": portraits()}
    _, ticks = run(stream)
    f = ticks[-1].features
    assert f["amber_dead_s"] == 20.0 and f["sapphire_dead_s"] == 0.0


def test_dead_time_unknown_when_a_dead_players_countdown_was_not_read():
    stream = game(1000, 0, 10) + game(1010, 10, 10, dead={("left", 2)})
    _, ticks = run(stream)
    assert ticks[-1].features["amber_dead_s"] is None
    assert ticks[-1].features["sapphire_dead_s"] == 0.0


def test_rejuvenator_glow_needs_three_frames_and_is_per_side():
    stream = game(1000, 0, 10)
    for o in stream[5:]:
        o.portraits = {"left": portraits(rejuv=True), "right": portraits(rejuv=False)}
    _, ticks = run(stream)
    assert ticks[6].features["amber_rejuv_active"] is None
    assert ticks[-1].features["amber_rejuv_active"] == 1.0
    assert ticks[-1].features["sapphire_rejuv_active"] == 0.0


def test_mid_boss_from_feed_and_banner_counted_once_per_claim():
    stream = game(1000, 0, 400)
    for o in stream:
        o.killfeed = []
    line = kill_line("sapphire")
    for o in stream[200:206]:
        o.killfeed = [line]
    for o in stream[210 : 210 + 6]:
        o.banner = {"kind": "rejuvenator", "faction": "sapphire", "confidence": 0.9}
    engine, ticks = run(stream)
    assert [e.side for e in engine.match.events if e.type == "mid_boss"] == ["sapphire"]
    f = ticks[-1].features
    assert f["sapphire_mid_boss"] == 1.0 and f["amber_mid_boss"] == 0.0
    assert ticks[150].features["sapphire_mid_boss"] == 0.0


def test_mid_boss_count_unknown_when_the_feed_was_not_watched_from_early_on():
    stream = game(1000, 0, 400)
    for o in stream[350:]:
        o.killfeed = []
    _, ticks = run(stream)
    assert ticks[-1].features["amber_mid_boss"] is None


def test_mid_boss_count_unknown_after_a_feed_gap():
    stream = game(1000, 0, 100)
    for o in stream[:40] + stream[60:]:
        o.killfeed = []
    _, ticks = run(stream)
    assert ticks[-1].features["amber_mid_boss"] is None


DRAFT = {
    "picks": {"amber": [1, 2, 3, 4, 5, 6], "sapphire": [7, 8, 9, 10, 11, 12]},
    "bans": {"amber": [20, 21], "sapphire": [22, 23]},
    "confidence": 0.9,
}


def pre_game(v, draft=DRAFT):
    o = obs(v, None, in_game=False)
    o.draft = draft
    return o


def test_context_draft_shown_before_the_game_comes_first():
    stream = game(1000, 0, 20)
    for o in stream:
        o.portraits = {"left": portraits(hero=30), "right": portraits(hero=40)}
    engine, _ = run([pre_game(990)] + stream)
    ctx = engine.context()
    assert ctx["amber_heroes"] == [1, 2, 3, 4, 5, 6] and ctx["amber_bans"] == [20, 21]
    assert ctx["amber_team"] and ctx["sapphire_team"] and ctx["amber_team"] != ctx["sapphire_team"]


def test_r1_3_an_incomplete_or_unsure_draft_is_not_used_and_portraits_stand_in():
    bad = {**DRAFT, "picks": {"amber": [1, 2, 3, 4, 5, 6], "sapphire": [7, 8, 9, 10, 11, None]}}
    unsure = {**DRAFT, "confidence": 0.01}
    for draft in (bad, unsure):
        stream = game(1000, 0, 20)
        for o in stream:
            o.portraits = {"left": portraits(hero=30), "right": portraits(hero=40)}
        engine, _ = run([pre_game(990, draft)] + stream)
        assert engine.context()["amber_heroes"] == [30, 31, 32, 33, 34, 35]
        assert "amber_bans" not in engine.context()


def test_r1_3_a_draft_is_used_for_one_game_only():
    first = game(1000, 0, 30)
    second = game(1100, 0, 30, match_id=112714806, left="sapphire")
    engine, _ = run([pre_game(990)] + first + second)
    assert engine.match.match_id == 112714806
    assert "amber_heroes" not in engine.context()


def test_r1_3_a_draft_read_during_the_game_is_ignored():
    stream = game(1000, 0, 20)
    stream[5].draft = DRAFT
    engine, _ = run(stream)
    assert "amber_heroes" not in engine.context()


def kill_line(faction):
    return {"kind": "mid_boss", "detail": "killed", "killer_faction": faction, "confidence": 0.85}


def claim_line(faction):
    return {
        "kind": "mid_boss",
        "detail": "rejuv_claimed",
        "killer_faction": faction,
        "confidence": 0.85,
    }


def feed_stream(n=400):
    stream = game(1000, 0, n)
    for o in stream:
        o.killfeed = []
    return stream


def test_r1_2_a_stolen_rejuvenator_is_credited_to_the_claimant():
    # Match 112691800: killed by sapphire at 974, claimed by amber.
    stream = feed_stream(1100)
    for i in range(974, 980):
        stream[i].killfeed = [kill_line("sapphire")]
    for i in range(984, 992):
        stream[i].killfeed = [claim_line("amber"), claim_line("amber")]
    engine, ticks = run(stream)
    assert [e.side for e in engine.match.events if e.type == "mid_boss"] == ["amber"]
    assert ticks[-1].features["amber_mid_boss"] == 1.0
    assert ticks[-1].features["sapphire_mid_boss"] == 0.0
    assert ticks[980].features["amber_mid_boss"] is None  # killed, claimant not yet known


def test_r1_2_a_kill_with_no_claimant_evidence_leaves_the_count_unknown():
    stream = feed_stream()
    for i in range(200, 206):
        stream[i].killfeed = [kill_line("sapphire")]
    _, ticks = run(stream)
    assert ticks[-1].features["sapphire_mid_boss"] is None


def test_a_kill_line_on_one_frame_only_is_ignored():
    stream = feed_stream()
    stream[200].killfeed = [kill_line("sapphire")]
    _, ticks = run(stream)
    assert ticks[-1].features["sapphire_mid_boss"] == 0.0


def test_feed_claim_lines_are_decided_by_majority():
    stream = feed_stream()
    for i in range(200, 208):
        stream[i].killfeed = [claim_line("amber"), claim_line("amber")]
    stream[203].killfeed = [claim_line("sapphire")]
    engine, ticks = run(stream)
    assert [e.side for e in engine.match.events if e.type == "mid_boss"] == ["amber"]
    assert ticks[-1].features["amber_mid_boss"] == 1.0


def test_r1_2_two_claimants_for_one_rejuvenator_leave_the_count_unknown():
    stream = feed_stream()
    for o in stream[200:206]:
        o.banner = {"kind": "rejuvenator", "faction": "amber", "confidence": 0.9}
    for o in stream[206:212]:
        o.banner = {"kind": "rejuvenator", "faction": "sapphire", "confidence": 0.9}
    _, ticks = run(stream)
    assert ticks[-1].features["amber_mid_boss"] is None


def test_r1_4_banners_alone_are_not_feed_coverage():
    stream = game(1000, 0, 100)
    stream[50].banner = {"kind": "walker", "faction": "amber", "confidence": 0.9}
    _, ticks = run(stream)
    assert ticks[-1].features["amber_mid_boss"] is None


def test_r1_4_a_claim_with_unreadable_faction_leaves_the_count_unknown():
    stream = feed_stream()
    for o in stream[200 : 200 + 6]:
        o.banner = {"kind": "rejuvenator", "faction": None, "confidence": 0.9}
    _, ticks = run(stream)
    assert ticks[-1].features["amber_mid_boss"] is None


def test_r1_5_a_side_flip_keeps_an_earlier_feed_gap():
    stream = game(1000, 0, 280)
    for o in stream[:180] + stream[240:]:
        o.killfeed = []
    flipped = game(1280, 280, 60, left="sapphire")
    for o in flipped:
        o.killfeed = []
    _, ticks = run(stream + flipped)
    assert ticks[-1].features is None or ticks[-1].features["amber_mid_boss"] is None


def test_r1_6_a_claim_is_not_known_at_an_earlier_game_time():
    stream = feed_stream(400)
    for o in stream[300 : 300 + 6]:
        o.banner = {"kind": "rejuvenator", "faction": "amber", "confidence": 0.9}
    back = obs(1400, 299)
    back.killfeed = []
    _, ticks = run(stream + [back])
    assert ticks[-2].features["amber_mid_boss"] == 1.0
    assert ticks[-1].features is None or ticks[-1].features["amber_mid_boss"] in (0.0, None)


def test_r1_9_a_voided_claim_is_not_counted():
    stream = feed_stream()
    for o in stream[200 : 200 + 6]:
        o.banner = {"kind": "rejuvenator", "faction": "sapphire", "confidence": 0.9}
    engine, _ = run(stream)
    event = next(e for e in engine.match.events if e.type == "mid_boss")
    void = [{"kind": "void_event", "payload": {"event_id": event.event_id}}]
    _, ticks = run(feed_stream_with_claim(), corrections=void)
    assert ticks[-1].features["sapphire_mid_boss"] == 0.0


def feed_stream_with_claim():
    stream = feed_stream()
    for o in stream[200 : 200 + 6]:
        o.banner = {"kind": "rejuvenator", "faction": "sapphire", "confidence": 0.9}
    return stream


def test_r1_7_one_misread_box_gives_no_soul_distribution():
    stream = game(1000, 0, 20, souls=(3600, 12000))
    for o in stream:
        o.player_souls["left"] = [FieldObs(v, "", 1.0) for v in (600, 600, 600, 600, 600, 9000)]
    _, ticks = run(stream)
    assert ticks[-1].features["amber_souls_top_share"] is None


def test_r1_8_after_a_glow_gap_the_old_state_does_not_return():
    stream = game(1000, 0, 70)
    for o in stream[:10]:
        o.portraits = {"left": portraits(rejuv=True), "right": portraits(rejuv=False)}
    for o in stream[44:]:
        o.portraits = {"left": portraits(rejuv=False), "right": portraits(rejuv=False)}
    _, ticks = run(stream)
    seq = [t.features["amber_rejuv_active"] for t in ticks[44:50]]
    assert 1.0 not in seq and seq[-1] == 0.0


def test_r1_10_disputed_teams_are_not_given_to_the_model():
    stream = game(1000, 0, 30, names=("MELEE CREEPS", "NEW LEGACY"))
    engine, _ = run(stream)
    assert engine.match.side_status == "conflict"
    ctx = engine.context()
    assert "amber_team" not in ctx and "sapphire_team" not in ctx


def test_r1_11_after_a_gap_dead_time_and_alive_wait_for_fresh_portrait_readings():
    stream = game(1000, 0, 30) + game(1050, 50, 10, dead={("left", 2)})
    _, ticks = run(stream)
    after = [t.features for t in ticks[30:32]]
    assert all(f is None or (f["amber_alive"] is None and f["amber_dead_s"] is None) for f in after)
    assert ticks[32].features["amber_alive"] == 5.0  # third reading: confirmed


class _Spy:
    def __init__(self):
        self.contexts = []

    def predict(self, features, context=None, max_tier=None):
        self.contexts.append(context)
        return None


class _Eng:
    def context(self):
        return {"amber_team": "a", "sapphire_team": "b"}


class _M:
    def __init__(self, match_id):
        self.match_id = match_id


def _pipeline(**kw):
    from dlns_live.db.store import Store
    from dlns_live.pipeline import Pipeline
    from dlns_live.vision.layout import DLNS_2026

    p = Pipeline("src", Store(":memory:"), DLNS_2026, None, model=_Spy(), **kw)
    p.engine = _Eng()
    return p


def test_r1_1_a_recording_uses_its_archived_start_time(monkeypatch):
    from dlns_live import pipeline as pl

    monkeypatch.setattr(pl, "_archived_start", lambda mid: 1_791_422_303 if mid == 7 else None)
    p = _pipeline()
    p._predict({}, _M(7))
    assert p.model.contexts[-1]["match_start_utc"] == 1_791_422_303


def test_r1_1_an_unidentified_recording_gets_no_team_rating(monkeypatch):
    from dlns_live import pipeline as pl

    monkeypatch.setattr(pl, "_archived_start", lambda mid: None)
    p = _pipeline()
    p._predict({}, _M(None))
    ctx = p.model.contexts[-1]
    assert "match_start_utc" not in ctx and "amber_team" not in ctx


def test_r1_1_a_live_capture_keeps_its_first_cutoff(monkeypatch):
    from dlns_live import pipeline as pl

    monkeypatch.setattr(pl, "_archived_start", lambda mid: None)
    p = _pipeline(live_capture=True)
    m = _M(None)
    p._predict({}, m)
    first = p.model.contexts[-1]["match_start_utc"]
    monkeypatch.setattr(pl.time, "time", lambda: first + 600)
    p._predict({}, m)
    assert p.model.contexts[-1]["match_start_utc"] == first and "amber_team" in p.model.contexts[-1]


def credits(on_left):
    return {"left": portraits(rejuv=on_left), "right": portraits(rejuv=False)}


def test_credit_icons_appearing_are_a_claim_and_watching_them_is_coverage():
    stream = game(1000, 0, 400)
    for i, o in enumerate(stream):
        o.portraits = credits(200 <= i < 380)
    engine, ticks = run(stream)
    assert [e.side for e in engine.match.events if e.type == "mid_boss"] == ["amber"]
    assert ticks[150].features["amber_mid_boss"] == 0.0  # no feed, but icons were watched
    assert ticks[-1].features["amber_mid_boss"] == 1.0


def test_credit_icons_flickering_are_one_claim():
    stream = game(1000, 0, 400)
    for i, o in enumerate(stream):
        o.portraits = credits(200 <= i < 380 and not 250 <= i < 260)
    engine, _ = run(stream)
    assert len([e for e in engine.match.events if e.type == "mid_boss"]) == 1


def test_a_short_countdown_while_holding_a_credit_is_a_revive_not_a_kill():
    stream = game(1000, 0, 30) + game(1030, 30, 10, dead={("left", 2)})
    for o in stream:
        o.portraits = {"left": portraits(respawn=3, rejuv=True), "right": portraits(rejuv=False)}
    engine, ticks = run(stream)
    death = next(e for e in engine.match.events if e.type == "death")
    assert death.evidence["rejuvenator_revive"] and death.status == "uncertain"
    assert engine.match.kills == {"amber": 0, "sapphire": 0}
    assert ticks[-1].features["sapphire_kills_180s"] == 0.0


def test_a_long_countdown_is_a_death_even_with_a_credit():
    stream = game(1000, 0, 30) + game(1030, 30, 10, dead={("left", 2)})
    for o in stream:
        o.portraits = {"left": portraits(respawn=25, rejuv=True), "right": portraits(rejuv=False)}
    engine, _ = run(stream)
    assert engine.match.kills["sapphire"] == 1


def test_a_frame_with_the_replay_banner_does_not_touch_the_live_game():
    # A highlight whose clock would pass the clock rules (scene reader, banner score >= 0.6).
    stream = game(1000, 0, 120)
    highlight = obs(1120, 121, souls=(99000, 1000))
    highlight.scene = {"label": "replay", "confidence": 0.99}
    engine, ticks = run([*stream, highlight, *game(1121, 121, 5)])
    assert ticks[120].phase == "replay"
    assert engine.souls["amber"].value < 99000


def test_the_draft_hook_reads_at_most_every_few_seconds(monkeypatch):
    import dlns_live.vision.draft as draft_mod
    from dlns_live.vision import extra_readers

    calls = []
    monkeypatch.setattr(draft_mod, "default_matcher", lambda: "matcher")
    monkeypatch.setattr(draft_mod, "read_draft", lambda img, lay, matcher: calls.append(matcher))
    hook = extra_readers._draft()
    for v in range(12):
        hook(None, None, obs(v, None, in_game=False))
    assert calls == ["matcher"] * 3  # at 0, 5 and 10 s
