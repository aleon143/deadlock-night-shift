"""Regressions for the Codex cv-engine review, round 2: engine (label_source = synthetic)."""

from helpers import REGISTRY, game, obs

from dlns_live.engine.engine import Engine
from dlns_live.vision.hud import FieldObs

A, B = 112691800, 112714806


def run(stream, registry=REGISTRY, corrections=None):
    engine = Engine("test", registry, corrections)
    return engine, [engine.process(o) for o in stream]


def deaths(m):
    return [e for e in m.events if e.type == "death"]


def two_games():
    """Game A, a break, then game B with one death at clock 60."""
    first = game(1000, 5, 20)
    second = game(1100, 5, 55, match_id=B, left="sapphire")
    second += game(1155, 60, 10, match_id=B, left="sapphire", dead={("left", 1)})
    second += game(1165, 70, 130, match_id=B, left="sapphire")
    return first + second


def test_r2_1_a_full_rerun_of_the_last_game_is_a_replay_not_a_second_match():
    stream = two_games()
    rerun = game(1400, 0, 60, match_id=B, left="sapphire")
    rerun += game(1460, 60, 10, match_id=B, left="sapphire", dead={("left", 1)})
    rerun += game(1470, 70, 200, match_id=B, left="sapphire", dead={("right", 4)})
    rerun[230].match_id = FieldObs(12714806, "MATCH: 12714806", 1.0)  # digits dropped
    rerun[231].match_id = FieldObs(12714806, "MATCH: 12714806", 1.0)
    engine, ticks = run(stream + rerun)
    m = engine.match
    assert m.match_id == B and B in engine.finished_ids
    assert [e.type for e in m.events].count("match_start") == 1
    assert len(deaths(m)) == 1 and m.kills == {"amber": 1, "sapphire": 0}
    after = ticks[len(stream) :]
    assert all(t.features is None for t in after)
    assert all(t.phase == "replay" for t in after[160:])
    assert all(t.match is m for t in after)  # no unidentified segment took over


def test_r2_1_a_finished_id_is_never_given_to_an_unidentified_segment():
    # Game A, then a game with no readable ID, then A's ID appears on screen.
    stream = game(1000, 5, 20) + game(1100, 300, 20, static=False)
    stream += game(1120, 320, 20)
    engine, ticks = run(stream)
    keys = {t.match.match_key for t in ticks}
    assert "test#112691800" in keys
    assert engine.match.match_id in (A, None)
    starts = [e for t in ticks for e in t.new_events if e.type == "match_start"]
    assert len([e for e in starts if e.match_key == "test#112691800"]) == 1


def test_r2_3_one_read_of_a_finished_id_stops_updates_until_the_game_is_seen_again():
    stream = two_games()
    highlight = [obs(1300, 10, match_id=A, dead={("left", 2)}, souls=(3000, 4000))]
    highlight += [
        obs(1301 + i, 11 + i, static=False, dead={("left", 2)}, souls=(3000, 4000))
        for i in range(6)
    ]
    back = game(1307, 205, 6, match_id=B, left="sapphire")
    engine, ticks = run(stream + highlight + back)
    m = engine.match
    assert m.match_id == B and len(deaths(m)) == 1
    held = ticks[len(stream) : len(stream) + 7]
    assert [t.phase for t in held] == ["replay"] * 7
    assert ticks[-1].phase == "in_game" and ticks[-1].state["game_time_s"] == 210


def test_r2_4_frames_before_a_new_id_is_confirmed_belong_to_neither_game():
    first = game(0, 0, 10)
    # The next game's clock happens to continue where the first stopped.
    second = game(100, 10, 12, match_id=B, left="sapphire", dead={("left", 0)})
    engine, ticks = run(first + second)
    a = ticks[9].match
    assert a.match_id == A and deaths(a) == [] and a.last_video_time_s == 9.0
    b = engine.match
    assert b.match_id == B and b.first_video_time_s >= 100.0
    held = [t for t in ticks[10:] if t.match is a]
    assert held and all(t.clock.game_time_s is None and not t.new_events for t in held)
    start = next(e for e in b.events if e.type == "match_start")
    assert start.video_time_s == b.first_video_time_s


def test_r2_4_one_wrong_id_does_not_move_frames_to_another_game():
    stream = game(0, 0, 10)
    stream.append(obs(10, 10, match_id=B))
    stream += game(11, 11, 10)
    engine, ticks = run(stream)
    assert engine.match.match_id == A and len({id(t.match) for t in ticks}) == 1
    assert ticks[-1].state["game_time_s"] == 20
    held = [i for i, t in enumerate(ticks) if i > 3 and t.clock.game_time_s is None]
    assert held == [10]  # only the frame that showed the other ID


def test_r2_4_misreads_of_the_current_id_never_hold_frames_back():
    stream = game(0, 0, 30)
    for i, wrong in ((5, 12691800), (9, 112691300), (13, 12591800), (14, 12591800)):
        stream[i].match_id = FieldObs(wrong, f"MATCH: {wrong}", 1.0)
    for i in (20, 21, 22, 23):
        stream[i].match_id = FieldObs(None, "", 0.0)
    engine, ticks = run(stream)
    assert engine.held is None and all(t.clock.game_time_s is not None for t in ticks[3:])


def test_r2_5_a_void_survives_a_correction_that_moves_the_start_of_the_game():
    def stream():
        # Clock past `NO_DEATH_BEFORE_S`: an earlier death is a misreading (D38).
        s = game(0, 35, 10)
        s += game(100, 35, 4, static=False, left="sapphire")  # ID not readable yet
        s += game(104, 39, 6, match_id=B, left="sapphire")
        s += game(110, 45, 8, match_id=B, left="sapphire", dead={("left", 3)})
        return s

    engine, _ = run(stream())
    (death,) = deaths(engine.match)
    corrections = [
        {"kind": "void_event", "payload": {"event_id": death.event_id}},
        {"kind": "set_match_id", "payload": {"from_s": 100, "to_s": 400, "match_id": B}},
    ]
    engine, _ = run(stream(), corrections=corrections)
    assert engine.match.match_id == B and engine.match.first_video_time_s == 100.0
    assert [(e.event_id, e.status) for e in deaths(engine.match)] == [(death.event_id, "voided")]


def test_r2_6_a_total_above_what_the_boxes_allow_is_never_used():
    stream = []
    for i in range(12):
        o = obs(1000 + i, 5 + i)
        o.player_souls["left"] = [FieldObs(800, "", 1.0) for _ in range(6)]
        o.team_souls["left"] = FieldObs(9000, "9k", 1.0)
        stream.append(o)
    _, ticks = run(stream)
    assert ticks[-1].features["amber_souls"] is None
    assert ticks[-1].state["confidence"]["souls"] == 0.0


def test_r2_6_without_all_boxes_a_jump_is_not_believed_by_repetition():
    stream = game(1000, 5, 10, souls=(4000, 4200))
    for i in range(10):
        o = obs(1010 + i, 15 + i, souls=(4000, 4200))
        o.player_souls["left"][2] = FieldObs(None, "", 0.0)
        o.team_souls["left"] = FieldObs(41000, "41k", 1.0)
        stream.append(o)
    _, ticks = run(stream)
    assert all(t.state["sides"]["amber"]["souls"] in (4000, None) for t in ticks)
    assert ticks[-1].features["amber_souls"] == 4500.0  # still fresh, from 10 s ago


def test_r2_7_a_frame_with_swapped_colours_contributes_no_names_and_no_features():
    stream = game(1000, 5, 30)
    for o in stream:
        o.team_name = {}
    bad = obs(1030, 35, left="sapphire", names=("MELEE CREEPS", "NEW LEGACY"))
    good = game(1031, 36, 6, dead={("left", 0)})
    for o in good:
        o.team_name = {}
    engine, ticks = run(stream + [bad] + good)
    assert ticks[30].features is None and ticks[31].features is None  # and one to reconfirm
    assert ticks[32].features is not None
    (d,) = deaths(engine.match)
    assert d.affected_side == "amber" and d.affected_team_id == "new-legacy"
    assert engine.match.names["amber"] != "MELEE CREEPS"


def test_r2_8_portraits_never_read_mean_unknown_kills_while_it_lasts():
    stream = game(1000, 0, 50)
    for o in stream:
        o.player_dead_p = {}
    engine, ticks = run(stream)
    f = ticks[-1].features
    assert engine.match.kills_complete is False
    assert f["amber_kills"] is None and f["amber_kills_180s"] is None
    assert f["amber_alive"] is None and ticks[-1].state["sides"]["amber"]["alive"] is None


def test_r2_8_portraits_lost_mid_game_expire_alive_and_kills():
    stream = game(1000, 0, 8) + game(1008, 8, 42)
    for o in stream[8:]:
        o.player_dead_p = {}
    engine, ticks = run(stream)
    assert ticks[10].features["amber_alive"] == 6.0  # a short dropout is tolerated
    f = ticks[-1].features
    assert f["amber_alive"] is None and f["amber_kills"] is None
    assert f["amber_kills_180s"] is None


def test_r2_8_one_unread_slot_is_enough():
    stream = game(1000, 0, 8) + game(1008, 8, 42)
    for o in stream[8:]:
        o.player_dead_p["left"][4] = None
    _, ticks = run(stream)
    f = ticks[-1].features
    assert f["amber_alive"] is None and f["sapphire_alive"] == 6.0
    assert f["amber_kills"] is None and f["sapphire_kills"] is None


def test_r2_11_recent_kills_recover_after_a_side_flip():
    stream = game(1000, 5, 4) + game(1004, 9, 205, left="sapphire", static=False)
    _, ticks = run(stream)
    assert ticks[100].features["amber_kills_180s"] is None
    assert ticks[-1].features["amber_kills_180s"] == 0.0


def test_r2_11_an_unobserved_stretch_is_counted_once():
    engine, _ = run(game(1000, 0, 9) + game(1024, 24, 5))
    assert engine.match.unobserved_s == 16.0


def test_r2_12_a_death_first_seen_after_a_cut_is_uncertain_even_if_portraits_came_late():
    cut = game(1007, 600, 10, dead={("left", 0)})
    for o in cut[:6]:  # the frames on which the jump is accepted carry no portraits
        o.player_dead_p = {}
    engine, _ = run(game(1000, 0, 7) + cut + game(1017, 610, 5, dead={("left", 0)}))
    assert [e.status for e in deaths(engine.match)] == ["uncertain"]


# --- round 3 -------------------------------------------------------------------------------


def test_r3_1_a_break_does_not_lift_a_replay_hold():
    stream = two_games()
    rerun = game(1400, 0, 260, match_id=B, left="sapphire")
    after_break = game(1760, 300, 30, match_id=B, left="sapphire", static=False)
    after_break += game(1790, 330, 30, match_id=B, left="sapphire", dead={("right", 0)})
    engine, ticks = run(stream + rerun + after_break)
    tail = ticks[len(stream) + len(rerun) :]
    assert all(t.features is None and t.phase == "replay" and not t.new_events for t in tail)
    assert len(deaths(engine.match)) == 1


def test_r3_2_a_misread_just_before_the_restart_does_not_hide_the_rerun():
    stream = two_games()
    rerun = game(1400, 0, 400, match_id=B, left="sapphire", dead={("right", 3)})
    for i in range(140, 152):
        rerun[i].match_id = FieldObs(12714806, "MATCH: 12714806", 1.0)
    engine, ticks = run(stream + rerun)
    assert engine.match.match_id == B and len({id(t.match) for t in ticks if t.match}) == 2
    assert len(deaths(engine.match)) == 1


def test_r3_2_a_repeated_misread_never_becomes_a_match_of_its_own():
    stream = game(0, 0, 10) + game(10, 10, 30, match_id=12691800)
    engine, ticks = run(stream, registry=None)
    assert engine.match.match_id == A and len({id(t.match) for t in ticks}) == 1
    assert ticks[-1].state["game_time_s"] == 39


def test_r3_3_unreadable_ids_after_the_first_sight_of_a_new_game_keep_frames_held():
    first = game(0, 0, 10)
    second = game(10, 10, 12, match_id=B, left="sapphire", dead={("left", 0)})
    for o in second[1:5]:
        o.match_id = None
    engine, ticks = run(first + second)
    a = ticks[9].match
    assert a.match_id == A and a.last_video_time_s == 9.0 and deaths(a) == []
    assert engine.match.match_id == B


def test_r3_3_after_a_break_frames_wait_for_a_readable_id():
    first = game(0, 0, 10)
    second = game(100, 10, 12, match_id=B, left="sapphire", dead={("left", 0)})
    for o in second[:5]:
        o.match_id = None
    engine, ticks = run(first + second)
    a = ticks[9].match
    assert a.last_video_time_s == 9.0 and deaths(a) == []
    assert all(t.clock.game_time_s is None for t in ticks[10:15])


def test_r3_3_a_break_with_the_same_game_resumes_on_the_first_read():
    stream = game(0, 0, 10) + game(100, 100, 10)
    engine, ticks = run(stream)
    assert engine.match.match_id == A and engine.held is None
    assert ticks[-1].state["game_time_s"] is not None


def test_r3_10_no_kill_count_before_the_portraits_were_ever_read():
    stream = game(1000, 0, 10)
    for o in stream:
        o.player_dead_p = {}
    _, ticks = run(stream)
    assert all(t.features is None or t.features["amber_kills"] is None for t in ticks)


def test_r3_10_alive_is_unknown_after_a_cut_until_portraits_are_read_again():
    cut = game(1008, 600, 8)
    for o in cut:
        o.player_dead_p = {}
    _, ticks = run(game(1000, 0, 8) + cut)
    live = [t for t in ticks[8:] if t.features is not None]
    assert live and all(t.features["amber_alive"] is None for t in live)


def test_r3_11_recent_kills_recover_after_a_flip_in_the_first_seconds():
    stream = game(1000, 0, 4) + game(1004, 4, 200, left="sapphire", static=False)
    _, ticks = run(stream)
    assert ticks[-1].features["amber_kills_180s"] == 0.0


def test_r3_9_small_totals_far_from_the_boxes_are_refused():
    def total(value):
        stream = []
        for i in range(12):
            o = obs(1000 + i, 5 + i)
            o.player_souls["left"] = [FieldObs(800, "", 1.0) for _ in range(6)]
            o.team_souls["left"] = FieldObs(value, "", 1.0)
            stream.append(o)
        return run(stream)[1][-1].features["amber_souls"]

    # Six exact boxes of 800 make 4800, inside "4k" (D44); outside "5k", so its middle.
    assert total(4000) == 4800.0 and total(5000) == 5500.0
    assert total(2000) is None and total(6000) is None and total(9000) is None


def test_misread_rule_covers_dropped_digits_seen_on_footage():
    from dlns_live.engine.engine import _misread_of

    assert _misread_of(911762, 109111762) and _misread_of(2714805, 112714806)
    assert _misread_of(10913095, 109130915) and _misread_of(112714906, 112714806)
    assert not _misread_of(109130915, 109111762) and not _misread_of(9130915, 109111762)
    assert not _misread_of(112691800, 112714806) and not _misread_of(12691800, 112714806)
    assert not _misread_of(11762, 109111762)


def test_r3_8_names_read_before_the_mapping_exists_are_not_counted():
    first = game(1000, 0, 1, left="sapphire")
    rest = game(1001, 1, 30)
    for o in rest:
        o.team_name = {}
    engine, _ = run(first + rest)
    assert engine.match.amber_screen == "left"
    assert all(v.leader() is None for v in engine._name_votes.values())
    assert engine.match.side_status != "conflict"


def test_model_gets_the_middle_of_the_rounded_team_total_and_the_overlay_the_shown_one():
    _, ticks = run(game(1000, 0, 20))
    shown = ticks[-1].state["sides"]["amber"]["souls"]
    assert shown == 10000
    # Boxes of 1666 overlap the total's range in 10000-10596 (D44)
    assert ticks[-1].features["amber_souls"] == 10298.0
    # Without the six boxes (after a first trusted total), the middle of the rounded total
    stream = game(1000, 0, 20)
    for o in stream[10:]:
        o.player_souls["left"][0] = FieldObs(None, "", 0.0)
    _, ticks = run(stream)
    assert ticks[-1].features["amber_souls"] == ticks[-1].state["sides"]["amber"]["souls"] + 500


def test_soul_distribution_from_the_player_boxes():
    stream = game(1000, 0, 20)
    for o in stream:
        o.player_souls["left"] = [FieldObs(v, "", 1.0) for v in (950, 950, 950, 950, 950, 4950)]
    _, ticks = run(stream)
    f = ticks[-1].features
    side = "amber"  # left is amber in `game`
    vals = [950] * 5 + [5000]  # exact under 1000; "4.9k" boxes are taken at +50
    assert f[f"{side}_souls_top_share"] == round(5000 / sum(vals), 4)
    mean = sum(vals) / 6
    assert f[f"{side}_souls_spread"] == round((sum((v - mean) ** 2 for v in vals) / 6) ** 0.5, 1)


def test_soul_distribution_is_unknown_without_all_six_boxes():
    stream = game(1000, 0, 20)
    for o in stream:
        o.player_souls["left"] = o.player_souls["left"][:5]
    _, ticks = run(stream)
    assert ticks[-1].features["amber_souls_top_share"] is None
    assert ticks[-1].features["amber_souls_spread"] is None
