"""Checks on real DLNS archive payloads. Skipped when the (git-ignored) archive is absent."""

import gzip
import json

import pytest

from dlns_live.acquire.paths import dlns_archive_dir
from dlns_live.ml.features import ALL_FEATURE_KEYS, normalize_match, snapshot_rows


def archive_payloads(limit: int = 12):
    try:
        files = sorted(dlns_archive_dir().glob("*.json.gz"))
    except FileNotFoundError:
        files = []
    if not files:
        pytest.skip("DLNS archive not available")
    step = max(1, len(files) // limit)
    for path in files[::step][:limit]:
        with gzip.open(path, "rt") as fh:
            yield json.load(fh)


def test_real_payloads_give_consistent_leakage_safe_rows():
    for payload in archive_payloads():
        info = payload["match_info"]
        match = normalize_match(payload)
        rows = snapshot_rows(payload)
        assert len(rows) == len(match.snapshot_times) - 1
        assert match.snapshot_times[-1] == info["duration_s"]  # the dropped sample is the end
        deaths = {0: 0, 1: 0}
        for player in info["players"]:
            deaths[player["team"]] += len(player["death_details"])
        previous = None
        for row in rows:
            assert row["game_time_s"] < info["duration_s"]
            assert row["label"] == (1 if info["winning_team"] == 0 else 0)
            assert set(ALL_FEATURE_KEYS) <= set(row)
            assert 0 <= row["amber_alive"] <= 6 and 0 <= row["sapphire_alive"] <= 6
            assert row["amber_kills"] <= deaths[1] and row["sapphire_kills"] <= deaths[0]
            assert row["amber_kills_180s"] <= row["amber_kills"]
            for side in ("amber", "sapphire"):
                assert 0 <= row[f"{side}_guardians_lost"] <= 4
                assert 0 <= row[f"{side}_walkers_lost"] <= 4
            if previous is not None:  # cumulative counts never decrease
                for key in ("amber_kills", "sapphire_kills", "amber_guardians_lost",
                            "sapphire_walkers_lost", "amber_mid_boss"):  # fmt: skip
                    assert row[key] >= previous[key]
            previous = row
        # The loser's core falls at the end, so no row may already show a finished game.
        final_souls = sum(p["stats"][-1]["net_worth"] for p in info["players"] if p["team"] == 0)
        assert rows[-1]["amber_souls"] != final_souls or len(rows) == 0
