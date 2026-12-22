"""The text readers used where Apple Vision does not exist, on crops from broadcasts."""

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

from dlns_live import run
from dlns_live.vision.parse import normalize_name, parse_match_id
from dlns_live.vision.postgame import BAND
from dlns_live.vision.rapid import RapidPostGameReader, RapidReader

HERE = Path(__file__).parent / "fixtures"


def image(name):
    return cv2.imread(str(HERE / name))


@pytest.mark.parametrize("match_id", [109111762, 100521177, 85214988])
def test_match_ids_keep_their_repeated_digits(match_id):
    (r,) = RapidReader().read([image(f"id_{match_id}.png")], ["match_id"])
    assert parse_match_id(r.text) == match_id and r.confidence == 1.0


def test_team_names_and_empty_crops_keep_their_order():
    crops = [image("name_left_109111762.png"), np.zeros((26, 230, 3), np.uint8),
             image("name_right_109111762.png")]  # fmt: skip
    left, none, right = RapidReader().read(crops, ["team_name", "match_id", "team_name"])
    assert normalize_name(left.text) == "leviathan"
    assert normalize_name(right.text) == "buffenjoyers"
    assert parse_match_id(none.text) is None


def test_an_unsure_match_id_is_no_evidence(monkeypatch):
    from dlns_live.engine.engine import ID_MIN_CONFIDENCE
    from dlns_live.vision import rapid

    monkeypatch.setattr(rapid, "ID_SURE", 1.1)
    (r,) = RapidReader().read([image("id_109111762.png")], ["match_id"])
    assert r.text and r.confidence < ID_MIN_CONFIDENCE


def test_the_scoreboard_is_read_whole():
    x0, y0, x1, y1 = BAND
    frame = np.zeros((1080, 1920, 3), np.uint8)
    assert RapidPostGameReader().read(frame) is None
    frame[y0:y1, x0:x1] = image("scoreboard_85234319.png")
    assert RapidPostGameReader().read(frame) == {
        "winner_screen": "left",
        "match_id": 85234319,
        "game_time_s": 2109,
        "names": {"left": "Leviathan", "right": "Lowkey W"},
        "kills": {"left": 39, "right": 18},
        "net_worth": {"left": 228900, "right": 190100},
        "faction": {"left": "amber", "right": "sapphire"},
    }


def test_each_system_gets_a_reader_it_can_run(monkeypatch):
    monkeypatch.setattr("sys.platform", "win32")
    assert run.default_reader() == "portable"
    monkeypatch.setattr("sys.platform", "darwin")
    assert run.default_reader() == "hybrid"
    assert isinstance(run.build_reader("portable").fallback, RapidReader)
    assert isinstance(run.load_postgame("portable"), RapidPostGameReader)
    assert run.load_postgame("glyph") is None


def test_apples_reader_elsewhere_fails_with_instructions(monkeypatch):
    monkeypatch.setitem(sys.modules, "ocrmac", None)
    with pytest.raises(SystemExit, match="--reader portable"):
        run.build_reader("hybrid")


def test_the_models_are_loaded_before_the_show():
    """RapidOCR loads them at first use, so a missing one passed `--check` (Claude r5 #2)."""
    ocr = RapidReader()._ocr
    assert ocr.text_rec is not None and ocr.text_det is not None
