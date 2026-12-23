"""Regressions for the Codex cv-engine review, round 1 (label_source = synthetic).
Each test names the finding it reproduces; see docs/project/review-log.md."""

from helpers import REGISTRY, game, obs

from dlns_live.engine.clock import ClockTracker
from dlns_live.engine.engine import Engine
from dlns_live.vision.hud import FieldObs

GAME_2 = 112714806


def run(stream, registry=REGISTRY, corrections=None):
    engine = Engine("test", registry, corrections)
    return engine, [engine.process(o) for o in stream]


def deaths(engine):
    return [e for e in engine.match.events if e.type == "death"]


def test_r1_3_total_contradicted_by_player_boxes_never_becomes_the_souls():
    # The six player boxes add up to 42k; the total is read as "4k" on every frame.
    stream = game(1000, 5, 10, souls=(42000, 40000))
    for o in game(1010, 15, 30, souls=(42000, 40000)):
        o.team_souls["left"] = FieldObs(4000, "4k", 1.0)
        stream.append(o)
    engine, ticks = run(stream)
    assert all(t.state["sides"]["amber"]["souls"] in (42000, None) for t in ticks)
    # 42k shown, boxes of 7000 (sum 42000-42600): the middle of the overlap (D44)
    assert ticks[12].features["amber_souls"] == 42300.0
    # No trusted total for more than 15 s: unknown, not the old value and not the misread.
    assert ticks[-1].features["amber_souls"] is None
    assert ticks[-1].state["sides"]["amber"]["souls"] is None
    assert ticks[-1].state["confidence"]["souls"] == 0.0
    assert ticks[-1].features["sapphire_souls"] == 40298.0  # boxes of 6666 (D44)


def test_r1_4_highlight_of_a_finished_game_touches_nothing():
    first = game(1000, 5, 20)
    second = game(1100, 5, 20, match_id=GAME_2, left="sapphire", souls=(20000, 22000))
    highlight = game(
        1120, 12, 8, match_id=112691800, left="amber", souls=(3000, 4000), dead={("left", 1)}
    )
    after = game(1128, 25, 6, match_id=GAME_2, left="sapphire", souls=(20000, 22000))
    engine, ticks = run(first + second + highlight + after)
    m = engine.match
    assert m.match_id == GAME_2 and m.amber_screen == "right"
    assert deaths(engine) == [] and m.kills == {"amber": 0, "sapphire": 0}
    assert [t.phase for t in ticks[41:48]] == ["replay"] * 7  # from the second read of the ID
    assert ticks[-1].phase == "in_game" and ticks[-1].state["game_time_s"] == 30
    assert ticks[-1].state["sides"]["sapphire"]["souls"] == 20000
    assert ticks[-1].state["sides"]["amber"]["souls"] == 22000


def test_r1_5_live_clock_returns_after_a_replay_shown_over_a_pause():
    clock = ClockTracker()
    readings = [100, 101, 102, 103, 62, 63, 64, 65, 103, 104, 105, 106, 107, 108]
    out = [clock.update(float(v), c) for v, c in enumerate(readings)]
    assert [d.status for d in out[6:8]] == ["replay"] * 2
    assert out[-1].status == "live" and out[-1].game_time_s == 108
    assert "live" in [d.status for d in out[8:12]]  # back within a few frames, not 150 s


def test_r1_6_contradicting_bar_colours_suspend_attribution():
    stream = game(1000, 5, 10) + game(1010, 15, 2, left="sapphire", dead={("left", 0)})
    engine, ticks = run(stream)
    assert engine.match.side_status == "conflict"
    assert deaths(engine) == []
    assert engine.match.kills == {"amber": 0, "sapphire": 0}


def test_r1_6_mapping_flip_resets_what_was_tracked_per_screen():
    stream = game(1000, 5, 6) + game(1006, 11, 30, left="sapphire", souls=(30000, 31000))
    engine, ticks = run(stream)
    assert engine.match.amber_screen == "right"
    assert engine.match.kills_complete is False
    assert ticks[-1].state["sides"]["amber"]["souls"] == 31000
    assert ticks[-1].features["amber_kills"] is None


def test_r1_7_unread_portraits_are_unknown_not_zero_kills():
    stream = game(1000, 0, 40)
    for o in stream:
        o.player_dead_p = {}
    engine, ticks = run(stream)
    f = ticks[-1].features
    assert f["amber_alive"] is None and f["sapphire_alive"] is None
    # Portraits appear 40 s into the game, past `NO_DEATH_BEFORE_S` (D38): deaths before
    # that were never observed.
    more = [engine.process(o) for o in game(1040, 40, 5)]
    assert engine.match.kills_complete is False
    assert more[-1].features["amber_kills"] is None
    assert more[-1].features["amber_kills_180s"] is None
    assert more[-1].state["sides"]["amber"]["kills_complete"] is False


def test_r1_7_recent_kills_recover_after_180_observed_seconds():
    stream = game(1000, 0, 40)
    for o in stream:
        o.player_dead_p = {}
    engine, _ = run(stream)
    ticks = [engine.process(o) for o in game(1040, 40, 200, static=False)]
    assert ticks[100].features["amber_kills_180s"] is None
    assert ticks[-1].features["amber_kills_180s"] == 0.0
    assert ticks[-1].features["amber_kills"] is None  # the total stays unknown


def test_r1_8_death_time_is_the_clock_of_the_first_dead_frame():
    # The game pauses at 38 on the frame the portrait turns grey.
    stream = game(1000, 0, 38) + [obs(1038 + i, 38, dead={("left", 0)}) for i in range(4)]
    engine, _ = run(stream)
    (d,) = deaths(engine)
    assert d.game_time_s == 38 and d.video_time_s == 1038.0 and d.status == "confirmed"


def test_r1_8_death_first_seen_after_a_forward_cut_is_uncertain():
    stream = game(1000, 0, 7) + game(1007, 600, 10, dead={("left", 0)})
    engine, ticks = run(stream)
    d = deaths(engine)
    assert [e.status for e in d] == ["uncertain"]
    assert d[0].game_time_s >= 600 and d[0].evidence["time_is_upper_bound"] is True
    assert engine.match.kills_complete is False


def test_r1_10_event_ids_do_not_change_when_the_match_id_arrives_late():
    def stream(late):
        head = game(1000, 5, 20, static=not late, dead=())
        body = game(1020, 25, 10, dead={("right", 2)})
        return head + body

    early, _ = run(stream(False))
    late, _ = run(stream(True))
    assert early.match.match_key == late.match.match_key == "test#112691800"
    assert [e.event_id for e in deaths(early)] == [e.event_id for e in deaths(late)]
    assert all(e.match_key == "test#112691800" for e in late.match.events)


def test_r1_12_souls_180_does_not_depend_on_how_long_a_pause_lasted():
    def feature(pause_frames):
        stream = game(1000, 5, 10, souls=(10000, 12000))
        v = 1010
        stream += [obs(v + i, 14, souls=(10000, 12000)) for i in range(pause_frames)]
        v += pause_frames
        stream += game(v, 15, 180, souls=(14000, 12000))
        _, ticks = run(stream)
        assert ticks[-1].state["game_time_s"] == 194
        return ticks[-1].features["amber_souls_180s"]

    # 10298 -> 14299, the souls estimates of the two box sets (D44)
    assert feature(0) == feature(30) == 4001.0


def test_r1_15_clock_reset_keeps_the_track_it_was_accepted_on():
    stream = game(1000, 2000, 10) + game(1010, 0, 170, static=False)
    engine, ticks = run(stream)
    resets = [i for i, t in enumerate(ticks) if t.new_match and i > 0]
    assert len(resets) == 1
    i = resets[0]
    assert all(t.phase == "in_game" and t.state["game_time_s"] is not None for t in ticks[i:])
    assert ticks[-1].state["game_time_s"] == 169
