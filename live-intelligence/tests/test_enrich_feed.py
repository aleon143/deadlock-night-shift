"""`tools.enrich` attaches cached feed crops only when the fingerprint recorded with the crops
equals the scan's (review extras-r2 #18)."""

from __future__ import annotations

import json

import pytest

from dlns_live import config
from dlns_live.tools import enrich, eval_killfeed

MATCH = 112691800  # any game in `eval_killfeed.GAMES`


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(eval_killfeed, "DATA_ROOT", tmp_path)
    scan = tmp_path / "scans" / "s"
    scan.mkdir(parents=True)
    (scan / "source.json").write_text(json.dumps({"fingerprint": "scanfp"}))
    feed = tmp_path / "killfeed" / str(MATCH)
    feed.mkdir(parents=True)
    return scan, feed


def _index(feed, **extra):
    frames = [{"video_time_s": 10.0, "game_time_s": 3.0, "file": "000010.0.png"}]
    (feed / "index.json").write_text(json.dumps({"box": [0, 200, 480, 700], "frames": frames,
                                                 **extra}))  # fmt: skip


def test_crops_with_the_scans_fingerprint_are_used(data):
    scan, feed = data
    _index(feed, source_fingerprint="scanfp")
    assert list(enrich._feed_crops(scan)) == [10.0]


def test_crops_of_another_recording_are_not_used(data):
    scan, feed = data
    _index(feed, source_fingerprint="otherfp")
    assert enrich._feed_crops(scan) == {}


def test_index_without_fingerprint_is_refused_unless_overridden(data):
    scan, feed = data
    _index(feed)
    with pytest.raises(SystemExit, match="records no source fingerprint"):
        enrich._feed_crops(scan)
    # The override falls back to the video on disk; there is none here, so nothing attaches.
    assert enrich._feed_crops(scan, allow_unfingerprinted=True) == {}


def test_verified_sidecar_ties_an_old_index(data):
    scan, feed = data
    _index(feed)
    (feed / eval_killfeed.SOURCE_SIDECAR).write_text(json.dumps({"fingerprint": "scanfp"}))
    assert list(enrich._feed_crops(scan)) == [10.0]
