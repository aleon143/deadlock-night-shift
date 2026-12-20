"""Offline tests of tools/refresh_assets.py.

Steam names guard (Codex phase 6 r1 #2): on a checkout without the archive the refresh finds
almost no accounts; it must refuse rather than replace the pinned names with an empty or
shrunken file.

Hero images: the download is driven through a fake client, so the scaling of backgrounds, the
manifest and the "a failure never deletes a file" rule are checked without the network.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from PIL import Image

from dlns.build.heroes import load_pinned_heroes, pinned_image_sources

_SPEC = importlib.util.spec_from_file_location(
    "tools_refresh_assets", Path(__file__).resolve().parents[1] / "tools" / "refresh_assets.py"
)
assert _SPEC is not None
assert _SPEC.loader is not None
ra = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ra
_SPEC.loader.exec_module(ra)

PINNED = {"source": "test", "fetched_at": "2026-12-18T00:00:00Z", "names": {"11": "a", "22": "b"}}


class _NoNetwork:
    """A client that fails the test if the refresh reaches the network."""

    def get(self, *args: Any, **kwargs: Any) -> Any:
        raise AssertionError("the guard must stop the refresh before any request")


@pytest.fixture
def target(tmp_path: Path) -> Path:
    path = tmp_path / "steam_names.json"
    path.write_text(json.dumps(PINNED), encoding="utf-8")
    return path


def _refresh(
    monkeypatch: pytest.MonkeyPatch, target: Path, accounts: list[int], **kwargs: Any
) -> str:
    monkeypatch.setattr(ra, "_account_ids", lambda registry, archive: accounts)
    result: str = ra.refresh_steam_names(
        _NoNetwork(), Path("registry"), Path("archive"), target, **kwargs
    )
    return result


def test_refuses_when_no_account_is_found(monkeypatch: pytest.MonkeyPatch, target: Path) -> None:
    with pytest.raises(ra.RefreshError, match="pull the archive"):
        _refresh(monkeypatch, target, [], allow_shrink=True)
    assert json.loads(target.read_text(encoding="utf-8")) == PINNED


def test_refuses_to_drop_pinned_accounts(monkeypatch: pytest.MonkeyPatch, target: Path) -> None:
    with pytest.raises(ra.RefreshError, match="1 accounts with a pinned name"):
        _refresh(monkeypatch, target, [11, 33])
    assert json.loads(target.read_text(encoding="utf-8")) == PINNED


def test_allow_shrink_lets_the_refresh_through(
    monkeypatch: pytest.MonkeyPatch, target: Path
) -> None:
    profiles = [{"account_id": 11, "personaname": "a2"}]
    monkeypatch.setattr(ra, "_get", lambda client, url, params=None: profiles)
    monkeypatch.setattr(ra, "pin_steam_names", lambda rows, now: _Pinned({"11": "a2"}))
    written: list[Any] = []
    monkeypatch.setattr(ra, "_write_pinned", lambda path, pinned: written.append(pinned))
    message = _refresh(monkeypatch, target, [11], allow_shrink=True)
    assert written
    assert "1 of 1 accounts" in message


def test_main_exits_nonzero_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, target: Path
) -> None:
    monkeypatch.setattr(ra, "_account_ids", lambda registry, archive: [])
    code = ra.main(["steam-names", "--assets", str(tmp_path)])
    assert code == 1
    assert json.loads(target.read_text(encoding="utf-8")) == PINNED


class _Pinned:
    def __init__(self, names: dict[str, str]) -> None:
        self.names = names


@pytest.mark.parametrize(
    ("profiles", "lost"),
    [
        ([], 2),  # an empty successful answer
        ([{"account_id": 11, "personaname": "a2"}], 1),  # a partial answer
        ([{"account_id": 11, "personaname": "a2"}, {"account_id": 22, "personaname": " "}], 1),
    ],
)
def test_refuses_an_answer_that_drops_pinned_names(
    monkeypatch: pytest.MonkeyPatch, target: Path, profiles: list[dict[str, Any]], lost: int
) -> None:
    monkeypatch.setattr(ra, "_get", lambda client, url, params=None: profiles)
    with pytest.raises(ra.RefreshError, match=f"drop {lost} pinned names"):
        _refresh(monkeypatch, target, [11, 22])
    assert json.loads(target.read_text(encoding="utf-8")) == PINNED


def test_a_complete_answer_is_written(monkeypatch: pytest.MonkeyPatch, target: Path) -> None:
    profiles = [
        {"account_id": 11, "personaname": "a2"},
        {"account_id": 22, "personaname": "b"},
        {"account_id": 33, "personaname": "c"},
    ]
    monkeypatch.setattr(ra, "_get", lambda client, url, params=None: profiles)
    message = _refresh(monkeypatch, target, [11, 22, 33])
    assert "3 of 3 accounts" in message
    assert json.loads(target.read_text(encoding="utf-8"))["names"] == {
        "11": "a2",
        "22": "b",
        "33": "c",
    }


# --- hero images ---------------------------------------------------------------------------

SMALL = "https://assets.example/a_sm.webp"
CARD = "https://assets.example/a_card.webp"
BACKGROUND = "https://assets.example/a_bg.webp"
OTHER_SMALL = "https://assets.example/b_sm.webp"
T1 = "2026-12-18T10:00:00Z"
T2 = "2026-12-19T10:00:00Z"


def _image(width: int, height: int, colour: tuple[int, int, int] = (200, 60, 40)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buffer, format="WEBP", quality=90)
    return buffer.getvalue()


def _size(data: bytes) -> tuple[int, int]:
    return Image.open(io.BytesIO(data)).size


class _FakeAssets:
    """Answers GET by address from a table of bytes; an exception in the table is raised."""

    def __init__(self, answers: dict[str, bytes | Exception | int]) -> None:
        self.answers = answers
        self.calls: list[str] = []

    def get(self, url: str, **kwargs: Any) -> httpx.Response:
        self.calls.append(url)
        answer = self.answers[url]
        if isinstance(answer, Exception):
            raise answer
        request = httpx.Request("GET", url)
        if isinstance(answer, int):
            return httpx.Response(answer, request=request)
        return httpx.Response(200, content=answer, request=request)


def _pin(tmp_path: Path, heroes: list[dict[str, Any]]) -> Path:
    path = tmp_path / "heroes.json"
    path.write_text(json.dumps({"source": "test", "fetched_at": T1, "heroes": heroes}))
    return path


def _hero(
    hero_id: int, small: str | None, card: str | None, background: str | None
) -> dict[str, Any]:
    return {
        "id": hero_id,
        "name": f"Hero {hero_id}",
        "class_name": f"hero_{hero_id}",
        "image_small_source_url": small,
        "image_card_source_url": card,
        "image_background_source_url": background,
        "accent_hex": None,
    }


def _images(
    tmp_path: Path, client: _FakeAssets, heroes: list[dict[str, Any]], at: str = T1, **kwargs: Any
) -> tuple[str, list[str], list[float]]:
    pauses: list[float] = []
    summary, failures, _retired = ra.refresh_hero_images(
        client,
        _pin(tmp_path, heroes),
        tmp_path / "heroes",
        fetched_at=at,
        sleep=pauses.append,
        **kwargs,
    )
    return summary, failures, pauses


def _manifest(tmp_path: Path) -> dict[str, Any]:
    manifest: dict[str, Any] = json.loads((tmp_path / "heroes" / "manifest.json").read_text())
    return manifest


def test_hero_images_are_pinned_with_a_manifest(tmp_path: Path) -> None:
    small, card, background = _image(128, 128), _image(280, 380), _image(2560, 1440)
    client = _FakeAssets({SMALL: small, CARD: card, BACKGROUND: background, OTHER_SMALL: small})
    heroes = [_hero(7, SMALL, CARD, BACKGROUND), _hero(12, OTHER_SMALL, None, None)]
    summary, failures, pauses = _images(tmp_path, client, heroes)
    assert failures == []
    assert summary.startswith("hero-images: 4 fetched, 0 unchanged, 0 failed; 4 files")
    # Sequential, one request per pinned address, with a pause between two requests.
    assert client.calls == [SMALL, CARD, BACKGROUND, OTHER_SMALL]
    assert pauses == [ra.PAUSE_S] * 3
    out = tmp_path / "heroes"
    assert sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()) == [
        "12/portrait.webp",
        "7/background.webp",
        "7/card.webp",
        "7/portrait.webp",
        "manifest.json",
    ]
    # Portrait and card are the upstream bytes.
    assert (out / "7/portrait.webp").read_bytes() == small
    assert (out / "7/card.webp").read_bytes() == card
    # The background is scaled to 1280 on its longest side, keeping its shape, as WebP.
    shrunk = (out / "7/background.webp").read_bytes()
    assert shrunk != background
    assert _size(shrunk) == (1280, 720)
    assert Image.open(io.BytesIO(shrunk)).format == "WEBP"
    manifest = _manifest(tmp_path)
    assert list(manifest["files"]) == [
        "7/background.webp",
        "7/card.webp",
        "7/portrait.webp",
        "12/portrait.webp",
    ]
    assert manifest["files"]["7/card.webp"] == {
        "source_url": CARD,
        "fetched_at": T1,
        "sha256": hashlib.sha256(card).hexdigest(),
        "bytes": len(card),
        "width": 280,
        "height": 380,
    }
    assert manifest["files"]["7/background.webp"] == {
        "source_url": BACKGROUND,
        "fetched_at": T1,
        "source_sha256": hashlib.sha256(background).hexdigest(),
        "source_bytes": len(background),
        "sha256": hashlib.sha256(shrunk).hexdigest(),
        "bytes": len(shrunk),
        "width": 1280,
        "height": 720,
    }


def test_background_scaling_is_shape_preserving_and_never_enlarges() -> None:
    tall, size = ra.shrink_background(_image(1000, 4000))
    assert size == _size(tall) == (320, 1280)
    small, size = ra.shrink_background(_image(640, 360))
    assert size == _size(small) == (640, 360)
    # Transparency survives (the official backgrounds have an alpha channel).
    buffer = io.BytesIO()
    Image.new("RGBA", (1600, 900), (10, 20, 30, 0)).save(buffer, format="WEBP", lossless=True)
    clear, _ = ra.shrink_background(buffer.getvalue())
    assert Image.open(io.BytesIO(clear)).convert("RGBA").getpixel((5, 5))[3] == 0


def test_background_quality_steps_down_to_the_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    noise = Image.effect_noise((1280, 720), 90).convert("RGB")
    buffer = io.BytesIO()
    noise.save(buffer, format="WEBP", quality=95)
    monkeypatch.setattr(ra, "BACKGROUND_MAX_BYTES", 10**9)
    first, _ = ra.shrink_background(buffer.getvalue())  # the first quality fits
    monkeypatch.setattr(ra, "BACKGROUND_MAX_BYTES", len(first) - 1)
    second, _ = ra.shrink_background(buffer.getvalue())
    assert len(second) < len(first)
    # A budget nothing meets keeps the last (smallest) quality instead of failing.
    monkeypatch.setattr(ra, "BACKGROUND_MAX_BYTES", 1)
    smallest, _ = ra.shrink_background(buffer.getvalue())
    assert 1 < len(smallest) <= len(second)


def test_an_unchanged_image_is_not_fetched_again_unless_forced(tmp_path: Path) -> None:
    small = _image(128, 128)
    heroes = [_hero(7, SMALL, None, None)]
    _images(tmp_path, _FakeAssets({SMALL: small}), heroes)
    again = _FakeAssets({SMALL: small})
    summary, failures, _ = _images(tmp_path, again, heroes, at=T2)
    assert (again.calls, failures) == ([], [])
    assert "0 fetched, 1 unchanged" in summary
    assert _manifest(tmp_path)["files"]["7/portrait.webp"]["fetched_at"] == T1
    forced = _FakeAssets({SMALL: small})
    _images(tmp_path, forced, heroes, at=T2, force=True)
    assert forced.calls == [SMALL]
    assert _manifest(tmp_path)["files"]["7/portrait.webp"]["fetched_at"] == T2
    # A copy that no longer matches the manifest, or a new address, is fetched again.
    (tmp_path / "heroes/7/portrait.webp").write_bytes(b"edited by hand")
    repaired = _FakeAssets({SMALL: small})
    _images(tmp_path, repaired, heroes)
    assert repaired.calls == [SMALL]
    assert (tmp_path / "heroes/7/portrait.webp").read_bytes() == small
    moved = _FakeAssets({OTHER_SMALL: _image(128, 128, (1, 2, 3))})
    _images(tmp_path, moved, [_hero(7, OTHER_SMALL, None, None)])
    assert moved.calls == [OTHER_SMALL]
    assert _manifest(tmp_path)["files"]["7/portrait.webp"]["source_url"] == OTHER_SMALL


@pytest.mark.parametrize(
    "broken",
    [
        httpx.ConnectError("no route"),
        503,
        404,
        b"<html>not an image</html>",
        _image(128, 128)[:60],  # a truncated download
    ],
    ids=["connection", "503", "404", "html", "truncated"],
)
def test_a_failed_download_keeps_the_old_file_and_is_reported(
    tmp_path: Path, broken: bytes | Exception | int
) -> None:
    old_small, old_bg, card = _image(128, 128), _image(1600, 900), _image(280, 380)
    heroes = [_hero(7, SMALL, CARD, BACKGROUND)]
    _images(tmp_path, _FakeAssets({SMALL: old_small, CARD: card, BACKGROUND: old_bg}), heroes)
    out = tmp_path / "heroes"
    before = {p: p.read_bytes() for p in out.rglob("*.webp")}
    old_manifest = _manifest(tmp_path)

    new_card = _image(280, 380, (0, 0, 255))
    client = _FakeAssets({SMALL: broken, CARD: new_card, BACKGROUND: broken})
    summary, failures, _ = _images(tmp_path, client, heroes, at=T2, force=True)
    # Both failures are reported; the download in between still went through.
    assert [failure.split(":")[0] for failure in failures] == [
        "7/portrait.webp",
        "7/background.webp",
    ]
    assert "1 fetched, 0 unchanged, 2 failed; 3 files" in summary
    assert client.calls == [SMALL, CARD, BACKGROUND]
    assert (out / "7/portrait.webp").read_bytes() == before[out / "7/portrait.webp"]
    assert (out / "7/background.webp").read_bytes() == before[out / "7/background.webp"]
    assert (out / "7/card.webp").read_bytes() == new_card
    manifest = _manifest(tmp_path)
    for kept in ("7/portrait.webp", "7/background.webp"):
        assert manifest["files"][kept] == old_manifest["files"][kept]
    assert manifest["files"]["7/card.webp"]["fetched_at"] == T2
    assert not [p for p in out.rglob("*") if p.name.endswith(".tmp")]


def test_a_first_download_that_fails_writes_no_file(tmp_path: Path) -> None:
    client = _FakeAssets({SMALL: b"not an image"})
    _, failures, _ = _images(tmp_path, client, [_hero(7, SMALL, None, None)])
    assert len(failures) == 1
    assert "not a readable image" in failures[0]
    assert not (tmp_path / "heroes/7/portrait.webp").exists()
    assert _manifest(tmp_path)["files"] == {}


def test_images_no_longer_pinned_are_never_deleted(tmp_path: Path) -> None:
    small = _image(128, 128)
    _images(tmp_path, _FakeAssets({SMALL: small}), [_hero(7, SMALL, None, None)])
    _images(tmp_path, _FakeAssets({}), [_hero(7, None, None, None)])
    assert (tmp_path / "heroes/7/portrait.webp").read_bytes() == small
    assert "7/portrait.webp" in _manifest(tmp_path)["files"]


def test_main_hero_images_exits_nonzero_on_a_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _pin(tmp_path, [_hero(7, SMALL, CARD, None)])
    fake = _FakeAssets({SMALL: _image(128, 128), CARD: 500})

    class _Client:
        def __init__(self, **kwargs: Any) -> None:
            assert kwargs["headers"]["User-Agent"] == ra.USER_AGENT

        def __enter__(self) -> _FakeAssets:
            return fake

        def __exit__(self, *args: object) -> None:
            return None

    monkeypatch.setattr(ra.httpx, "Client", _Client)
    monkeypatch.setattr(ra.time, "sleep", lambda seconds: None)
    assert ra.main(["hero-images", "--assets", str(tmp_path)]) == 1
    captured = capsys.readouterr()
    assert "1 fetched, 0 unchanged, 1 failed" in captured.out
    assert "hero-images: failed 7/card.webp" in captured.err
    assert (tmp_path / "heroes/7/portrait.webp").is_file()
    fake.answers[CARD] = _image(280, 380)
    assert ra.main(["hero-images", "--assets", str(tmp_path)]) == 0
    assert fake.calls[-1] == CARD  # only the missing file was fetched again


# --- Codex hero-art r1 ---------------------------------------------------------------------


def _fake_client(monkeypatch: pytest.MonkeyPatch, fake: _FakeAssets) -> None:
    """Make ``main`` talk to ``fake`` instead of the network, without pauses."""

    class _Client:
        def __init__(self, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> _FakeAssets:
            return fake

        def __exit__(self, *args: object) -> None:
            return None

    monkeypatch.setattr(ra.httpx, "Client", _Client)
    monkeypatch.setattr(ra.time, "sleep", lambda seconds: None)


def _manifest_matches_pin(tmp_path: Path) -> bool:
    """The check of ``test_committed_hero_images_match_their_manifest``, on a temporary pin."""
    files = _manifest(tmp_path)["files"]
    on_disk = {
        p.relative_to(tmp_path / "heroes").as_posix() for p in (tmp_path / "heroes").rglob("*.webp")
    }
    expected = pinned_image_sources(load_pinned_heroes(tmp_path / "heroes.json"))
    sources = {key: entry["source_url"] for key, entry in files.items()}
    return on_disk == set(files) and sources == expected


def test_a_retired_image_is_reported_and_fails_until_reconciled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Finding 2: an address that becomes null upstream must not pass as a clean refresh."""
    small, card, other = _image(128, 128), _image(280, 380), _image(128, 128, (1, 2, 3))
    fake = _FakeAssets({SMALL: small, CARD: card, OTHER_SMALL: other})
    _fake_client(monkeypatch, fake)
    argv = ["hero-images", "--assets", str(tmp_path)]
    _pin(tmp_path, [_hero(7, SMALL, CARD, None), _hero(12, OTHER_SMALL, None, None)])
    assert ra.main(argv) == 0
    assert _manifest_matches_pin(tmp_path)
    capsys.readouterr()

    # Upstream drops hero 7's card and hero 12 altogether.
    _pin(tmp_path, [_hero(7, SMALL, None, None)])
    fake.calls.clear()
    assert ra.main(argv) == 1
    captured = capsys.readouterr()
    assert "0 fetched, 1 unchanged, 0 failed; 3 files" in captured.out
    assert "; 2 retired" in captured.out
    assert "hero-images: retired 7/card.webp" in captured.err
    assert "hero-images: retired 12/portrait.webp" in captured.err
    assert "docs/operations.md" in captured.err
    assert "hero-images: failed" not in captured.err
    # Nothing was fetched or deleted, and the manifest is the one CI would refuse.
    assert fake.calls == []
    assert (tmp_path / "heroes/7/card.webp").read_bytes() == card
    assert (tmp_path / "heroes/12/portrait.webp").read_bytes() == other
    assert set(_manifest(tmp_path)["files"]) == {
        "7/portrait.webp",
        "7/card.webp",
        "12/portrait.webp",
    }
    assert not _manifest_matches_pin(tmp_path)
    assert ra.main(argv) == 1  # and it keeps failing until someone reconciles

    # The documented reconciliation: remove the files and their manifest entries by hand.
    manifest_path = tmp_path / "heroes" / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    for key in ("7/card.webp", "12/portrait.webp"):
        (tmp_path / "heroes" / key).unlink()
        del manifest["files"][key]
    manifest_path.write_text(json.dumps(manifest))
    capsys.readouterr()
    assert ra.main(argv) == 0
    captured = capsys.readouterr()
    assert " retired" not in captured.out + captured.err
    assert _manifest_matches_pin(tmp_path)


def test_retired_entries_are_returned_next_to_failures(tmp_path: Path) -> None:
    small, card = _image(128, 128), _image(280, 380)
    _images(tmp_path, _FakeAssets({SMALL: small, CARD: card}), [_hero(7, SMALL, CARD, None)])
    summary, failures, retired = ra.refresh_hero_images(
        _FakeAssets({SMALL: 503}),
        _pin(tmp_path, [_hero(7, SMALL, None, None)]),
        tmp_path / "heroes",
        force=True,
        sleep=lambda seconds: None,
    )
    assert [failure.split(":")[0] for failure in failures] == ["7/portrait.webp"]
    assert retired == ["7/card.webp"]
    assert summary.endswith("; 1 retired")


def test_a_malformed_address_is_reported_and_the_rest_still_pinned(tmp_path: Path) -> None:
    """Finding 3: ``httpx.InvalidURL`` is not an ``httpx.HTTPError``; it must not abort the loop."""
    bad_card = "https://assets-bucket.deadlock-api.com:bad/card.webp"
    answers = {SMALL: _image(128, 128), BACKGROUND: _image(1600, 900)}
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return httpx.Response(200, content=answers[str(request.url)])

    # A real client over a mock transport, so the error is httpx's own.
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(httpx.InvalidURL):
            client.get(bad_card)
        assert not issubclass(httpx.InvalidURL, httpx.HTTPError)
        summary, failures, retired = ra.refresh_hero_images(
            client,
            _pin(tmp_path, [_hero(7, SMALL, bad_card, BACKGROUND)]),
            tmp_path / "heroes",
            fetched_at=T1,
            sleep=lambda seconds: None,
        )
    assert [failure.split(":")[0] for failure in failures] == ["7/card.webp"]
    assert retired == []
    assert "2 fetched, 0 unchanged, 1 failed; 2 files" in summary
    assert requested == [SMALL, BACKGROUND]
    files = _manifest(tmp_path)["files"]
    assert sorted(files) == ["7/background.webp", "7/portrait.webp"]
    assert files["7/portrait.webp"]["source_url"] == SMALL
    assert files["7/background.webp"]["source_url"] == BACKGROUND
    assert (tmp_path / "heroes/7/portrait.webp").read_bytes() == answers[SMALL]
    assert (tmp_path / "heroes/7/background.webp").is_file()
    assert not (tmp_path / "heroes/7/card.webp").exists()


def _encoded(image_format: str, width: int, height: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (0, 0, 255)).save(buffer, format=image_format)
    return buffer.getvalue()


@pytest.mark.parametrize("image_format", ["TIFF", "GIF", "PNG"])
def test_a_portrait_or_card_that_is_not_webp_keeps_the_old_file(
    tmp_path: Path, image_format: str
) -> None:
    """Finding 4: bytes kept as they are under ``.webp`` must be WebP, not merely decodable."""
    old_small, old_card = _image(128, 128), _image(280, 380)
    heroes = [_hero(7, SMALL, CARD, None)]
    _images(tmp_path, _FakeAssets({SMALL: old_small, CARD: old_card}), heroes)
    old_manifest = _manifest(tmp_path)

    client = _FakeAssets(
        {SMALL: _encoded(image_format, 128, 128), CARD: _encoded(image_format, 280, 380)}
    )
    summary, failures, _ = _images(tmp_path, client, heroes, at=T2, force=True)
    assert [failure.split(":")[0] for failure in failures] == ["7/portrait.webp", "7/card.webp"]
    assert all(f"not a WebP image: {image_format}" in failure for failure in failures)
    assert "0 fetched, 0 unchanged, 2 failed; 2 files" in summary
    assert (tmp_path / "heroes/7/portrait.webp").read_bytes() == old_small
    assert (tmp_path / "heroes/7/card.webp").read_bytes() == old_card
    assert _manifest(tmp_path) == old_manifest
    assert not [p for p in (tmp_path / "heroes").rglob("*") if p.name.endswith(".tmp")]


def test_a_first_download_that_is_not_webp_writes_no_file(tmp_path: Path) -> None:
    client = _FakeAssets({SMALL: _encoded("TIFF", 128, 128)})
    _, failures, _ = _images(tmp_path, client, [_hero(7, SMALL, None, None)])
    assert len(failures) == 1
    assert not (tmp_path / "heroes/7/portrait.webp").exists()
    assert _manifest(tmp_path)["files"] == {}


def test_a_background_in_another_format_is_still_re_encoded_as_webp(tmp_path: Path) -> None:
    """The background is always re-encoded, so its upstream format does not matter."""
    client = _FakeAssets({BACKGROUND: _encoded("PNG", 1600, 900)})
    _, failures, _ = _images(tmp_path, client, [_hero(7, None, None, BACKGROUND)])
    assert failures == []
    pinned = Image.open(tmp_path / "heroes/7/background.webp")
    assert (pinned.format, pinned.size) == ("WEBP", (1280, 720))


# Codex hero-art r2: a hero the API stops listing must stay pinned, with its art, because
# counted matches can feature it and the build fails on a hero it cannot name.


def _api_hero(hero_id: int, card: str | None) -> dict[str, Any]:
    return {
        "id": hero_id,
        "name": f"Hero {hero_id}",
        "class_name": f"hero_{hero_id}",
        "images": {"icon_hero_card_webp": card} if card else {},
    }


class _HeroesApi:
    def __init__(self, payload: list[dict[str, Any]]) -> None:
        self.payload = payload

    def get(self, url: str, params: Any = None) -> httpx.Response:
        return httpx.Response(200, json=self.payload, request=httpx.Request("GET", url))


def test_a_hero_no_longer_served_stays_pinned_with_its_art(tmp_path: Path) -> None:
    target = _pin(
        tmp_path, [_hero(1, None, "https://a/1_card.webp", None), _hero(2, None, None, None)]
    )
    message = ra.refresh_heroes(_HeroesApi([_api_hero(2, "https://a/2_card.webp")]), target)
    heroes = {h["id"]: h for h in json.loads(target.read_text())["heroes"]}
    assert sorted(heroes) == [1, 2]
    assert heroes[1]["image_card_source_url"] == "https://a/1_card.webp"
    assert heroes[2]["image_card_source_url"] == "https://a/2_card.webp"
    assert "1 no longer served and kept (Hero 1)" in message


def test_a_first_pin_keeps_only_what_the_api_serves(tmp_path: Path) -> None:
    target = tmp_path / "heroes.json"
    message = ra.refresh_heroes(_HeroesApi([_api_hero(3, None)]), target)
    assert [h["id"] for h in json.loads(target.read_text())["heroes"]] == [3]
    assert "kept" not in message


# --- team logos -------------------------------------------------------------------------

LOGO_CSV = "team_id,source_url,page_url,credit\n"


def _png(width: int, height: int, alpha: int = 255) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGBA", (width, height), (240, 240, 240, alpha)).save(buffer, format="PNG")
    return buffer.getvalue()


def _logo_registry(tmp_path: Path, rows: dict[str, str]) -> Path:
    registry = tmp_path / "registry"
    registry.mkdir(parents=True)
    lines = [f"{team},{url},https://page.test/{team},Credit {team}" for team, url in rows.items()]
    (registry / "team_logos.csv").write_text(LOGO_CSV + "\n".join(lines) + "\n", encoding="utf-8")
    return registry


LOGO_A, LOGO_B = "https://logos.test/a.png", "https://logos.test/b.png"


def test_team_logos_are_scaled_to_128_with_alpha_and_a_manifest(tmp_path: Path) -> None:
    big, small = _png(3000, 2066, alpha=0), _png(60, 90)
    client = _FakeAssets({LOGO_A: big, LOGO_B: small})
    registry = _logo_registry(tmp_path, {"alpha": LOGO_A, "beta": LOGO_B})
    target = tmp_path / "teams"
    summary, failures = ra.refresh_team_logos(client, registry, target, sleep=lambda s: None)
    assert failures == []
    assert summary.startswith("team-logos: 2 fetched, 0 unchanged, 0 failed")
    alpha = Image.open(target / "alpha.webp")
    assert alpha.format == "WEBP"
    assert alpha.size == (128, 88)
    assert alpha.convert("RGBA").getchannel("A").getextrema() == (0, 0)  # transparency kept
    assert Image.open(target / "beta.webp").size == (60, 90)  # never enlarged
    manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    assert list(manifest) == ["alpha", "beta"]
    entry = manifest["alpha"]
    assert entry["source_url"] == LOGO_A
    assert entry["page_url"] == "https://page.test/alpha"
    assert entry["credit"] == "Credit alpha"
    assert (entry["width"], entry["height"]) == (128, 88)
    data = (target / "alpha.webp").read_bytes()
    assert entry["sha256"] == hashlib.sha256(data).hexdigest()


def test_an_unchanged_team_logo_is_not_fetched_or_rewritten(tmp_path: Path) -> None:
    registry = _logo_registry(tmp_path, {"alpha": LOGO_A})
    target = tmp_path / "teams"
    ra.refresh_team_logos(_FakeAssets({LOGO_A: _png(80, 80)}), registry, target)
    before = (target / "alpha.webp").stat().st_mtime_ns
    client = _FakeAssets({})
    summary, failures = ra.refresh_team_logos(client, registry, target)
    assert (summary.split(";")[0], failures, client.calls) == (
        "team-logos: 0 fetched, 1 unchanged, 0 failed",
        [],
        [],
    )
    assert (target / "alpha.webp").stat().st_mtime_ns == before


def test_a_failed_team_logo_download_keeps_the_old_file(tmp_path: Path) -> None:
    registry = _logo_registry(tmp_path, {"alpha": LOGO_A, "beta": LOGO_B})
    target = tmp_path / "teams"
    ra.refresh_team_logos(
        _FakeAssets({LOGO_A: _png(80, 80), LOGO_B: _png(50, 50)}), registry, target
    )
    old = (target / "alpha.webp").read_bytes()
    moved = _logo_registry(
        tmp_path / "again", {"alpha": "https://logos.test/a2.png", "beta": LOGO_B}
    )
    client = _FakeAssets({"https://logos.test/a2.png": 404, LOGO_B: _png(50, 50)})
    summary, failures = ra.refresh_team_logos(client, moved, target, sleep=lambda s: None)
    assert [f.split(":")[0] for f in failures] == ["alpha"]
    assert "1 failed" in summary
    assert (target / "alpha.webp").read_bytes() == old
    assert (
        json.loads((target / "manifest.json").read_text(encoding="utf-8"))["alpha"]["source_url"]
        == LOGO_A
    )


def test_a_team_logo_that_is_not_an_image_writes_no_file(tmp_path: Path) -> None:
    registry = _logo_registry(tmp_path, {"alpha": LOGO_A})
    target = tmp_path / "teams"
    _, failures = ra.refresh_team_logos(_FakeAssets({LOGO_A: b"<html>"}), registry, target)
    assert len(failures) == 1
    assert not (target / "alpha.webp").exists()


def test_main_team_logos_exits_nonzero_on_a_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    registry = _logo_registry(tmp_path, {"alpha": LOGO_A})
    fake = _FakeAssets({LOGO_A: 500})
    _fake_client(monkeypatch, fake)
    argv = ["team-logos", "--registry", str(registry), "--assets", str(tmp_path / "assets")]
    assert ra.main(argv) == 1
    assert "team-logos: failed alpha" in capsys.readouterr().err
    fake.answers[LOGO_A] = _png(80, 80)
    assert ra.main(argv) == 0
    assert (tmp_path / "assets/teams/alpha.webp").is_file()


def test_team_logos_can_come_from_a_local_directory_without_network(tmp_path: Path) -> None:
    registry = _logo_registry(tmp_path, {"alpha": LOGO_A, "beta": LOGO_B})
    local = tmp_path / "local"
    local.mkdir()
    (local / "alpha.png").write_bytes(_png(400, 200))
    client = _FakeAssets({})
    target = tmp_path / "teams"
    summary, failures = ra.refresh_team_logos(client, registry, target, local_dir=local)
    assert client.calls == []
    assert [f.split(":")[0] for f in failures] == ["beta"]  # no file for beta
    assert "1 fetched" in summary
    assert Image.open(target / "alpha.webp").size == (128, 64)
    manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["alpha"]["source_url"] == LOGO_A
    assert "beta" not in manifest


def test_duplicate_local_team_logo_files_are_a_failure_and_keep_the_old_logo(
    tmp_path: Path,
) -> None:
    registry = _logo_registry(tmp_path, {"alpha": LOGO_A})
    target = tmp_path / "teams"
    ra.refresh_team_logos(_FakeAssets({LOGO_A: _png(80, 80)}), registry, target)
    old = (target / "alpha.webp").read_bytes()
    moved = _logo_registry(tmp_path / "again", {"alpha": LOGO_B})
    local = tmp_path / "local"
    local.mkdir()
    (local / "alpha.png").write_bytes(_png(400, 200))
    (local / "alpha.jpg").write_bytes(_png(60, 60))
    _, failures = ra.refresh_team_logos(_FakeAssets({}), moved, target, local_dir=local)
    assert len(failures) == 1
    assert "found 2" in failures[0]
    assert (target / "alpha.webp").read_bytes() == old
    manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["alpha"]["source_url"] == LOGO_A
