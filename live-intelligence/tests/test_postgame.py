import numpy as np

from dlns_live.vision.postgame import parse_postgame


def band(left_bgr=(40, 170, 220), right_bgr=(230, 120, 70)):
    img = np.zeros((160, 1720, 3), dtype=np.uint8)
    img[25:65, 698:753] = left_bgr  # where the left kills number is drawn
    img[22:64, 968:1028] = right_bgr
    return img


ITEMS = [
    ("New Legacy", 134, 7, 188, 36),
    ("DEFEAT", 132, 42, 78, 20),
    ("NET WORTH", 565, 10, 85, 12),
    ("151.5K", 555, 30, 100, 30),
    ("KILLS", 710, 3, 35, 15),
    ("15", 698, 25, 55, 40),
    ("GAME TIME", 810, 0, 102, 13),
    ("28:24", 817, 20, 88, 30),
    ("MATCH 112691800", 798, 63, 127, 15),
    ("KILLS", 980, 5, 35, 12),
    ("32", 968, 22, 60, 42),
    ("NET WORTH", 1080, 10, 85, 12),
    ("191.9K", 1075, 30, 92, 32),
    ("Melee Creeps", 1374, 3, 211, 38),
    ("VICTORY", 1492, 42, 93, 23),
]


def test_parses_the_header():
    out = parse_postgame(ITEMS, band())
    assert out["winner_screen"] == "right" and out["match_id"] == 112691800
    assert out["game_time_s"] == 1704
    assert out["kills"] == {"left": 15, "right": 32}
    assert out["net_worth"] == {"left": 151500, "right": 191900}
    assert out["names"] == {"left": "New Legacy", "right": "Melee Creeps"}
    assert out["faction"] == {"left": "amber", "right": "sapphire"}


def test_faction_comes_from_colour():
    out = parse_postgame(ITEMS, band(left_bgr=(230, 120, 70), right_bgr=(40, 170, 220)))
    assert out["faction"] == {"left": "sapphire", "right": "amber"}


def test_not_a_scoreboard_without_both_verdicts():
    assert parse_postgame([i for i in ITEMS if i[0] != "DEFEAT"], band()) is None
    assert parse_postgame([("PUCKETT", 100, 100, 80, 20)], band()) is None


def test_the_logo_beside_the_name_is_not_the_name():
    """Week 55: the Lowkey W logo was read as "KV" or "LKW" and replaced the team's name, so a
    game they won would have ended as uncertain."""
    logo = ("KV", 1598, 4, 70, 62)
    for items in (ITEMS + [logo], [logo] + ITEMS):
        assert parse_postgame(items, band())["names"]["right"] == "Melee Creeps"
    left_logo = ("LEV", 65, 2, 45, 60)
    assert parse_postgame(ITEMS + [left_logo], band())["names"]["left"] == "New Legacy"


def test_text_under_the_header_is_not_part_of_it():
    """The hero portraits start under the header; one was read as the digit 1, which replaced
    the winner's kills and took the faction from the portrait's colours."""
    img = band()
    img[97:160, 660:730] = (230, 120, 70)
    out = parse_postgame([*ITEMS, ("1", 660, 97, 70, 63)], img)
    assert out["kills"] == {"left": 15, "right": 32}
    assert out["faction"] == {"left": "amber", "right": "sapphire"}
