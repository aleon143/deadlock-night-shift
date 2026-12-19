"""Engine use of the second-iteration readers (contract 6.3), label_source = synthetic."""

from helpers import REGISTRY, game

from dlns_live.engine.engine import Engine


def run(stream):
    engine = Engine("test", REGISTRY)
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
    line = {"kind": "mid_boss", "killer_faction": "sapphire", "confidence": 0.95}
    for o in stream[200:206]:
        o.killfeed = [line]
    stream[210].banner = {"kind": "rejuvenator", "faction": "sapphire", "confidence": 0.9}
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


def test_context_heroes_from_portraits_and_draft_shown_before_the_game():
    from helpers import obs

    pre = obs(990, None, in_game=False)
    pre.draft = {
        "picks": {"amber": [1, 2, 3, 4, 5, 6], "sapphire": [7, 8, 9, 10, 11, None]},
        "bans": {"amber": [20, 21], "sapphire": [22, 23]},
        "confidence": 0.9,
    }
    stream = game(1000, 0, 20)
    for o in stream:
        o.portraits = {"left": portraits(hero=30), "right": portraits(hero=40)}
    engine, _ = run([pre] + stream)
    ctx = engine.context()
    assert ctx["amber_heroes"] == [1, 2, 3, 4, 5, 6]  # draft screen first
    assert ctx["sapphire_heroes"] == [40, 41, 42, 43, 44, 45]  # draft incomplete: portraits
    assert ctx["amber_bans"] == [20, 21]
    assert "amber_team" in ctx


def test_a_recorded_game_uses_its_own_start_time_for_context():
    from dlns_live import pipeline

    assert pipeline._match_start(None) > 1_700_000_000
    assert pipeline._match_start(999_999_999_999) > 1_700_000_000  # not archived: now
