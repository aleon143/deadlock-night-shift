"""Regression tests for the Codex review of the glyph reader (model-serve r1 findings 1, 10,
11, 12, 18 and cv-engine r3 finding 5)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from dlns_live import config
from dlns_live.tools import train_glyph as T
from dlns_live.vision import glyph as G
from dlns_live.vision.reader import EMPTY, Reading

FIXTURES = Path(__file__).parent / "fixtures"
KINDS = {"clock": "clock", "team": "team_souls:sapphire", "player": "player_souls:amber"}


def load(name: str) -> np.ndarray:
    image = cv2.imread(str(FIXTURES / f"{name}.png"))
    assert image is not None, name
    return image


def all_fixtures() -> list[tuple[np.ndarray, str]]:
    return [
        (cv2.imread(str(p)), KINDS[p.name.split("_")[0]]) for p in sorted(FIXTURES.glob("*.png"))
    ]


# --- finding 1: splits are grouped by match --------------------------------------------------


def test_independent_splits_share_no_match_with_training():
    T.check_splits()
    trained = {T.SPLITS[name].match_id for name in T.TRAIN_SPLITS}
    independent = {s.match_id for s in T.SPLITS.values() if s.role == "independent"}
    assert independent and not trained & independent
    for name, split in T.SPLITS.items():
        if name not in T.TRAIN_SPLITS and split.match_id in trained:
            assert split.role in ("same_match", "repeat"), name


def test_second_showing_of_a_training_match_is_not_independent():
    assert T.SPLITS["g3"].match_id == T.SPLITS["g2"].match_id
    assert T.SPLITS["g3"].role == "repeat"
    wrong = dict(T.SPLITS, g3=T.Split("glyph/g3", 0.0, 1e9, 112714806, "independent"))
    with pytest.raises(ValueError, match="training set"):
        T.check_splits(wrong)


# --- finding 10: the defaults are what runs live ---------------------------------------------


def test_default_threshold_is_the_recommended_one():
    glyph = G.GlyphReader.load_default()
    assert glyph.min_confidence == 0.9
    assert G.GlyphReader(glyph.model).min_confidence == 0.9
    assert G.HybridReader(glyph, None).min_confidence == 0.9
    assert G.GlyphReader.load_default(min_confidence=0.0).min_confidence == 0.0


def test_default_reader_never_returns_a_low_confidence_reading():
    default = G.GlyphReader.load_default()
    everything = G.GlyphReader.load_default(min_confidence=0.0)
    low = 0
    for image, kind in all_fixtures():
        for sigma in (0.0, 0.6, 0.8, 1.0, 1.2, 1.5):
            crop = cv2.GaussianBlur(image, (0, 0), sigma) if sigma else image
            raw = everything.read([crop], [kind])[0]
            got = default.read([crop], [kind])[0]
            if raw.text and raw.confidence < 0.9:
                low += 1
                assert got == EMPTY
            else:
                assert got == raw
    assert low > 0  # the blurred crops do produce doubtful readings, so the test bites


class LowConfidenceGlyph:
    """Stands in for a glyph reader built with threshold 0.0."""

    def read(self, crops, kinds=None):
        return [Reading("54k", 0.0), Reading("12:34", 0.95)]


def test_hybrid_default_blanks_zero_confidence_readings():
    hybrid = G.HybridReader(LowConfidenceGlyph(), None)
    out = hybrid.read([None, None], ["team_souls:amber", "clock"])
    assert out == [EMPTY, Reading("12:34", 0.95)]
    keep_all = G.HybridReader(LowConfidenceGlyph(), None, min_confidence=0.0)
    assert keep_all.read([None, None], ["team_souls:amber", "clock"])[0].text == "54k"


# --- finding 11: a hidden leading digit must not give a confident shorter value --------------


@pytest.mark.parametrize(
    ("name", "kind"),
    [("team_sapphire_occluded", "team_souls:sapphire"), ("clock_b_occluded", "clock")],
)
def test_occluded_fixture_is_rejected(name, kind):
    # 143k with its first 11 columns black read as 43k at 0.9989; 19:09 with its first 37
    # columns black read as 9:09 at 1.0.
    for threshold in (0.0, 0.9):
        reader = G.GlyphReader.load_default(min_confidence=threshold)
        assert reader.read([load(name)], [kind]) == [EMPTY]


@pytest.mark.parametrize(
    ("name", "kind", "text"),
    [
        ("team_sapphire", "team_souls:sapphire", "143k"),
        ("team_amber", "team_souls:amber", "23k"),
        ("clock_b", "clock", "19:09"),
        ("clock_a", "clock", "1:45"),
        ("player_amber_thousands", "player_souls:amber", "10k"),
        ("player_sapphire_thousands", "player_souls:sapphire", "14k"),
    ],
)
def test_sliding_occluder_never_changes_the_value(name, kind, text):
    """Cover the crop from the left and from the right, one column more each time, in black
    and in white: every reading is the true value or nothing."""
    reader = G.GlyphReader.load_default()
    image = load(name)
    for colour in (0, 255):
        for width in range(1, image.shape[1]):
            for side in ("left", "right"):
                crop = image.copy()
                if side == "left":
                    crop[:, :width] = colour
                else:
                    crop[:, -width:] = colour
                got = reader.read([crop], [kind])[0].text
                assert got in (text, ""), (name, colour, side, width, got)


def test_geometry_rules():
    clock, team = G.SPECS["clock"], G.SPECS["team_souls"]
    assert G.geometry_ok(clock, (3.0, 94.0), 29.0, 67.0)
    assert not G.geometry_ok(clock, (3.0, 94.0), 34.0, 67.0)  # off centre: a digit is missing
    assert not G.geometry_ok(clock, (28.5, 94.0), 29.0, 67.0)  # text runs into the plate edge
    assert G.geometry_ok(team, (0.0, 77.0), 6.3, 36.0)  # left-aligned (right side of the HUD)
    assert G.geometry_ok(team, (0.0, 76.0), 34.7, 63.0)  # right-aligned
    assert not G.geometry_ok(team, (0.0, 77.0), 14.0, 36.0)  # neither
    assert not G.geometry_ok(team, (11.0, 76.0), 34.7, 63.0)  # the plate starts too late


@pytest.mark.parametrize(
    ("chars", "family"), [("0", "team_souls"), ("05", "player_souls"), ("043", "team_souls")]
)
def test_souls_never_start_with_zero(chars, family):
    assert G.canonical(chars, family) is None


# --- finding 12: labels are decided inside a split --------------------------------------------


def clock_frames(values: dict[float, int | None]) -> list[list[T.FieldRec]]:
    blank = np.zeros((2, 2, 3), dtype=np.uint8)
    return [[T.FieldRec("s", t, "clock", "clock", blank, v)] for t, v in sorted(values.items())]


def test_first_held_out_observation_cannot_change_a_training_label():
    values = {float(t): t - 928 for t in range(2090, 2110)}
    boundary = 2100.0

    def train_labels(first_held_out: int | None) -> list[str | None]:
        frames = clock_frames({**values, boundary: first_held_out})
        return [f[0].label for f in T.cut_and_label(frames, 0.0, boundary)]

    consistent = train_labels(int(boundary) - 928)
    assert train_labels(None) == consistent
    assert train_labels(5) == consistent
    # The last training frame has no later neighbour inside its split, so it is not trusted.
    assert consistent[-1] is None and consistent[-2] is not None


def test_label_history_restarts_in_every_split():
    # Souls: a long run of 24000 in the training part, then 241 repeated in the test part.
    blank = np.zeros((2, 2, 3), dtype=np.uint8)
    frames = [
        [T.FieldRec("s", float(t), "pl_left_0", "player_souls:amber", blank, v)]
        for t, v in [(t, 24000) for t in range(10)] + [(t, 241) for t in range(10, 20)]
    ]
    whole = T.cut_and_label(frames, 0.0, 100.0)
    assert all(f[0].label is None for f in whole[11:])  # history rejects the fall to 241
    test_part = T.cut_and_label(frames, 10.0, 100.0)
    assert [f[0].label for f in test_part[1:-1]] == ["241"] * 8  # no inherited history
    assert all(f[0].label is None for f in T.cut_and_label(frames, 0.0, 10.0)[-1:])


# --- finding 18: label provenance on every row ------------------------------------------------


def test_accuracy_rows_carry_weak_label_source(capsys):
    blank = np.zeros((2, 2, 3), dtype=np.uint8)
    rec = T.FieldRec("s", 1.0, "clock", "clock", blank, 572, label="9:32")
    rows = T.accuracy_rows([[rec]], [[Reading("9:32", 0.95)]])
    assert rows and {r["label_source"] for r in rows} == {"weak"}
    assert rows[0]["n_right"] == 1
    T.print_rows("t", rows)
    assert "weak" in capsys.readouterr().out
    mixed = [dict(rows[0]), dict(rows[0], label_source="api")]
    with pytest.raises(ValueError, match="mixes label sources"):
        T.print_rows("t", mixed)


# --- cv-engine r3 finding 5: outputs stay inside the project ---------------------------------


def test_train_refuses_an_output_outside_the_project():
    outside = config.PROJECT_ROOT.parent / "data" / "x" / "glyph_model.npz"
    with pytest.raises(ValueError, match="refusing to write"):
        T.main(["train", "--out", str(outside)])
    assert not outside.exists() and not outside.parent.exists()


def test_collect_refuses_an_output_outside_the_project():
    outside = config.PROJECT_ROOT.parent / "data" / "x"
    with pytest.raises(ValueError, match="refusing to write"):
        T.main(["collect", "no-such-video.mp4", "--data", str(outside), "--out", "y"])
    assert not outside.exists()
    with pytest.raises(ValueError, match="refusing to write"):
        T.main(["collect", "no-such-video.mp4", "--out", "../../../../x"])


def test_train_accepts_an_output_inside_the_project(tmp_path, monkeypatch):
    # No data under the given root: training fails later, but not on the path check.
    monkeypatch.setattr(T, "load_split", lambda root, name: [])
    with pytest.raises(AssertionError):
        T.main(
            ["train", "--data", str(tmp_path), "--out", str(tmp_path / "m.npz"), "--rounds", "0"]
        )
    assert not (tmp_path / "m.npz").exists()
