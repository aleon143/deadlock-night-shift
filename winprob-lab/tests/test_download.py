from __future__ import annotations

import json
from typing import Any

from winprob_lab import download

FORBIDDEN = ("account", "name", "country", "persona", "rank", "steam")


def test_allowlist_has_no_identity_field() -> None:
    fields = (
        *download.MATCH_FIELDS, *download.PLAYER_FIELDS, *download.STAT_FIELDS,
        *download.DEATH_FIELDS, *download.ITEM_FIELDS, *download.OBJECTIVE_FIELDS,
        *download.MID_BOSS_FIELDS,
    )  # fmt: skip
    for name in fields:
        assert not any(word in name for word in FORBIDDEN), name


def test_projection_drops_identity_and_end_totals(bulk_payload: dict[str, Any]) -> None:
    raw = bulk_payload | {"average_badge": 112, "match_mode": "Ranked"}
    raw["players"][0] |= {"player_rank_initial_display_rank": 114, "personaname": "x"}
    text = download.project_line(json.dumps(raw))
    assert "account_id" not in text
    assert "personaname" not in text
    assert "player_rank" not in text
    kept = json.loads(text)
    assert set(kept["players"][0]) == {
        "player_slot", "team", "abandon_match_time_s", "hero_id", "stats", "death_details",
        "items",
    }  # fmt: skip
    assert "net_worth" not in kept["players"][0]  # the final total is not stored
    assert kept["players"][0]["stats"][0]["level"] == 4
    # the objective's damage total is an end-of-match sum: not stored
    assert set(kept["objectives"][0]) == {
        "team", "team_objective", "destroyed_time_s", "first_damage_time_s",
    }  # fmt: skip


def test_projected_match_gives_the_same_inputs(bulk_payload: dict[str, Any]) -> None:
    from winprob_lab.features import snapshot_rows

    kept = json.loads(download.project_line(json.dumps(bulk_payload | {"average_badge": 112})))
    full = snapshot_rows(bulk_payload | {"average_badge": 112})
    assert snapshot_rows(kept) == full
