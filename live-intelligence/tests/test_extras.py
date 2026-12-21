"""Engine use of the second-iteration readers (contract 6.3), label_source = synthetic."""

import pytest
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
    stream = game(1000, 30, 10) + game(1010, 40, 10, dead={("left", 2)})
    for o in stream[10:]:
        o.portraits = {"left": portraits(respawn=20), "right": portraits()}
    _, ticks = run(stream)
    f = ticks[-1].features
    assert f["amber_dead_s"] == 20.0 and f["sapphire_dead_s"] == 0.0


def test_dead_time_unknown_when_a_dead_players_countdown_was_not_read():
    stream = game(1000, 30, 10) + game(1010, 40, 10, dead={("left", 2)})
    _, ticks = run(stream)
    assert ticks[-1].features["amber_dead_s"] is None
    assert ticks[-1].features["sapphire_dead_s"] == 0.0


def countdown_stream(values):
    """Left (amber) slot 2 shows `values` as its countdown from game time 300, one a second,
    while the portrait classifier calls it alive throughout; nobody else is dead."""
    stream = game(1000, 0, 300) + game(1300, 300, len(values) + 10)
    for o, value in zip(stream[300:], values, strict=False):
        left = portraits()
        left[2]["respawn_s"] = value
        o.portraits = {"left": left, "right": portraits()}
    return stream


def test_a_countdown_ticking_with_the_clock_is_a_death():
    engine, _ = run(countdown_stream([20, 19, 18, 17, 16, 15]))
    assert engine.match.kills["sapphire"] == 1


def test_a_countdown_with_gaps_in_its_readings_is_a_death():
    engine, _ = run(countdown_stream([30, None, 28, 27, None, 25, 24]))
    assert engine.match.kills["sapphire"] == 1


@pytest.mark.parametrize(
    "values",
    [
        [5, 5, 5, 5, 5],  # a still number is a shape, not a timer
        [20, 12, 30, 7, 25],  # numbers that do not follow the clock
        [20],  # one reading
    ],
)
def test_numbers_that_do_not_tick_are_not_a_death(values):
    engine, _ = run(countdown_stream(values))
    assert engine.match.kills["sapphire"] == 0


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


def capture_line(faction, slot=0):
    """A compact-feed capture line (D46) in line slot `slot` from the top."""
    top = 204 + 40 * slot
    return {
        "kind": "mid_boss",
        "detail": "rejuv_claimed",
        "killer_faction": faction,
        "confidence": 0.85,
        "box": (70, top, 380, top + 32),
        "fingerprint": (
            "mid_boss",
            "rejuv_claimed",
            faction,
            None,
            None,
            None,
            40,
            None,
            "compact",
        ),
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
    def __init__(self, match_id, match_key="src#new"):
        self.match_id = match_id
        self.match_key = match_key


def _pipeline(store=None, **kw):
    from dlns_live.db.store import Store
    from dlns_live.pipeline import Pipeline
    from dlns_live.vision.layout import DLNS_2026

    p = Pipeline("src", store or Store(":memory:"), DLNS_2026, None, model=_Spy(), **kw)
    p.engine = _Eng()
    return p


def _archive(tmp_path, monkeypatch, match_id, start_time):
    """A real-shaped archived payload, read through the real `load_match`."""
    import gzip
    import json

    from dlns_live.tools import labels

    with gzip.open(tmp_path / f"{match_id}.json.gz", "wt") as fh:
        json.dump({"match_info": {"match_id": match_id, "start_time": start_time}}, fh)
    monkeypatch.setattr(labels, "dashboard_archive_dir", lambda: tmp_path)


def test_r1_1_a_recording_uses_its_archived_start_time(tmp_path, monkeypatch):
    _archive(tmp_path, monkeypatch, 112691800, 1_791_422_303)
    p = _pipeline()
    p._predict({}, _M(112691800), 600)
    assert p.model.contexts[-1]["match_start_utc"] == 1_791_422_303


def test_r1_1_the_archived_start_also_parses_from_text(tmp_path, monkeypatch):
    _archive(tmp_path, monkeypatch, 5, "2026-10-04 18:38:23")
    p = _pipeline()
    p._predict({}, _M(5), 600)
    assert p.model.contexts[-1]["match_start_utc"] == 1_791_139_103


def test_r1_1_an_unidentified_recording_gets_no_team_rating(tmp_path, monkeypatch):
    _archive(tmp_path, monkeypatch, 5, 1_791_422_303)
    p = _pipeline()
    p._predict({}, _M(None), 600)
    ctx = p.model.contexts[-1]
    assert "match_start_utc" not in ctx and "amber_team" not in ctx


def test_r2_1_a_live_capture_uses_the_kickoff_not_the_wall_time(monkeypatch):
    from dlns_live import pipeline as pl

    monkeypatch.setattr(pl.time, "time", lambda: 2_000_000_000)
    p = _pipeline(live_capture=True)
    m = _M(999999999)  # identified, not archived
    p._predict({}, m, 360)  # first prediction six minutes into the game
    assert p.model.contexts[-1]["match_start_utc"] == 2_000_000_000 - 360
    monkeypatch.setattr(pl.time, "time", lambda: 2_000_000_900)
    p._predict({}, m, 1260)
    assert p.model.contexts[-1]["match_start_utc"] == 2_000_000_000 - 360


def test_r2_1_a_rebuild_reuses_the_stored_kickoff_and_never_takes_a_new_one(monkeypatch):
    from dlns_live import pipeline as pl
    from dlns_live.db.store import Store

    store = Store(":memory:")
    monkeypatch.setattr(pl.time, "time", lambda: 2_000_000_000)
    p = _pipeline(store, live_capture=True)
    p._predict({}, _M(999999999), 60)
    monkeypatch.setattr(pl.time, "time", lambda: 2_100_000_000)  # rebuilt much later
    q = _pipeline(store, live_capture=True)
    q._rebuilding = True
    q._predict({}, _M(999999999), 60)
    assert q.model.contexts[-1]["match_start_utc"] == 2_000_000_000 - 60
    q._predict({}, _M(999999998), 60)  # a match never predicted live
    assert "amber_team" not in q.model.contexts[-1]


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
    stream = game(1000, 10, 30) + game(1030, 40, 10, dead={("left", 2)})
    for o in stream:
        o.portraits = {"left": portraits(respawn=3, rejuv=True), "right": portraits(rejuv=False)}
    engine, ticks = run(stream)
    death = next(e for e in engine.match.events if e.type == "death")
    assert death.evidence["rejuvenator_revive"] and death.status == "uncertain"
    assert engine.match.kills == {"amber": 0, "sapphire": 0}
    assert ticks[-1].features["sapphire_kills_180s"] == 0.0


def test_a_long_countdown_is_a_death_even_with_a_credit():
    stream = game(1000, 10, 30) + game(1030, 40, 10, dead={("left", 2)})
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


# --- Codex extras round 2 -----------------------------------------------------------------


def test_r2_4_a_highlight_of_another_game_cannot_replace_the_live_match():
    live = game(1000, 0, 40)
    highlight = game(1040, 500, 25, match_id=112714806)
    for o in highlight:
        o.scene = {"label": "replay", "confidence": 0.99}
    back = game(1065, 65, 20)
    engine, ticks = run(live + highlight + back)
    assert engine.match.match_id == 112691800
    assert 112691800 not in engine.finished_ids
    assert ticks[-1].phase == "in_game" and ticks[-1].clock.game_time_s == 84


def test_r2_4_a_draft_shown_in_a_replay_is_not_kept_for_the_next_game():
    shown = pre_game(990)
    shown.scene = {"label": "replay", "confidence": 0.99}
    engine, _ = run([shown] + game(1000, 0, 20))
    assert "amber_bans" not in engine.context()


def test_r2_5_the_last_credit_spent_on_the_revive_still_makes_it_a_revive():
    # 112691800 at 1012-1015: icons at 1012, then a 3-2-1 countdown with the icons gone.
    stream = game(1000, 0, 30) + game(1030, 30, 3, dead={("left", 2)})
    for i, o in enumerate(stream):
        on = i < 30
        o.portraits = {
            "left": portraits(respawn=None if on else 3 - (i - 30), rejuv=on),
            "right": portraits(rejuv=False),
        }
    engine, ticks = run(stream)
    deaths = [e for e in engine.match.events if e.type == "death"]
    assert deaths and all(e.evidence["rejuvenator_revive"] for e in deaths)
    assert engine.match.kills["sapphire"] == 0


def test_r2_6_a_revive_is_published_as_a_revive_not_a_kill():
    stream = game(1000, 10, 30) + game(1030, 40, 10, dead={("left", 2)})
    for o in stream:
        o.portraits = {"left": portraits(respawn=3, rejuv=True), "right": portraits(rejuv=False)}
    _, ticks = run(stream)
    shown = ticks[-1].state["recent_events"]
    assert shown and all(e["type"] == "revive" for e in shown)
    assert shown[0]["side"] == "amber" and shown[0]["victim_side"] is None


def test_r2_7_one_credit_box_watched_is_not_a_complete_count():
    stream = game(1000, 0, 640)
    for o in stream:
        o.portraits = {"left": portraits(rejuv=False), "right": [None] * 6}
    _, ticks = run(stream)
    f = ticks[630].features
    assert f["amber_mid_boss"] is None and f["sapphire_mid_boss"] is None


def test_r2_7_credits_on_after_a_gap_with_no_claim_on_record_leave_the_count_unknown():
    stream = game(1000, 0, 625)
    for i, o in enumerate(stream):
        if i < 600:
            o.portraits = credits(False)
        elif i >= 616:
            o.portraits = credits(True)
    _, ticks = run(stream)
    f = ticks[-1].features
    assert f["amber_rejuv_active"] == 1.0
    assert f["amber_mid_boss"] is None


def test_r2_8_a_pending_glow_run_does_not_cross_a_clock_step_back():
    stream = game(1000, 0, 600)
    for o in stream:
        o.portraits = credits(False)
    tail = [obs(1600, 600), obs(1601, 601), obs(1602, 600)]
    for o in tail:
        o.portraits = credits(True)
    engine, _ = run(stream + tail)
    assert not [e for e in engine.match.events if e.type == "mid_boss"]


def test_r2_8_a_pending_glow_run_does_not_cross_a_gap():
    stream = game(1000, 0, 600) + [obs(1600, 600), obs(1601, 601), obs(1630, 630)]
    for o in stream[600:]:
        o.portraits = credits(True)
    _, ticks = run(stream)
    f = ticks[-1].features
    assert f is None or f["amber_rejuv_active"] is None


def test_r2_10_both_sides_claiming_on_one_frame_commits_no_claim():
    stream = game(1000, 0, 640)
    for i, o in enumerate(stream):
        on = i >= 600
        o.portraits = {"left": portraits(rejuv=on), "right": portraits(rejuv=on)}
    engine, ticks = run(stream)
    assert not [e for e in engine.match.events if e.type == "mid_boss"]
    assert ticks[-1].features["amber_mid_boss"] is None


def test_r2_11_a_claim_is_timed_by_its_own_side_and_the_count_waits_for_the_vote():
    stream = feed_stream(700)
    stream[600].killfeed = [claim_line("sapphire")]
    for o in stream[609:617]:
        o.killfeed = [claim_line("amber")]
    engine, ticks = run(stream)
    claim = next(e for e in engine.match.events if e.type == "mid_boss")
    assert claim.side == "amber" and claim.game_time_s == 609
    assert ticks[605].features["amber_mid_boss"] is None  # votes still being counted


def test_r2_12_the_same_portrait_heroes_on_both_sides_are_not_given():
    stream = game(1000, 0, 20)
    for o in stream:
        o.portraits = {"left": portraits(hero=1), "right": portraits(hero=1)}
    engine, _ = run(stream)
    ctx = engine.context()
    assert "amber_heroes" not in ctx and "sapphire_heroes" not in ctx


def test_r2_17_after_a_gap_disagreeing_readings_do_not_restate_alive():
    stream = game(1000, 0, 30)
    stream += [
        obs(1050, 50, dead={("left", 2)}),
        obs(1051, 51),
        obs(1052, 52, dead={("left", 2)}),
    ]
    _, ticks = run(stream)
    f = ticks[-1].features
    assert f is None or (f["amber_alive"] is None and f["amber_dead_s"] is None)


def test_r2_19_one_second_clock_jitter_keeps_counted_claims():
    stream = feed_stream(400)
    for o in stream[300:306]:
        o.banner = {"kind": "rejuvenator", "faction": "amber", "confidence": 0.9}
    jitter = obs(1400, 398)  # one second behind the last accepted frame (399)
    jitter.killfeed = []
    _, ticks = run(stream + [jitter])
    assert ticks[-2].features["amber_mid_boss"] == 1.0
    f = ticks[-1].features
    assert f is None or f["amber_mid_boss"] == 1.0


def test_r2_19_player_boxes_are_taken_at_the_middle_of_their_display_step():
    # 12k shows 12000-12999, 4.8k shows 4800-4899, 600 is exact.
    stream = game(1000, 0, 20, souls=(19000, 12000))
    boxes = (12000, 4800, 600, 600, 600, 600)
    for o in stream:
        o.player_souls["left"] = [FieldObs(v, "", 1.0) for v in boxes]
    _, ticks = run(stream)
    f = ticks[-1].features
    assert f["amber_souls_top_share"] == round(12500 / 19750, 4)


# --- Codex extras round 3 -----------------------------------------------------------------


def test_r3_1_clock_jitter_keeps_the_claim_votes_already_seen():
    stream = feed_stream(608)
    for o in stream[600:608]:
        o.killfeed = [claim_line("amber")]
    back = game(1608, 606, 30)  # accepted one second behind, then empty feed
    for o in back:
        o.killfeed = []
    engine, ticks = run(stream + back)
    assert [e.side for e in engine.match.events if e.type == "mid_boss"] == ["amber"]
    assert ticks[-1].features["amber_mid_boss"] == 1.0


def test_r3_2_one_unconfirmed_credit_reading_does_not_make_a_death_a_revive():
    stream = game(1000, 0, 600) + game(1600, 600, 6, dead={("left", 2)})
    for i, o in enumerate(stream):
        o.portraits = credits(i == 596)
    for o, cd in zip(stream[600:], (25, 3, 23, 22, 21, 20), strict=True):
        left = portraits(rejuv=False)
        left[2]["respawn_s"] = cd  # only the dead portrait shows a countdown
        o.portraits = {"left": left, "right": portraits(rejuv=False)}
    engine, _ = run(stream)
    assert engine.match.kills["sapphire"] == 1


def test_r3_r2_10_staggered_credits_on_both_sides_commit_no_claim():
    stream = game(1000, 0, 640)
    for i, o in enumerate(stream):
        o.portraits = {"left": portraits(rejuv=i >= 600), "right": portraits(rejuv=i >= 603)}
    engine, ticks = run(stream)
    assert not [e for e in engine.match.events if e.type == "mid_boss"]
    assert ticks[-1].features["amber_mid_boss"] is None


def test_r3_r2_7_credits_back_with_no_claim_override_the_feed():
    stream = feed_stream(625)
    for i, o in enumerate(stream):
        if i < 600:
            o.portraits = credits(False)
        elif i >= 616:
            o.portraits = credits(True)
    _, ticks = run(stream)
    assert ticks[-1].features["amber_mid_boss"] is None


def test_r3_3_a_provisional_live_match_gets_no_rating_until_its_id_is_read(monkeypatch):
    from dlns_live import pipeline as pl

    monkeypatch.setattr(pl.time, "time", lambda: 2_000_000_000)
    p = _pipeline(live_capture=True)
    p._predict({}, _M(None, match_key="src#u1"), 60)
    assert "amber_team" not in p.model.contexts[-1]
    rows = p.store.conn.execute("SELECT key FROM meta WHERE key LIKE 'kickoff%'").fetchall()
    assert rows == []


def test_r3_3_through_the_real_pipeline_late_identification_and_resume(monkeypatch):
    """Real engine and store: frames before the ID is read give no rating; after it, one
    kickoff is stored under the ID; resume() reuses it at a later wall time."""
    from dlns_live import pipeline as pl
    from dlns_live.db.store import Store
    from dlns_live.pipeline import Pipeline
    from dlns_live.vision.layout import DLNS_2026

    monkeypatch.setattr(pl, "_archived_start", lambda mid: None)
    monkeypatch.setattr(pl.time, "time", lambda: 2_000_000_000)
    store = Store(":memory:")

    class _Pred:
        p_amber, p_sapphire, tier, model_version, used_context, missing = 0.5, 0.5, 1, "spy", (), ()

    class _Model(_Spy):
        model_version = "spy"

        def predict(self, features, context=None, max_tier=None):
            super().predict(features, context, max_tier)
            return _Pred()

    p = Pipeline("src", store, DLNS_2026, None, model=_Model(), live_capture=True)
    for o in game(1000, 0, 5, match_id=None) + game(1005, 5, 20):
        p._advance(o, persist_obs=True, publish=False)
    starts = [c.get("match_start_utc") for c in p.model.contexts if c is not None]
    assert starts and starts[0] is None and starts[-1] is not None
    keys = store.conn.execute("SELECT key, value FROM meta WHERE key LIKE 'kickoff%'").fetchall()
    assert len(keys) == 1 and keys[0][0] == "kickoff_utc:src:112691800"
    kickoff = int(keys[0][1])
    monkeypatch.setattr(pl.time, "time", lambda: 2_100_000_000)
    p.model.contexts.clear()
    p.resume()
    assert {
        c.get("match_start_utc") for c in p.model.contexts if c and c.get("match_start_utc")
    } == {kickoff}


# --- Kill-feed witness (D33) ----------------------------------------------------------------


def feed_kill(victim, y=224, width=30):
    killer = "amber" if victim == "sapphire" else "sapphire"
    return {
        "kind": "kill",
        "detail": "kill",
        "killer_faction": killer,
        "killer_hero_id": 7,
        "victim_faction": victim,
        "victim_hero_id": 9,
        "confidence": 0.9,
        "box": [0, y, 222, y + 42],
        "killer_hero_conf": 0.9,
        "victim_hero_conf": 0.9,
        "killer_icon": None,
        "victim_icon": None,
        "fingerprint": [0, 0, 0, 0, 0, 0, width, 20],
    }


def death_stream(line_at=None, line_frames=6, n_after=20):
    """Left (amber) slot 2 dies at game time 300; the feed is read on every frame."""
    stream = feed_stream(300) + game(1300, 300, n_after, dead={("left", 2)})
    for o in stream[300:]:
        o.killfeed = []
    if line_at is not None:
        for o in stream[line_at : line_at + line_frames]:
            o.killfeed = [feed_kill("amber")]
    return stream


def test_d33_a_death_with_a_kill_line_is_counted():
    engine, _ = run(death_stream(line_at=301))
    d = next(e for e in engine.match.events if e.type == "death")
    assert d.evidence["counted_as_kill"] and engine.match.kills["sapphire"] == 1


def trusted_feed_then(stream_tail_dead, start=360):
    """Two deaths confirmed by kill lines (the feed is working), then `stream_tail_dead`."""
    stream = feed_stream(300)
    stream += game(1300, 300, 20, dead={("left", 2)}) + game(1320, 320, 20)
    stream += game(1340, 340, 20, dead={("left", 3)}) + game(1360, 360, 20)
    stream += game(1380, start + 20, 25, dead=stream_tail_dead)
    for o in stream[300:]:
        o.killfeed = []
    for o in stream[301:307] + stream[341:347]:
        o.killfeed = [feed_kill("amber")]
    return stream


def test_d33_a_death_without_a_kill_line_is_not_counted_while_the_feed_is_read():
    engine, ticks = run(trusted_feed_then({("left", 4)}))
    d = [e for e in engine.match.events if e.type == "death"][-1]
    assert d.evidence["no_feed_witness"] and not d.evidence["counted_as_kill"]
    assert engine.match.kills["sapphire"] == 2
    assert not any(
        e["subject"] == d.subject and e["type"] == "kill" for e in ticks[-1].state["recent_events"]
    )


def test_d33_a_feed_that_confirms_nothing_is_not_trusted():
    # Week 40: another feed style, read as empty on every frame. Deaths count as before.
    engine, _ = run(death_stream())
    d = next(e for e in engine.match.events if e.type == "death")
    assert d.evidence["no_feed_witness"] and d.evidence["feed_not_reliable"]
    assert d.evidence["counted_as_kill"] and engine.match.kills["sapphire"] == 1


def test_d33_without_the_feed_deaths_count_as_before():
    stream = game(1000, 0, 300) + game(1300, 300, 20, dead={("left", 2)})
    engine, _ = run(stream)
    assert engine.match.kills["sapphire"] == 1


def test_d33_one_kill_line_cannot_confirm_two_deaths():
    stream = feed_stream(300) + game(1300, 300, 30, dead={("left", 2), ("left", 3)})
    for o in stream[300:]:
        o.killfeed = []
    for o in stream[301:307]:
        o.killfeed = [feed_kill("amber")]
    engine, _ = run(stream)
    assert engine.match.kills["sapphire"] == 1


def test_d33_a_long_stacked_feed_event_confirms_one_death_per_line_lifetime():
    stream = feed_stream(300) + game(1300, 300, 10, dead={("left", 2)})
    stream += game(1310, 310, 20, dead={("left", 2), ("left", 3)})
    for o in stream[300:]:
        o.killfeed = []
    for o in stream[300:320]:  # two lines the tracker joins into one 20 s event
        o.killfeed = [feed_kill("amber")]
    engine, _ = run(stream)
    assert engine.match.kills["sapphire"] == 2


@pytest.mark.parametrize(("compact", "kills"), [(False, 1), (True, 2)])
def test_d33_compact_lines_count_one_death_per_6_s(compact, kills):
    # A line on screen 7 s: one finals-style line (they stay ~9 s), but two compact-style
    # lines joined by the tracker (they stay 4-5 s, week 40).
    stream = feed_stream(300) + game(1300, 300, 30, dead={("left", 2), ("left", 3)})
    for o in stream[300:]:
        o.killfeed = []
    line = feed_kill("amber")
    if compact:
        line["fingerprint"] = [*line["fingerprint"], "compact"]
    for o in stream[301:309]:
        o.killfeed = [line]
    engine, _ = run(stream)
    assert engine.match.kills["sapphire"] == kills


def test_d33_a_late_portrait_takes_the_kill_line_time():
    # The line shows at 300; the portrait confirms only at 309 (an overlay on it).
    stream = feed_stream(300) + game(1300, 300, 9) + game(1309, 309, 20, dead={("left", 2)})
    for o in stream[300:]:
        o.killfeed = []
    for o in stream[300:306]:
        o.killfeed = [feed_kill("amber")]
    engine, _ = run(stream)
    d = next(e for e in engine.match.events if e.type == "death")
    assert d.game_time_s == 300 and d.evidence["portrait_game_time_s"] == 309


def test_d33_deaths_waiting_for_a_line_are_settled_when_the_hud_goes():
    stream = death_stream(n_after=3) + [obs(1400, None, in_game=False)]
    engine, ticks = run(stream)
    assert any(e.type == "death" and e.evidence["no_feed_witness"] for e in ticks[-1].new_events)


# --- Codex week-40 r1: countdown episodes and death resolution ----------------------------


def test_w40_3_a_countdown_read_again_after_a_lapse_is_the_same_death():
    # One timer, unread for six frames: the portrait classifier calls it alive meanwhile.
    engine, _ = run(countdown_stream([30, 29, None, None, None, None, None, None, 22, 21, 20, 19]))
    assert engine.match.kills["sapphire"] == 1


def test_w40_3_a_zero_countdown_cancels_the_earlier_reading():
    engine, _ = run(countdown_stream([6, 5, 0, 0, 0]))
    assert engine.match.kills["sapphire"] == 0


def test_w40_3_a_new_countdown_after_the_projected_respawn_is_a_new_death():
    values = [10, 9, 8] + [None] * 12 + [20, 19, 18]
    engine, _ = run(countdown_stream(values))
    assert engine.match.kills["sapphire"] == 2


def test_w52_5_the_episode_survives_a_coverage_break():
    # Was forgotten (week-40 r1 #3); kept since Codex week-52 r1 #5, so the same countdown
    # read again after a break is not a second death. A new match makes a new tracker.
    engine, _ = run(countdown_stream([30, 29]))
    assert engine.extras.episode_end["left"][2] == 330
    engine.extras.coverage_break()
    assert engine.extras.episode_end["left"][2] == 330


def _reversal_stream(lines_at):
    """Two witnessed deaths, then left slot 4 dies on a frame reading 380 and is confirmed
    on the next, which reads 379 (an accepted one-second step back)."""
    stream = trusted_feed_then(set())[:378]
    tail = [obs(1378, 378), obs(1379, 379), obs(1380, 380, dead={("left", 4)})]
    tail += [obs(1381, 379, dead={("left", 4)})]
    tail += game(1382, 380, 15, dead={("left", 4)})
    for o in tail:
        line = o.clock.value in lines_at and o.video_time_s < 1383
        o.killfeed = [feed_kill("amber")] if line else []
    return stream + tail


def test_w40_4_a_death_dated_after_the_accepted_clock_waits_for_it():
    engine, ticks = run(_reversal_stream({379, 380}))
    back = next(tk for tk in ticks if tk.video_time_s == 1381)
    assert back.clock.game_time_s == 379
    f = back.features
    assert f["sapphire_kills"] == f["sapphire_kills_180s"] == 2
    assert not any(e.type == "death" and e.game_time_s > 379 for e in back.new_events)
    assert engine.match.kills["sapphire"] == 3
    f = ticks[-1].features
    assert f["sapphire_kills"] == f["sapphire_kills_180s"] == 3


def test_w40_4_future_dated_deaths_are_left_out_of_the_cumulative_kills():
    engine, _ = run(trusted_feed_then(set()))
    assert engine.features(370)["sapphire_kills"] == 2  # both deaths happened before 370
    deaths = [e for e in engine.match.events if e.type == "death"]
    assert engine.features(deaths[1].game_time_s - 1)["sapphire_kills"] == 1


def _line_stream(lines, dead_from=380, tweak=None):
    """`trusted_feed_then` with left slot 4 dead from 380 and a kill line on `lines`."""
    stream = trusted_feed_then({("left", 4)})
    for o in stream:
        if o.in_game and o.clock is not None and o.clock.value in lines:
            o.killfeed = [feed_kill("amber")]
    if tweak:
        tweak(stream)
    return stream


def test_w40_8_one_frame_without_the_hud_keeps_waiting_deaths():
    def hud_off(stream):
        i = next(i for i, o in enumerate(stream) if o.clock.value == 382)
        stream[i] = obs(stream[i].video_time_s, None, in_game=False)

    engine, _ = run(_line_stream(range(384, 390)))
    assert engine.match.kills["sapphire"] == 3
    engine, _ = run(_line_stream(range(384, 390), tweak=hud_off))
    assert engine.match.kills["sapphire"] == 3


def test_w40_8_clock_jitter_below_the_death_time_keeps_it_waiting():
    stream = trusted_feed_then(set())[:380]
    tail = [obs(1380 + i, c, dead={("left", 4)}) for i, c in enumerate([380, 380, 379, 380, 381])]
    tail += game(1385, 382, 15, dead={("left", 4)})
    for o in tail:
        o.killfeed = []
    tail[3].killfeed = tail[4].killfeed = [feed_kill("amber")]
    engine, _ = run(stream + tail)
    assert engine.match.kills["sapphire"] == 3


def test_w40_8_deaths_waiting_are_settled_at_the_match_result():
    stream = death_stream(n_after=3)
    end = obs(1304, None, in_game=False)
    end.postgame = {
        "winner_screen": "left",
        "faction": {"left": "amber", "right": "sapphire"},
        "match_id": 112691800,
    }
    end2 = obs(1305, None, in_game=False)
    end2.postgame = dict(end.postgame)
    engine, ticks = run([*stream, end, end2])
    types = [e.type for e in ticks[-1].new_events]
    assert types == ["death", "match_end"]


def test_w40_9_a_kill_line_before_a_video_gap_does_not_witness_a_death_after_it():
    stream = trusted_feed_then(set())[:376]
    stream += game(1376, 376, 2) + game(1398, 380, 15, dead={("left", 4)})
    for o in stream[376:]:
        o.killfeed = []
    stream[376].killfeed = stream[377].killfeed = [feed_kill("amber")]
    engine, _ = run(stream)
    d = [e for e in engine.match.events if e.type == "death"][-1]
    assert d.evidence["feed_witness_game_time_s"] is None
    assert engine.match.kills["sapphire"] == 2


def test_w40_9_a_death_waiting_when_the_next_match_starts_is_settled_and_kept():
    stream = death_stream(n_after=3) + game(1303, 0, 30, match_id=112714806)
    engine, ticks = run(stream)
    first = next(tk.match for tk in ticks if tk.match.match_id == 112691800)
    assert any(e.type == "death" for e in first.events)
    started = next(tk for tk in ticks if tk.new_match and tk.match.match_id == 112714806)
    settled = [e for e in started.new_events if e.type == "death"]
    assert settled and settled[0].match_key == first.match_key


@pytest.mark.parametrize(("offset", "kills"), [(9, 3), (10, 3), (11, 2)])
def test_w40_10_a_kill_line_first_seen_at_the_window_edge(offset, kills):
    engine, _ = run(_line_stream(range(380 + offset, 386 + offset)))
    assert engine.match.kills["sapphire"] == kills


def test_w40_12_a_voided_death_leaves_the_kill_line_to_the_other_one():
    def build():
        stream = trusted_feed_then({("left", 2), ("left", 4)})
        for o in stream:
            if o.in_game and o.clock is not None and 381 <= o.clock.value <= 385:
                o.killfeed = [feed_kill("amber")]
        return stream

    engine, _ = run(build())
    deaths = {e.subject: e for e in engine.match.events if e.type == "death"}
    void = [{"kind": "void_event", "payload": {"event_id": deaths["slot:left:2"].event_id}}]
    engine, _ = run(build(), void)
    deaths = {e.subject: e for e in engine.match.events if e.type == "death"}
    assert deaths["slot:left:2"].status == "voided"
    assert deaths["slot:left:4"].evidence["counted_as_kill"]
    assert engine.match.kills["sapphire"] == 3
    assert len(engine._witness_hist) == 3


def test_w40_9_the_settled_death_of_the_outgoing_match_is_stored():
    from dlns_live.db.store import Store
    from dlns_live.pipeline import Pipeline
    from dlns_live.vision.layout import DLNS_2026

    p = Pipeline("src", Store(":memory:"), DLNS_2026, None)
    p.engine = Engine("src", REGISTRY)
    for o in death_stream(n_after=3) + game(1303, 0, 30, match_id=112714806):
        p._advance(o, persist_obs=True, publish=False)
    rows = p.store.conn.execute("SELECT match_key FROM events WHERE type='death'").fetchall()
    assert [r[0] for r in rows] == ["src#112691800"]


# --- D46: the Rejuvenator changing hands (week 57 at 1029, 100521177 at 934) ------------------


def handover_stream(icons=False):
    """Sapphire kills the Mid Boss at 200; two sapphire players capture the Rejuvenator from
    208, then an amber player from 212; the feed lines stay 8 s each, newest at the bottom."""
    stream = feed_stream()
    for i in range(200, 206):
        stream[i].killfeed = [kill_line("sapphire")]
    for i in range(208, 224):
        lines = []
        if i < 216:
            lines += [capture_line("sapphire", 0)]
            lines += [capture_line("sapphire", 1)] if i >= 209 else []
        if 212 <= i < 220:
            lines.append(capture_line("amber", 2 if i < 216 else 0))
        stream[i].killfeed = lines
    if icons:  # the first holder's credit icons show for 8 s
        for i in range(209, 217):
            stream[i].portraits = {"left": portraits(rejuv=False), "right": portraits(rejuv=True)}
        for o in stream[:209] + stream[217:]:
            o.portraits = {"left": portraits(rejuv=False), "right": portraits(rejuv=False)}
    return stream


def test_d46_the_last_capturer_holds_the_rejuvenator():
    engine, ticks = run(handover_stream())
    assert [e.side for e in engine.match.events if e.type == "mid_boss"] == ["amber"]
    assert ticks[-1].features["amber_mid_boss"] == 1.0
    assert ticks[-1].features["sapphire_mid_boss"] == 0.0


def test_d46_the_first_holders_icons_wait_for_the_capture_lines():
    engine, _ = run(handover_stream(icons=True))
    assert [e.side for e in engine.match.events if e.type == "mid_boss"] == ["amber"]


def test_d46_a_capture_seen_on_too_few_frames_decides_nothing():
    stream = feed_stream()
    for i in range(200, 210):
        stream[i].killfeed = [capture_line("amber", 0)]
    for i in range(210, 212):
        stream[i].killfeed = [capture_line("amber", 0), capture_line("sapphire", 1)]
    engine, _ = run(stream)
    assert [e.side for e in engine.match.events if e.type == "mid_boss"] == ["amber"]


def test_d46_last_capturer_order():
    from dlns_live.engine.extras import _last_capturer

    votes = [("amber", t) for t in range(10, 18)]
    votes += [("sapphire", t) for t in range(12, 18)]
    votes += [("amber", t) for t in range(14, 18)]  # a second amber line
    assert _last_capturer(votes) == "amber"
    assert _last_capturer(votes[:14]) == "sapphire"
    assert _last_capturer([("amber", 1), ("sapphire", 2)]) is None  # too few frames


def test_d46_two_new_lines_on_one_frame_the_bottom_one_is_newest():
    # 100521177 at 945: POPPERS (sapphire) and SAIAH (amber) appear between two frames,
    # SAIAH below; the API's claimant is amber.
    from dlns_live.engine.extras import _last_capturer

    votes = [("amber", t, 246) for t in range(942, 951)]
    for t in range(945, 951):
        votes += [("sapphire", t, 286), ("amber", t, 326)]
    assert _last_capturer(votes) == "amber"


def mb_sides(stream):
    engine, ticks = run(stream)
    return [(e.side, e.game_time_s) for e in engine.match.events if e.type == "mid_boss"], ticks


def two_captures(first, last, icons_first=False):
    """`first` captures at 200 (lines to 207), `last` at 204 (lines to 211), below it."""
    stream = feed_stream()
    for i in range(200, 212):
        lines = [capture_line(first, 0)] if i < 208 else []
        if i >= 204:
            lines.append(capture_line(last, 1 if i < 208 else 0))
        stream[i].killfeed = lines
    if icons_first:
        side = "left" if first == "amber" else "right"
        for o in stream:
            o.portraits = {"left": portraits(rejuv=False), "right": portraits(rejuv=False)}
        for i in range(200, 205):
            stream[i].portraits[side] = portraits(rejuv=True)
    return stream


def test_r8_4_the_last_capture_decides_whichever_side_leads():
    # Codex late r8 #4: the rule ran only when the last capturer was not the majority leader.
    assert mb_sides(two_captures("sapphire", "amber"))[0] == [("amber", 204)]
    assert mb_sides(two_captures("amber", "sapphire"))[0] == [("sapphire", 204)]


def test_r8_4_the_first_holders_icons_do_not_leave_the_count_unknown():
    events, ticks = mb_sides(two_captures("sapphire", "amber", icons_first=True))
    assert events == [("amber", 204)]
    assert ticks[-1].features["amber_mid_boss"] == 1.0
    assert ticks[-1].features["sapphire_mid_boss"] == 0.0


def test_r8_5_an_old_window_never_joins_a_later_one():
    # Three stray lines, a gap, then a real capture: one claim, dated by the real one.
    stream = feed_stream(1200)
    for i in range(900, 903):
        stream[i].killfeed = [capture_line("amber")]
    for i in range(1100, 1108):
        stream[i].killfeed = [capture_line("amber")]
    stream = stream[:903] + stream[1100:]  # nothing seen in between
    assert mb_sides(stream)[0] == [("amber", 1100)]


def test_r8_5_a_stray_before_the_kill_does_not_date_the_claim():
    stream = feed_stream()
    stream[194].killfeed = [capture_line("amber")]
    for i in range(200, 206):
        stream[i].killfeed = [kill_line("amber")]
    for i in range(206, 214):
        stream[i].killfeed = [capture_line("amber")]
    events, ticks = mb_sides(stream)
    assert events == [("amber", 206)]
    assert ticks[-1].features["amber_mid_boss"] == 1.0


def test_r8_5_a_majority_needs_the_leaders_own_frames():
    # Banners: sapphire on three frames, amber on two. No side qualifies: unknown, no claim.
    stream = feed_stream()
    for i, f in zip(range(200, 205), ["sapphire"] * 3 + ["amber"] * 2, strict=True):
        stream[i].banner = {"kind": "rejuvenator", "faction": f, "confidence": 0.9}
    events, ticks = mb_sides(stream)
    assert events == []
    assert ticks[-1].features["amber_mid_boss"] is None


def test_r8_7_a_capture_replacing_an_expired_line_is_new():
    # Amber 200-204, sapphire 202-209 below it, then a new amber line at 205 (the old amber
    # line gone, sapphire moved up): amber holds it, from 205.
    stream = feed_stream()
    for i in range(200, 211):
        lines = []
        if i <= 204:
            lines.append(capture_line("amber", 0))
        if 202 <= i <= 209:
            lines.append(capture_line("sapphire", 1 if i <= 204 else 0))
        if i >= 205:
            lines.append(capture_line("amber", 1))
        stream[i].killfeed = lines
    assert mb_sides(stream)[0] == [("amber", 205)]


def test_r8_8_a_banner_does_not_hold_the_icons():
    # Confirmed sapphire icons from 202 are a claim 10 s later (D31), even with one stray
    # banner meanwhile.
    def stream(banner):
        s = feed_stream()
        for o in s:
            o.portraits = {"left": portraits(rejuv=False), "right": portraits(rejuv=False)}
        for i in range(200, 230):
            s[i].portraits["right"] = portraits(rejuv=True)
        if banner:
            s[206].banner = {"kind": "rejuvenator", "faction": "amber", "confidence": 0.9}
        engine, _ = run(s)
        return [
            (e.side, e.game_time_s, e.video_time_s - 1000)
            for e in engine.match.events
            if e.type == "mid_boss"
        ]

    assert stream(True) == stream(False)
