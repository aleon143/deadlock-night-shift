"""The raw archive: round trip, immutability and atomic writes."""

import gzip
from pathlib import Path

import pytest

from dlns.ingest import archive as archive_module
from dlns.ingest.archive import Archive


def test_write_then_read_round_trips(archive: Archive) -> None:
    assert not archive.has(152324662)
    assert archive.write(152324662, b'{"match_info": {}}') is True
    assert archive.has(152324662)
    assert archive.read(152324662) == b'{"match_info": {}}'
    assert archive.path_for(152324662).name == "152324662.json.gz"


def test_files_are_plain_gzip(archive: Archive) -> None:
    archive.write(1, b"payload")
    assert gzip.decompress(archive.path_for(1).read_bytes()) == b"payload"


def test_same_payload_gives_same_bytes(tmp_path: Path) -> None:
    first, second = Archive(tmp_path / "a"), Archive(tmp_path / "b")
    first.write(1, b"payload")
    second.write(1, b"payload")
    assert first.path_for(1).read_bytes() == second.path_for(1).read_bytes()


def test_an_archived_match_is_never_overwritten(archive: Archive) -> None:
    archive.write(1, b"first")
    assert archive.write(1, b"second") is False
    assert archive.read(1) == b"first"


def test_lost_race_keeps_the_existing_file(
    archive: Archive, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another writer creates the file between the existence check and the link."""
    archive.write(1, b"winner")
    monkeypatch.setattr(Path, "exists", lambda _self: False)
    assert archive.write(1, b"loser") is False
    assert archive.read(1) == b"winner"
    assert list(archive.root.iterdir()) == [archive.path_for(1)]


def test_no_temporary_files_are_left(archive: Archive) -> None:
    archive.write(1, b"one")
    archive.write(2, b"two")
    names = sorted(path.name for path in archive.root.iterdir())
    assert names == ["1.json.gz", "2.json.gz"]


def test_failed_write_leaves_nothing_behind(
    archive: Archive, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_link(_src: object, _dst: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(archive_module.os, "link", broken_link)
    with pytest.raises(OSError, match="disk full"):
        archive.write(1, b"payload")
    assert not archive.has(1)
    assert list(archive.root.iterdir()) == []


def test_reading_a_missing_match_raises(archive: Archive) -> None:
    with pytest.raises(FileNotFoundError):
        archive.read(1)


def test_match_ids_must_be_positive(archive: Archive) -> None:
    with pytest.raises(ValueError, match="positive"):
        archive.path_for(-791232009000)
