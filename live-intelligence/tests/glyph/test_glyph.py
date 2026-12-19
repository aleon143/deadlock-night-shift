"""Offline tests of the glyph reader on crops committed under `fixtures/`.

The fixtures are field crops (1080p, lossless PNG) from game 3 of VOD kSoLtekXbKk, which the
committed model was not trained on. Each expected text was checked by eye."""

from __future__ import annotations

from importlib import resources
from pathlib import Path

import cv2
import numpy as np
import pytest

from dlns_live.tools.train_glyph import align, expected_text, to_720p
from dlns_live.vision import glyph as G
from dlns_live.vision.parse import parse_clock, parse_player_souls, parse_team_souls
from dlns_live.vision.reader import EMPTY, Reading

FIXTURES = Path(__file__).parent / "fixtures"

# (file, kind as read_hud sends it, text on screen)
READABLE = [
    ("clock_a", "clock", "1:45"),
    ("clock_b", "clock", "19:09"),
    ("team_amber", "team_souls:amber", "23k"),
    ("team_sapphire", "team_souls:sapphire", "143k"),
    ("player_amber_raw", "player_souls:amber", "600"),  # Apple Vision read this one as 9.0k
    ("player_amber_decimal", "player_souls:amber", "1.8k"),
    ("player_sapphire_decimal", "player_souls:sapphire", "4.1k"),  # point under the 1's flag
    ("player_sapphire_thousands", "player_souls:sapphire", "14k"),
    ("player_amber_thousands", "player_souls:amber", "10k"),
    ("player_highlight", "player_souls:amber", "4.9k"),  # dark text on the teal highlight
]
# Crops with no plate, a faded (dead player) plate, or a plate behind an overlay.
UNREADABLE = [
    ("player_no_plate", "player_souls:amber"),
    ("player_faded", "player_souls:amber"),
    ("player_occluded", "player_souls:amber"),
]


def load(name: str) -> np.ndarray:
    image = cv2.imread(str(FIXTURES / f"{name}.png"))
    assert image is not None, name
    return image


@pytest.fixture(scope="module")
def reader() -> G.GlyphReader:
    return G.GlyphReader.load_default()


@pytest.mark.parametrize(("name", "kind", "text"), READABLE)
def test_reads_fixture(reader, name, kind, text):
    reading = reader.read([load(name)], [kind])[0]
    assert reading.text == text
    assert reading.confidence >= 0.9


@pytest.mark.parametrize(("name", "kind"), UNREADABLE)
def test_rejects_unreadable_fixture(reader, name, kind):
    assert reader.read([load(name)], [kind])[0] == EMPTY


@pytest.mark.parametrize(("name", "kind", "text"), READABLE)
def test_720p_round_trip_is_never_wrong(reader, name, kind, text):
    """A lower-resolution source may cost confidence, but must not produce another value."""
    reading = reader.read([to_720p(load(name))], [kind])[0]
    assert reading.text in (text, "")


def test_batch_keeps_order_and_skips_unsupported_kinds(reader):
    crops = [load(name) for name, _, _ in READABLE]
    kinds = [kind for _, kind, _ in READABLE]
    static = np.zeros((26, 230, 3), dtype=np.uint8)
    out = reader.read([static, *crops, static], ["match_id", *kinds, "team_name"])
    assert out[0] == EMPTY and out[-1] == EMPTY
    assert [r.text for r in out[1:-1]] == [text for _, _, text in READABLE]
    single = [reader.read([c], [k])[0] for c, k in zip(crops, kinds, strict=True)]
    assert out[1:-1] == single  # a reading does not depend on what else is in the batch


def test_faction_in_kind_is_not_needed(reader):
    """The polarity comes from the pixels, so a missing faction does not matter."""
    for name, kind, text in READABLE:
        family = kind.split(":")[0]
        assert reader.read([load(name)], [f"{family}:None"])[0].text == text


def test_without_kinds_everything_is_empty(reader):
    assert reader.read([load("clock_a")]) == [EMPTY]
    assert reader.read([], []) == []


def test_output_parses(reader):
    parsers = {
        "clock": parse_clock,
        "team_souls": parse_team_souls,
        "player_souls": parse_player_souls,
    }
    values = {
        name: parsers[kind.split(":")[0]](reader.read([load(name)], [kind])[0].text)
        for name, kind, _ in READABLE
    }
    assert values["clock_b"] == 19 * 60 + 9
    assert values["team_sapphire"] == 143000
    assert values["player_amber_raw"] == 600
    assert values["player_sapphire_decimal"] == 4100
    assert values["player_amber_thousands"] == 10000


def test_garbage_is_rejected(reader):
    rng = np.random.default_rng(0)
    crops = [
        np.zeros((27, 56, 3), dtype=np.uint8),
        np.full((27, 56, 3), 255, dtype=np.uint8),
        rng.integers(0, 256, (27, 56, 3), dtype=np.uint8),
        rng.integers(0, 256, (32, 96, 3), dtype=np.uint8),
        np.zeros((5, 5, 3), dtype=np.uint8),  # smaller than the field
        np.zeros((0, 0, 3), dtype=np.uint8),
    ]
    kinds = ["player_souls:amber", "player_souls:sapphire", "player_souls:amber", "clock"]
    kinds += ["team_souls:amber", "clock"]
    assert reader.read(crops, kinds) == [EMPTY] * len(crops)


def test_min_confidence_rejects(reader):
    strict = G.GlyphReader(reader.model, min_confidence=1.1)
    assert strict.read([load("clock_a")], ["clock"]) == [EMPTY]


def test_reader_is_deterministic(reader):
    crops = [load(name) for name, _, _ in READABLE]
    kinds = [kind for _, kind, _ in READABLE]
    assert reader.read(crops, kinds) == G.GlyphReader.load_default().read(crops, kinds)


def test_model_file_is_small_and_plain():
    path = resources.files("dlns_live.vision").joinpath(G.MODEL_FILE)
    with resources.as_file(path) as p:
        assert p.stat().st_size < 2 * 1024 * 1024
        with np.load(p, allow_pickle=False) as data:
            assert str(data["classes"]) == G.CLASSES
            assert data["w1"].shape[0] == G.N_FEATURES


@pytest.mark.parametrize(
    ("chars", "family", "text"),
    [
        ("9:32", "clock", "9:32"),
        ("112:05", "clock", "112:05"),
        ("932", "clock", None),
        ("38", "team_souls", "38k"),
        ("128", "team_souls", "128k"),
        ("1284", "team_souls", None),
        ("600", "player_souls", "600"),
        ("8.1", "player_souls", "8.1k"),
        ("14", "player_souls", "14k"),
        ("14kk", "player_souls", "14k"),
        ("8", "player_souls", None),
        ("8.", "player_souls", None),
        ("14.2", "player_souls", None),
    ],
)
def test_canonical(chars, family, text):
    assert G.canonical(chars, family) == text


def test_expected_text_matches_hud_rounding():
    assert expected_text("clock", 572) == "9:32"
    assert expected_text("team_souls", 36999) == "36k"
    assert expected_text("player_souls", 600) == "600"
    assert expected_text("player_souls", 8499) == "8.4k"
    assert expected_text("player_souls", 14900) == "14k"


def _scores(rows: dict[int, dict[int, float]], n: int) -> np.ndarray:
    scores = np.full((n, 4), 1e-6)
    for k, symbols in rows.items():
        for symbol, p in symbols.items():
            scores[k, symbol] = p
    return scores


def test_search_prefers_whole_glyph_over_its_halves():
    # Pieces: "1", left half of "0", right half of "0", suffix.
    spans = [(0, 1), (1, 2), (2, 3), (1, 3), (3, 4)]
    scores = _scores(
        {
            0: {G.SYM_DIGIT: 0.99},
            1: {G.SYM_DIGIT: 0.4},  # half a zero looks a little like a 1
            2: {G.SYM_DIGIT: 0.4},
            3: {G.SYM_DIGIT: 0.98},  # the union is a clear 0
            4: {G.SYM_NOISE: 0.97},
        },
        len(spans),
    )
    weakest, path = G.search(4, spans, scores, G.GRAMMARS["team_souls"])
    assert [k for k, _ in path] == [0, 3, 4]
    assert weakest == pytest.approx(0.97)


def test_search_rejects_shapes_outside_the_grammar():
    spans = [(0, 1), (1, 2)]
    # A digit then a point, nothing after: not a player souls value.
    scores = _scores({0: {G.SYM_DIGIT: 0.99}, 1: {G.SYM_DOT: 0.99}}, 2)
    weakest, _ = G.search(2, spans, scores, G.GRAMMARS["player_souls"])
    assert weakest < 0.01  # only by calling the point a digit, which is improbable
    # One piece cannot be a clock at all: no path.
    one = _scores({0: {G.SYM_DIGIT: 0.99}}, 1)
    assert G.search(1, [(0, 1)], one, G.GRAMMARS["clock"]) == (0.0, [])
    # Noise between digits is not allowed either.
    spans = [(0, 1), (1, 2), (2, 3)]
    scores = _scores({0: {G.SYM_DIGIT: 0.99}, 1: {G.SYM_NOISE: 0.99}, 2: {G.SYM_DIGIT: 0.99}}, 3)
    weakest, path = G.search(3, spans, scores, G.GRAMMARS["team_souls"])
    assert weakest < 0.01  # only by calling the last digit noise, which is improbable


def test_forced_alignment_recovers_the_label(reader):
    field = G.field_ink(load("team_sapphire"), G.SPECS["team_souls"])
    assert field is not None
    pieces = G.split_pieces(field)
    assert pieces is not None
    hit = align(pieces, "143k", reader.model.predict_proba(pieces.features))
    assert hit is not None and hit[0] > 0.9
    digits = [G.CLASSES[c] for _, c in hit[1] if G.CLASSES[c] != "k"]
    assert digits == ["1", "4", "3"]
    wrong = align(pieces, "148k", reader.model.predict_proba(pieces.features))
    assert wrong is None or wrong[0] < 0.1


class FakeFallback:
    name = "fake"

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def read(self, crops, kinds=None):
        self.calls.append(list(kinds))
        return [Reading(f"fallback:{k}", 0.5) for k in kinds]


def test_hybrid_sends_only_unsupported_kinds_in_one_call(reader):
    fallback = FakeFallback()
    hybrid = G.HybridReader(reader, fallback)
    crops = [load("clock_a"), load("player_faded"), np.zeros((26, 230, 3), np.uint8)]
    crops += [np.zeros((38, 390, 3), np.uint8)] * 2
    kinds = ["clock", "player_souls:amber", "match_id", "team_name", "team_name"]
    out = hybrid.read(crops, kinds)
    assert fallback.calls == [["match_id", "team_name", "team_name"]]
    assert out[0].text == "1:45"
    assert out[1] == EMPTY  # rejected fields stay rejected by default
    assert [r.text for r in out[2:]] == ["fallback:match_id"] + ["fallback:team_name"] * 2


def test_hybrid_makes_no_call_when_glyph_reads_everything(reader):
    fallback = FakeFallback()
    hybrid = G.HybridReader(reader, fallback, min_confidence=0.9, fallback_rejected=True)
    out = hybrid.read([load("clock_a"), load("team_amber")], ["clock", "team_souls:amber"])
    assert [r.text for r in out] == ["1:45", "23k"]
    assert fallback.calls == []


def test_hybrid_can_retry_rejected_fields(reader):
    fallback = FakeFallback()
    hybrid = G.HybridReader(reader, fallback, min_confidence=0.9, fallback_rejected=True)
    out = hybrid.read(
        [load("player_faded"), load("clock_a"), load("player_no_plate")],
        ["player_souls:amber", "clock", "player_souls:amber"],
    )
    assert fallback.calls == [["player_souls:amber", "player_souls:amber"]]
    assert out[1].text == "1:45"
    assert out[0].text == "fallback:player_souls:amber"


def test_hybrid_threshold_blanks_low_confidence_without_fallback(reader):
    fallback = FakeFallback()
    hybrid = G.HybridReader(reader, fallback, min_confidence=1.1)
    assert hybrid.read([load("clock_a")], ["clock"]) == [EMPTY]
    assert fallback.calls == []
