"""Refresh the pinned inputs of the build from deadlock-api. Needs the network; run by hand.

The build (``python -m dlns.build``) is offline and reads only committed or archived files.
This tool is the one place that fetches them; review its diff before committing.

Usage::

    uv run python tools/refresh_assets.py patches      # data/nightshift/patches.csv
    uv run python tools/refresh_assets.py heroes       # data/assets/heroes.json
    uv run python tools/refresh_assets.py steam-names  # data/assets/steam_names.json

``patches`` only appends rows (reviewed rows win); check ``is_gameplay`` of every new row.
``steam-names`` looks up the accounts of ``players.csv`` and of every archived match of the
registry. Requests carry a generic User-Agent and no key or personal data.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from itertools import batched
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel

from dlns.api import parse_match
from dlns.build.archive import archive_path
from dlns.build.heroes import HEROES_ENDPOINT, pin_heroes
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
    """Rewrite the pinned hero file from the assets API."""
    pinned = pin_heroes(_get(client, HEROES_ENDPOINT), _now())
    _write_pinned(target, pinned)
    return f"heroes: {len(pinned.heroes)} pinned in {target}"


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
    parser.add_argument("what", choices=("patches", "heroes", "steam-names"))
    parser.add_argument("--registry", type=Path, default=Path("data/nightshift"))
    parser.add_argument("--archive", type=Path, default=Path("data/archive"))
    parser.add_argument("--assets", type=Path, default=Path("data/assets"))
    parser.add_argument(
        "--allow-shrink",
        action="store_true",
        help="steam-names: drop pinned accounts that are no longer found",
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
