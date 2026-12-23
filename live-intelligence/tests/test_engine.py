"""Engine behaviour on synthetic observation streams (label_source = synthetic)."""

from helpers import REGISTRY, FakeRegistry, game, obs

from dlns_live.engine.engine import Engine


def run(stream, registry=REGISTRY, corrections=None):
    engine = Engine("test", registry, corrections)
    return engine, [engine.process(o) for o in stream]


def deaths(engine):
    return [e for e in engine.match.events if e.type == "death"]


def test_identifies_match_sides_and_teams():
    engine, ticks = run(game(1000, 100, 10))
    m = engine.match
    assert m.match_id == 112691800 and m.match_key == "test#112691800"
    assert m.amber_screen == "left"
    assert m.team_ids == {"amber": "new-legacy", "sapphire": "cloud9"}
    assert m.side_status == "confirmed"
    assert ticks[-1].state["sides"]["amber"]["team_name"] == "NEW LEGACY"
    assert ticks[-1].state["sides"]["amber"]["souls"] == 10000
    assert [e.type for e in m.events] == ["match_start"]


def test_death_is_attributed_to_the_other_faction_once():
    # Past `NO_DEATH_BEFORE_S` (D38): an earlier death is a misreading.
    stream = game(1000, 3, 37) + game(1037, 40, 12, dead={("left", 3)}) + game(1049, 52, 5)
    engine, ticks = run(stream)
    d = deaths(engine)
    assert len(d) == 1  # twelve dead frames, one event
    assert d[0].affected_side == "amber" and d[0].side == "sapphire"
    assert d[0].affected_team_id == "new-legacy" and d[0].team_id == "cloud9"
    assert d[0].game_time_s == 40 and d[0].subject == "slot:left:3"
    assert engine.match.kills == {"amber": 0, "sapphire": 1}
    assert ticks[42].features["amber_alive"] == 5.0
    assert ticks[-1].features["amber_alive"] == 6.0
    assert ticks[-1].features["sapphire_kills"] == 1.0
    assert ticks[-1].features["sapphire_kills_180s"] == 1.0
    assert ticks[-1].features["amber_kills"] == 0.0


def test_one_bright_frame_does_not_split_a_death_in_two():
    dead = {("right", 0)}
    stream = (
        game(1000, 100, 4)
        + game(1004, 104, 5, dead=dead)
        + game(1009, 109, 2)
        + game(1011, 111, 5, dead=dead)
        + game(1016, 116, 5)
    )
    engine, _ = run(stream)
    assert len(deaths(engine)) == 1


def test_simultaneous_deaths_are_separate_events():
    dead = {("left", 0), ("left", 1), ("right", 5)}
    engine, _ = run(game(1000, 100, 4) + game(1004, 104, 6, dead=dead))
    assert sorted(e.subject for e in deaths(engine)) == [
        "slot:left:0",
        "slot:left:1",
        "slot:right:5",
    ]
    assert engine.match.kills == {"amber": 1, "sapphire": 2}


def test_faction_follows_bar_colour_not_screen_side():
    # Same broadcast position, opposite colours: the left team is sapphire here.
    stream = game(1000, 100, 5, left="sapphire") + game(
        1005, 105, 5, left="sapphire", dead={("left", 2)}
    )
    engine, ticks = run(stream, registry=None)
    assert engine.match.amber_screen == "right"
    d = deaths(engine)[0]
    assert d.affected_side == "sapphire" and d.side == "amber"
    assert ticks[-1].state["sides"]["sapphire"]["screen"] == "left"
    assert ticks[-1].state["sides"]["sapphire"]["souls"] == 10000


def test_teams_swap_sides_between_games():
    g1 = game(1000, 100, 8)
    desk = [obs(1008 + i, None, in_game=False) for i in range(30)]
    swapped = {"match_id": 112714806, "names": ("MELEE CREEPS", "NEW LEGACY")}
    g2 = game(1038, 35, 8, **swapped) + game(1046, 43, 6, dead={("left", 0)}, **swapped)
    engine, ticks = run(g1 + desk + g2)
    m = engine.match
    assert m.match_id == 112714806
    assert m.team_ids == {"amber": "cloud9", "sapphire": "new-legacy"}
    assert m.side_status == "confirmed"
    d = deaths(engine)
    assert len(d) == 1 and d[0].affected_team_id == "cloud9" and d[0].team_id == "new-legacy"
    assert m.kills == {"amber": 0, "sapphire": 1}  # counters restarted with the new game
    assert sum(t.new_match for t in ticks) == 2


def test_registry_disagreement_is_reported_not_hidden():
    wrong = FakeRegistry(
        games={
            112691800: {
                "amber_team": "cloud9",
                "sapphire_team": "new-legacy",
                "series_id": "s",
                "game_number": 1,
            }
        },
        aliases=REGISTRY.aliases,
    )
    engine, _ = run(game(1000, 100, 10), registry=wrong)
    m = engine.match
    assert m.side_status == "conflict"
    assert m.team_ids["amber"] == "new-legacy"  # what the broadcast draws next to the bar
    assert m.side_evidence["registry"] == {"amber": "cloud9", "sapphire": "new-legacy"}


def test_replay_segment_creates_no_events_and_keeps_state():
    live = game(1000, 600, 6)
    replay = game(1006, 560, 15, dead={("left", 1)}, souls=(3000, 4000))
    back = game(1021, 621, 5)
    engine, ticks = run(live + replay + back)
    assert deaths(engine) == []
    assert all(t.clock.game_time_s is None for t in ticks[6:21])
    assert ticks[-1].clock.game_time_s == 625
    assert ticks[-1].state["sides"]["amber"]["souls"] == 10000


def test_replay_of_a_finished_game_is_not_a_new_match():
    g1 = game(1000, 1500, 8)
    g2 = game(1100, 5, 8, match_id=112714806, names=("MELEE CREEPS", "NEW LEGACY"))
    highlight = game(1200, 900, 12, match_id=112691800)
    engine, _ = run(g1 + g2 + highlight)
    assert engine.match.match_id == 112714806


def test_misread_values_do_not_reach_the_state():
    stream = game(1000, 100, 5)
    stream.append(obs(1005, 105, souls=(910000, 12000)))  # one absurd total
    stream.append(obs(1006, 705, clock_text="11:45"))  # one absurd clock
    stream += game(1007, 107, 3)
    engine, ticks = run(stream)
    assert ticks[5].state["sides"]["amber"]["souls"] == 10000
    assert ticks[6].clock.game_time_s is None
    assert ticks[-1].clock.game_time_s == 109


def test_unknown_match_id_needs_more_evidence_and_misreads_are_ignored():
    stream = game(1000, 100, 3) + [obs(1003, 103, match_id=12691800)] + game(1004, 104, 3)
    engine, _ = run(stream)
    assert engine.match.match_id == 112691800


def test_interruption_marks_kills_incomplete_and_recovers():
    stream = game(1000, 100, 6) + game(1100, 200, 6, dead={("right", 4)})
    engine, ticks = run(stream)
    m = engine.match
    assert not m.kills_complete
    assert ticks[-1].features["amber_kills"] is None  # unknown, not zero
    # 10k shown, boxes of 1666 (sum 9996-10596): the middle of the overlap (D44)
    assert ticks[-1].features["amber_souls"] == 10298.0
    assert ticks[-1].features["sapphire_alive"] == 5.0  # the state itself recovered
    d = deaths(engine)
    assert len(d) == 1 and d[0].status == "uncertain"


def test_joining_mid_game_does_not_claim_complete_kills():
    engine, ticks = run(game(1000, 900, 6))
    assert not engine.match.kills_complete
    assert ticks[-1].features["sapphire_kills"] is None


def test_pause_keeps_the_game_and_reports_it():
    stream = game(1000, 100, 4) + [obs(1004 + i, 103) for i in range(8)] + game(1012, 104, 3)
    engine, ticks = run(stream)
    assert ticks[10].phase == "paused"
    assert ticks[-1].phase == "in_game" and ticks[-1].clock.game_time_s == 106


def test_same_stream_gives_same_event_ids():
    stream = game(1000, 100, 5) + game(1005, 105, 6, dead={("left", 3), ("right", 1)})
    a, _ = run(stream)
    b, _ = run(stream)
    assert [e.event_id for e in a.match.events] == [e.event_id for e in b.match.events]
    assert len({e.event_id for e in a.match.events}) == len(a.match.events)


def test_voiding_correction_removes_the_kill():
    stream = game(1000, 100, 5) + game(1005, 105, 6, dead={("left", 3)})
    first, _ = run(stream)
    event_id = deaths(first)[0].event_id
    corrected, _ = run(
        stream, corrections=[{"kind": "void_event", "payload": {"event_id": event_id}}]
    )
    assert deaths(corrected)[0].status == "voided"
    assert corrected.match.kills == {"amber": 0, "sapphire": 0}


def test_no_hud_means_no_state():
    engine, ticks = run([obs(i, None, in_game=False) for i in range(5)])
    assert engine.match is None
    assert ticks[-1].phase == "unknown" and ticks[-1].features is None


def scoreboard(v, match_id=112691800, winner_screen="right", left="amber", names=None):
    o = obs(v, None, in_game=False)
    right = "sapphire" if left == "amber" else "amber"
    o.postgame = {
        "winner_screen": winner_screen,
        "match_id": match_id,
        "game_time_s": 1704,
        "names": names or {"left": "New Legacy", "right": "Melee Creeps"},
        "kills": {"left": 15, "right": 32},
        "faction": {"left": left, "right": right},
    }
    return o


def test_scoreboard_gives_match_end_and_winner_once():
    stream = game(1000, 1690, 8) + [scoreboard(1020 + 2 * i) for i in range(4)]
    engine, ticks = run(stream)
    ends = [e for e in engine.match.events if e.type == "match_end"]
    assert len(ends) == 1
    assert ends[0].side == "sapphire" and ends[0].team_id == "cloud9"
    assert ends[0].affected_team_id == "new-legacy" and ends[0].game_time_s == 1704
    assert ends[0].evidence["scoreboard_kills"] == {"amber": 15, "sapphire": 32}
    assert engine.match.winner == "sapphire"
    assert ticks[-1].phase == "post_game" and ticks[-1].state["winner"] == "sapphire"


def test_single_scoreboard_read_is_not_enough():
    engine, _ = run(game(1000, 1690, 8) + [scoreboard(1020)])
    assert engine.match.winner is None


def test_scoreboard_of_another_match_is_ignored():
    engine, _ = run(
        game(1000, 1690, 8) + [scoreboard(1020 + i, match_id=999999999) for i in range(3)]
    )
    assert engine.match.winner is None


def test_scoreboard_winner_follows_colour_not_half():
    # The winning half is on the right but drawn in amber's colour.
    stream = game(1000, 1690, 8) + [
        scoreboard(1020 + i, left="sapphire", names={"left": "Melee Creeps", "right": "New Legacy"})
        for i in range(3)
    ]
    engine, _ = run(stream)
    assert engine.match.winner == "amber"


def test_scoreboard_name_that_contradicts_the_side_is_uncertain():
    stream = game(1000, 1690, 8) + [
        scoreboard(1020 + i, names={"left": "Melee Creeps", "right": "New Legacy"})
        for i in range(3)
    ]
    engine, _ = run(stream)
    end = next(e for e in engine.match.events if e.type == "match_end")
    assert end.status == "uncertain" and end.evidence["winner_name_matches_side"] is False
