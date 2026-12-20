"""Refresh the pinned inputs of the build from deadlock-api. Needs the network; run by hand.

The build (``python -m dlns.build``) is offline and reads only committed or archived files.
This tool is the one place that fetches them; review its diff before committing.

Usage::

    uv run python tools/refresh_assets.py patches      # data/nightshift/patches.csv
    uv run python tools/refresh_assets.py heroes       # data/assets/heroes.json
    uv run python tools/refresh_assets.py steam-names  # data/assets/steam_names.json
    uv run python tools/refresh_assets.py hero-images  # data/assets/heroes/<id>/*.webp
    uv run python tools/refresh_assets.py team-logos   # data/assets/teams/<team_id>.webp

``patches`` only appends rows (reviewed rows win); check ``is_gameplay`` of every new row.
``hero-images`` downloads the official art pinned in ``heroes.json`` (Valve's, served by
deadlock-api): portrait and card as they are, the background scaled down and re-encoded. It
skips files whose pinned copy still matches the manifest (``--force`` fetches them again) and
never deletes a file: a failed download keeps the old copy and the tool exits non-zero. It
also exits non-zero when the manifest still lists an image the pin no longer calls for (a
"retired" entry), which a person reconciles by hand (``docs/operations.md``).
``team-logos`` downloads the image of every row of ``data/nightshift/team_logos.csv`` (curated:
each team's own mark, via dlns-stats, Liquipedia or the team's X account), scales it to at most
128 px keeping transparency and writes ``data/assets/teams/<team_id>.webp`` and
``manifest.json``. An unchanged image is not fetched again (``--force`` does); a failed download
keeps the old file and the tool exits non-zero. ``--local-dir DIR`` reads ``DIR/<team_id>.<ext>``
instead of downloading (for a source that blocks plain fetches, such as Liquipedia); the manifest
still records the row's ``source_url``, and a team with no file there is a failure. The files are
untrusted image data and go through the same conversion.
``steam-names`` looks up the accounts of ``players.csv`` and of every archived match of the
registry. Requests carry a generic User-Agent and no key or personal data.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from itertools import batched
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel

from dlns.api import parse_match
from dlns.build.archive import archive_path
from dlns.build.heroes import (
    HERO_IMAGE_FILES,
    HERO_IMAGE_SOURCES,
    HEROES_ENDPOINT,
    PinnedHeroes,
    load_pinned_heroes,
    pin_heroes,
    pinned_image_sources,
)
from dlns.build.patch_history import derive_patches, merge_patches
from dlns.build.steam_names import MAX_IDS_PER_REQUEST, STEAM_PROFILES_ENDPOINT, pin_steam_names
from dlns.registry import load_registry
from dlns.registry.csvio import write_table
from dlns.registry.loader import PATCHES

API = "https://api.deadlock-api.com"
BUILD_HISTORY_ENDPOINT = f"{API}/v1/assets/steam-info/all"
PATCH_NOTES_ENDPOINT = f"{API}/v2/patches"
BIG_DAYS_ENDPOINT = f"{API}/v1/patches/big-days"
USER_AGENT = "dlns-stats-refresh/0.1"
TIMEOUT_S = 60.0

#: Backgrounds are 1-2 MB upstream; the site shows them dimmed behind a banner, so they are
#: scaled to this longest side and re-encoded as WebP, stepping the quality down until the
#: file fits the budget (the last quality is kept even when it does not).
BACKGROUND_MAX_SIDE = 1280
BACKGROUND_QUALITIES = (62, 55, 48, 40)
BACKGROUND_MAX_BYTES = 150_000
#: Pause between two downloads, so the asset host sees a slow, sequential client.
PAUSE_S = 0.1
MANIFEST_NAME = "manifest.json"


def _get(client: httpx.Client, url: str, params: dict[str, str] | None = None) -> Any:
    response = client.get(url, params=params)
    response.raise_for_status()
    return response.json()


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_pinned(path: Path, model: BaseModel) -> None:
    """Write a pinned JSON file atomically, indented so that diffs review line by line."""
    text = json.dumps(model.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        Path(tmp_name).replace(path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def refresh_patches(client: httpx.Client, registry_dir: Path) -> str:
    """Append newly derived patch rows to ``patches.csv``."""
    registry = load_registry(registry_dir)
    existing = [row.value for row in registry.patches]
    derived = derive_patches(
        _get(client, BUILD_HISTORY_ENDPOINT),
        _get(client, PATCH_NOTES_ENDPOINT),
        _get(client, BIG_DAYS_ENDPOINT),
    )
    merged = merge_patches(existing, derived)
    write_table(registry_dir, PATCHES, merged)
    known = {patch.patch_id for patch in existing}
    added = [patch.patch_id for patch in merged if patch.patch_id not in known]
    return f"patches: {len(merged)} rows, {len(added)} new ({', '.join(added) or 'none'})"


def refresh_heroes(client: httpx.Client, target: Path) -> str:
    """Rewrite the pinned hero file from the assets API.

    A hero already pinned that the API no longer lists is kept as pinned: counted matches can
    feature it, and the build fails on a hero it cannot name (Codex hero-art r2). Its art stays
    pinned too, so only art an existing hero loses can be retired by ``hero-images``.
    """
    pinned = pin_heroes(_get(client, HEROES_ENDPOINT), _now())
    served = {hero.id for hero in pinned.heroes}
    kept = []
    if target.is_file():
        previous = PinnedHeroes.model_validate_json(target.read_bytes())
        kept = [hero for hero in previous.heroes if hero.id not in served]
    if kept:
        heroes = tuple(sorted((*pinned.heroes, *kept), key=lambda hero: hero.id))
        pinned = pinned.model_copy(update={"heroes": heroes})
    note = (
        f", {len(kept)} no longer served and kept ({', '.join(h.name for h in kept)})"
        if kept
        else ""
    )
    return_message = f"heroes: {len(pinned.heroes)} pinned in {target}{note}"
    _write_pinned(target, pinned)
    return return_message


class ImageError(Exception):
    """A downloaded file that is not the image it should be."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_bytes(path: Path, data: bytes) -> None:
    """Replace ``path`` atomically, so a crash never leaves half an image."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        Path(tmp_name).replace(path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _open_image(data: bytes) -> Image.Image:
    """Decode ``data`` fully, so a truncated or non-image answer is refused."""
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageError(f"not a readable image: {exc}") from exc
    return image


def shrink_background(data: bytes) -> tuple[bytes, tuple[int, int]]:
    """Scale a background to :data:`BACKGROUND_MAX_SIDE` and re-encode it as WebP.

    Returns the encoded bytes and their pixel size. An image already small enough is not
    enlarged, only re-encoded.
    """
    image = _open_image(data)
    if image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
    scale = BACKGROUND_MAX_SIDE / max(image.size)
    if scale < 1:
        size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
        image = image.resize(size, Image.Resampling.LANCZOS)
    encoded = b""
    for quality in BACKGROUND_QUALITIES:
        buffer = io.BytesIO()
        image.save(buffer, format="WEBP", quality=quality, method=6)
        encoded = buffer.getvalue()
        if len(encoded) <= BACKGROUND_MAX_BYTES:
            break
    return encoded, image.size


def _load_manifest(path: Path) -> dict[str, dict[str, Any]]:
    """The ``files`` of an existing manifest; none when the file is absent."""
    if not path.is_file():
        return {}
    files: dict[str, dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))["files"]
    return files


def _is_current(path: Path, entry: dict[str, Any] | None, url: str) -> bool:
    """Whether the pinned copy is the one the manifest describes for this source address."""
    return (
        entry is not None
        and entry.get("source_url") == url
        and path.is_file()
        and _sha256(path.read_bytes()) == entry.get("sha256")
    )


def _fetch_image(
    client: httpx.Client, url: str, kind: str, fetched_at: str
) -> tuple[bytes, dict[str, Any]]:
    """Download one image; return the bytes to pin and their manifest entry."""
    response = client.get(url)
    response.raise_for_status()
    source: bytes = response.content
    entry: dict[str, Any] = {"source_url": url, "fetched_at": fetched_at}
    if kind == "background":
        data, (width, height) = shrink_background(source)
        entry |= {"source_sha256": _sha256(source), "source_bytes": len(source)}
    else:
        # Kept byte for byte under a ``.webp`` name, so it must be WebP: another format that
        # Pillow happens to decode (TIFF, GIF, PNG) would be served as an image browsers refuse.
        image = _open_image(source)
        if image.format != "WEBP":
            raise ImageError(f"not a WebP image: {image.format or 'unknown format'}")
        data = source
        width, height = image.size
    entry |= {"sha256": _sha256(data), "bytes": len(data), "width": width, "height": height}
    return data, entry


def refresh_hero_images(
    client: httpx.Client,
    heroes_path: Path,
    target_dir: Path,
    *,
    force: bool = False,
    fetched_at: str | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[str, list[str], list[str]]:
    """Download the art of every pinned hero into ``target_dir/<hero_id>/``.

    Returns the summary line, the failures (``"<file>: <reason>"``) and the retired entries.
    A failure leaves the file and its manifest entry as they were; every other file is still
    fetched, so one broken address does not hold back the rest.

    A retired entry is a manifest key (``"<hero_id>/<file>"``) the pin no longer calls for: its
    address became ``null`` upstream, or its hero left ``heroes.json``. Nothing is ever deleted,
    so the file and its entry stay, but the manifest then disagrees with the pin and the
    committed-input test fails; the caller must report them for a person to reconcile.
    """
    fetched_at = fetched_at or _now()
    manifest_path = target_dir / MANIFEST_NAME
    files = _load_manifest(manifest_path)
    fetched, kept = 0, 0
    failures: list[str] = []
    heroes = load_pinned_heroes(heroes_path)
    for hero in heroes:
        for kind, file_name in HERO_IMAGE_FILES.items():
            url: str | None = getattr(hero, HERO_IMAGE_SOURCES[kind])
            if url is None:
                continue
            key = f"{hero.id}/{file_name}"
            path = target_dir / str(hero.id) / file_name
            if not force and _is_current(path, files.get(key), url):
                kept += 1
                continue
            if fetched or failures:
                sleep(PAUSE_S)
            try:
                data, entry = _fetch_image(client, url, kind, fetched_at)
            except (httpx.HTTPError, httpx.InvalidURL, ImageError) as exc:
                failures.append(f"{key}: {exc}")
                continue
            _write_bytes(path, data)
            files[key] = entry
            fetched += 1
    manifest = {
        "source": HEROES_ENDPOINT,
        "note": (
            "Official Deadlock hero art (Valve), served by deadlock-api. Portrait and card "
            f"are the upstream files; the background is scaled to {BACKGROUND_MAX_SIDE} px and "
            "re-encoded as WebP."
        ),
        "files": {key: files[key] for key in sorted(files, key=_manifest_order)},
    }
    text = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    _write_bytes(manifest_path, text.encode("utf-8"))
    total = sum(entry["bytes"] for entry in files.values())
    retired = sorted(set(files) - set(pinned_image_sources(heroes)), key=_manifest_order)
    summary = (
        f"hero-images: {fetched} fetched, {kept} unchanged, {len(failures)} failed; "
        f"{len(files)} files, {total / 1_000_000:.1f} MB in {target_dir}"
    )
    if retired:
        summary += f"; {len(retired)} retired"
    return summary, failures, retired


def _manifest_order(key: str) -> tuple[int, str]:
    hero_id, _, file_name = key.partition("/")
    return int(hero_id), file_name


#: Longest side of a team logo; the site shows them at 24 to 64 px.
TEAM_LOGO_MAX_SIDE = 128
TEAM_LOGOS_CSV = "team_logos.csv"


def _team_logo(source: bytes) -> tuple[bytes, tuple[int, int]]:
    """Scale a logo to :data:`TEAM_LOGO_MAX_SIDE` (never enlarging) as lossless WebP.

    Lossless keeps flat colours and the alpha channel exact; at this size the files are small.
    """
    image = _open_image(source)
    image = image.convert(
        "RGBA" if "A" in image.getbands() or "transparency" in image.info else "RGB"
    )
    scale = TEAM_LOGO_MAX_SIDE / max(image.size)
    if scale < 1:
        size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
        image = image.resize(size, Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="WEBP", lossless=True, method=6)
    return buffer.getvalue(), image.size


def refresh_team_logos(
    client: httpx.Client,
    registry_dir: Path,
    target: Path,
    *,
    force: bool = False,
    local_dir: Path | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[str, list[str]]:
    """Pin the logo of every row of ``team_logos.csv`` into ``target/<team_id>.webp``.

    Returns the summary line and the failures (``"<team_id>: <reason>"``). A failure leaves the
    file and its manifest entry as they were; the other logos are still fetched. The manifest
    (``{team_id: {source_url, page_url, credit, sha256, width, height}}``) lists the files that
    exist; nothing is ever deleted. With ``local_dir`` the source bytes come from
    ``local_dir/<team_id>.*`` instead of the network (no pause either).
    """
    manifest_path = target / MANIFEST_NAME
    manifest: dict[str, dict[str, Any]] = (
        json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    )
    with (registry_dir / TEAM_LOGOS_CSV).open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    fetched, kept = 0, 0
    failures: list[str] = []
    for row in rows:
        team_id, url = row["team_id"], row["source_url"]
        path = target / f"{team_id}.webp"
        entry = manifest.get(team_id)
        if not force and _is_current(path, entry, url):
            kept += 1
            if entry is not None:  # credit and page may be corrected without a new download
                entry.update(page_url=row["page_url"], credit=row["credit"])
            continue
        if local_dir is None and (fetched or failures):
            sleep(PAUSE_S)
        try:
            if local_dir is None:
                response = client.get(url)
                response.raise_for_status()
                content = response.content
            else:
                found = sorted(f for f in local_dir.glob(f"{team_id}.*") if f.is_file())
                if len(found) != 1:
                    raise ImageError(
                        f"expected exactly one file {team_id}.* in {local_dir}, found {len(found)}"
                    )
                content = found[0].read_bytes()
            data, (width, height) = _team_logo(content)
        except (httpx.HTTPError, httpx.InvalidURL, ImageError, OSError) as exc:
            failures.append(f"{team_id}: {exc}")
            continue
        _write_bytes(path, data)
        manifest[team_id] = {
            "source_url": url,
            "page_url": row["page_url"],
            "credit": row["credit"],
            "sha256": _sha256(data),
            "width": width,
            "height": height,
        }
        fetched += 1
    text = json.dumps(
        {key: manifest[key] for key in sorted(manifest)}, indent=2, ensure_ascii=False
    )
    _write_bytes(manifest_path, (text + "\n").encode("utf-8"))
    summary = (
        f"team-logos: {fetched} fetched, {kept} unchanged, {len(failures)} failed; "
        f"{len(manifest)} logos in {target}"
    )
    return summary, failures


def _account_ids(registry_dir: Path, archive_dir: Path) -> list[int]:
    """Accounts worth a name: curated players and everyone in an archived registry match."""
    registry = load_registry(registry_dir)
    accounts = {row.value.account_id for row in registry.players}
    for row in registry.games:
        match_id = row.value.match_id
        if match_id is None or not archive_path(archive_dir, match_id).is_file():
            continue
        payload = gzip.decompress(archive_path(archive_dir, match_id).read_bytes())
        accounts.update(player.account_id for player in parse_match(payload).match_info.players)
    return sorted(accounts)


class RefreshError(Exception):
    """A refresh that would lose pinned data; nothing was written."""


def _pinned_accounts(target: Path) -> set[int]:
    """Accounts that already have a pinned name in `target`."""
    if not target.is_file():
        return set()
    names: dict[str, str] = json.loads(target.read_text(encoding="utf-8"))["names"]
    return {int(account_id) for account_id in names}


def refresh_steam_names(
    client: httpx.Client,
    registry_dir: Path,
    archive_dir: Path,
    target: Path,
    *,
    allow_shrink: bool = False,
) -> str:
    """Rewrite the pinned Steam names of every known account.

    Accounts come from the curated players and the archived payloads, so on a checkout without
    the archive they shrink to almost nothing. The refresh refuses (writing nothing) when it
    finds no account, when an account that already has a pinned name is no longer found, or
    when the API's answer would leave a pinned account without a name, unless `allow_shrink`
    is set (Codex phase 6 r1, r2).
    """
    accounts = _account_ids(registry_dir, archive_dir)
    if not accounts:
        raise RefreshError(
            "no accounts found: pull the archive first (tools/archive_release.sh pull)"
        )
    dropped = _pinned_accounts(target) - set(accounts)
    if dropped and not allow_shrink:
        raise RefreshError(
            f"{len(dropped)} accounts with a pinned name are no longer found (is the archive "
            "pulled?); pass --allow-shrink to drop them"
        )
    profiles: list[dict[str, Any]] = []
    for batch in batched(accounts, MAX_IDS_PER_REQUEST):
        ids = ",".join(str(account_id) for account_id in batch)
        profiles.extend(_get(client, STEAM_PROFILES_ENDPOINT, {"account_ids": ids}))
    pinned = pin_steam_names(profiles, _now())
    # The API can answer successfully with fewer names (an empty or partial response, blank
    # persona names): check what would be written, not only the accounts asked for (r2).
    lost = _pinned_accounts(target) - {int(account_id) for account_id in pinned.names}
    if lost and not allow_shrink:
        raise RefreshError(
            f"the response would drop {len(lost)} pinned names (empty or partial answer from "
            "the API?); nothing written; pass --allow-shrink to accept"
        )
    _write_pinned(target, pinned)
    return f"steam-names: {len(pinned.names)} of {len(accounts)} accounts named in {target}"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "what", choices=("patches", "heroes", "steam-names", "hero-images", "team-logos")
    )
    parser.add_argument("--registry", type=Path, default=Path("data/nightshift"))
    parser.add_argument("--archive", type=Path, default=Path("data/archive"))
    parser.add_argument("--assets", type=Path, default=Path("data/assets"))
    parser.add_argument(
        "--allow-shrink",
        action="store_true",
        help="steam-names: drop pinned accounts that are no longer found",
    )
    parser.add_argument(
        "--local-dir",
        type=Path,
        help="team-logos: read <team_id>.<ext> from this directory instead of downloading",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="hero-images, team-logos: download again files whose pinned copy is current",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Refresh one pinned input and print what changed."""
    args = _parser().parse_args(argv)
    with httpx.Client(timeout=TIMEOUT_S, headers={"User-Agent": USER_AGENT}) as client:
        if args.what == "patches":
            message = refresh_patches(client, args.registry)
        elif args.what == "heroes":
            message = refresh_heroes(client, args.assets / "heroes.json")
        elif args.what == "hero-images":
            message, failures, retired = refresh_hero_images(
                client, args.assets / "heroes.json", args.assets / "heroes", force=args.force
            )
            if failures or retired:
                print(message)
                for failure in failures:
                    print(f"hero-images: failed {failure}", file=sys.stderr)
                for key in retired:
                    print(
                        f"hero-images: retired {key}: heroes.json no longer has an address for "
                        "it; the file and its manifest entry were kept",
                        file=sys.stderr,
                    )
                if retired:
                    print(
                        "hero-images: reconcile the retired entries by hand "
                        "(docs/operations.md, 'Heroes and hero art'); until then "
                        "tests/build/test_pinned_inputs.py fails",
                        file=sys.stderr,
                    )
                return 1
        elif args.what == "team-logos":
            message, logo_failures = refresh_team_logos(
                client,
                args.registry,
                args.assets / "teams",
                force=args.force,
                local_dir=args.local_dir,
            )
            if logo_failures:
                print(message)
                for failure in logo_failures:
                    print(f"team-logos: failed {failure}", file=sys.stderr)
                return 1
        else:
            try:
                message = refresh_steam_names(
                    client,
                    args.registry,
                    args.archive,
                    args.assets / "steam_names.json",
                    allow_shrink=args.allow_shrink,
                )
            except RefreshError as error:
                print(f"steam-names: {error}", file=sys.stderr)
                return 1
    print(message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
