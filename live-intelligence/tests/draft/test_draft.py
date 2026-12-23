"""Draft panel reader. Synthetic frames (`label_source = synthetic`): they test the logic
(geometry, mirroring, scaling, uniqueness, faction tiles), not real-footage accuracy, which
is in docs/readers/draft.md."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from dlns_live.vision import draft as D

HEROES = list(range(1, 21))


def _card(seed: int) -> np.ndarray:
    """A 280x380 BGRA card with smooth random structure (template matching needs texture
    at the coarse resolution too)."""
    rng = np.random.default_rng(seed)
    small = rng.integers(0, 255, size=(19, 14, 3), dtype=np.uint8)
    img = cv2.resize(small, (280, 380), interpolation=cv2.INTER_CUBIC)
    img = cv2.GaussianBlur(img, (0, 0), 3)
    alpha = np.full((380, 280, 1), 255, np.uint8)
    return np.concatenate([img, alpha], axis=2)


@pytest.fixture(scope="module")
def cards(tmp_path_factory):
    root = tmp_path_factory.mktemp("cards")
    for h in HEROES:
        (root / str(h)).mkdir()
        cv2.imwrite(str(root / str(h) / "card.webp"), _card(h), [cv2.IMWRITE_WEBP_QUALITY, 101])
    return root


@pytest.fixture(scope="module")
def matcher(cards):
    return D.HeroMatcher.from_dir(cards)


def _place(frame, card_bgr, box, scale, mirror, dx, dy, gray=False):
    x0, y0, x1, y1 = box
    im = cv2.resize(card_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    if mirror:
        im = im[:, ::-1]
    if gray:
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        im = cv2.cvtColor((g * 0.6).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    frame[y0:y1, x0:x1] = im[dy : dy + (y1 - y0), dx : dx + (x1 - x0)]


def _panel(geo=D.DLNS_2026_DRAFT):
    frame = np.zeros((1080, 1920, 3), np.uint8)
    teal = cv2.cvtColor(np.uint8([[[95, 230, 60]]]), cv2.COLOR_HSV2BGR)[0, 0]
    frame[740:1060, 40:1880] = teal
    x0, y0, x1, y1 = geo.logo
    frame[y0:y1, x0:x1] = 5
    gold = cv2.cvtColor(np.uint8([[[22, 200, 200]]]), cv2.COLOR_HSV2BGR)[0, 0]
    for k in range(6):  # vertical gold strokes, like lettering
        frame[y0 + 10 : y1 - 10, x0 + 15 + k * 36 : x0 + 25 + k * 36] = gold
    return frame


def _tile(frame, x, geo, faction):
    hsv = {"amber": (32, 80, 103), "sapphire": (103, 188, 97)}[faction]
    bgr = cv2.cvtColor(np.uint8([[hsv]]), cv2.COLOR_HSV2BGR)[0, 0]
    frame[geo.tile_y[0] - 2 : geo.tile_y[1] + 2, x : x + geo.pick_w] = bgr


def _draft_frame(picks, bans, factions=("sapphire", "amber"), filled=16):
    geo = D.DLNS_2026_DRAFT
    frame = _panel(geo)
    k = 0
    for side, faction in zip(D.SCREENS, factions, strict=True):
        for i, x in enumerate(geo.pick_x[side]):
            if k < filled:
                card = _card(picks[side][i])[:, :, :3]
                box = (x, geo.pick_y[0], x + geo.pick_w, geo.pick_y[1])
                _place(frame, card, box, 0.68, mirror=(i % 2 == 1), dx=30, dy=20)
                _tile(frame, x, geo, faction)
            k += 1
        for i, box in enumerate(geo.ban_boxes[side]):
            if k < filled:
                card = _card(bans[side][i])[:, :, :3]
                _place(frame, card, box, 0.28, mirror=False, dx=5, dy=8, gray=True)
            k += 1
    return frame


PICKS = {"left": [1, 2, 3, 4, 5, 6], "right": [7, 8, 9, 10, 11, 12]}
BANS = {"left": [13, 14], "right": [15, 16]}


def test_reads_full_panel_with_mirrored_and_dimmed_cards(matcher):
    state = D.read_draft(_draft_frame(PICKS, BANS), "dlns_2026", matcher=matcher)
    assert state is not None
    assert state.screen_picks == PICKS
    assert state.screen_bans == BANS
    assert state.faction_of_screen == {"left": "sapphire", "right": "amber"}
    assert state.picks == {"sapphire": PICKS["left"], "amber": PICKS["right"]}
    assert state.bans == {"sapphire": BANS["left"], "amber": BANS["right"]}
    assert state.complete
    assert 0 < state.confidence <= 1


def test_empty_slots_are_none_and_not_complete(matcher):
    state = D.read_draft(_draft_frame(PICKS, BANS, filled=5), "dlns_2026", matcher=matcher)
    assert state is not None
    assert state.screen_picks["left"][:5] == PICKS["left"][:5]
    assert state.screen_picks["right"] == [None] * 6
    assert state.screen_bans["left"] == [None, None]
    assert not state.complete


def test_factions_unknown_until_a_tile_is_coloured(matcher):
    frame = _draft_frame(PICKS, BANS)
    geo = D.DLNS_2026_DRAFT
    teal = cv2.cvtColor(np.uint8([[[95, 239, 64]]]), cv2.COLOR_HSV2BGR)[0, 0]
    frame[geo.tile_y[0] - 2 : geo.tile_y[1] + 2, :] = teal
    state = D.read_draft(frame, "dlns_2026", matcher=matcher)
    assert state is not None
    assert state.faction_of_screen == {"left": None, "right": None}
    assert state.picks == {} and state.bans == {}
    assert state.screen_picks == PICKS  # still read, keyed by screen side


def test_one_coloured_side_implies_the_other(matcher):
    frame = _draft_frame(PICKS, BANS, factions=("amber", "amber"))
    geo = D.DLNS_2026_DRAFT
    teal = cv2.cvtColor(np.uint8([[[95, 239, 64]]]), cv2.COLOR_HSV2BGR)[0, 0]
    frame[geo.tile_y[0] - 2 : geo.tile_y[1] + 2, 1100:1900] = teal
    state = D.read_draft(frame, "dlns_2026", matcher=matcher)
    assert state is not None
    assert state.faction_of_screen == {"left": "amber", "right": "sapphire"}


def test_no_panel_returns_none(matcher):
    frame = np.full((1080, 1920, 3), 90, np.uint8)
    assert D.read_draft(frame, "dlns_2026", matcher=matcher) is None
    assert D.panel_present(frame) < 0.5


def test_unknown_layout_returns_none(matcher):
    assert D.read_draft(_draft_frame(PICKS, BANS), "no_such_layout", matcher=matcher) is None


def test_assignment_never_repeats_a_hero():
    rows = [{1: 0.9, 2: 0.8}, {1: 0.95, 2: 0.3}, None]
    assert D._assign(rows, [1, 2]) == [2, 1, None]


def test_exemplars_round_trip_and_win_over_assets(tmp_path, matcher):
    geo = D.DLNS_2026_DRAFT
    frame = _draft_frame(PICKS, BANS)
    x = geo.pick_x["left"][0]
    crop = frame[geo.pick_y[0] : geo.pick_y[1], x : x + geo.pick_w]
    path = tmp_path / "ex.npz"
    D.save_exemplars(path, {"pick": [(20, D.exemplar_from_crop(crop))], "ban": []})
    ex = D.load_exemplars(path)
    assert [h for h, _ in ex["pick"]] == [20] and ex["ban"] == []
    m = D.HeroMatcher(dict(matcher._cards), ex)
    scores = m.scores(crop, "pick")
    assert scores[20] > 0.95  # the exemplar is this very crop
    # The exemplar also matches the same art mirrored (the other panel shows it flipped).
    assert m.scores(np.ascontiguousarray(crop[:, ::-1]), "pick")[20] > 0.95
