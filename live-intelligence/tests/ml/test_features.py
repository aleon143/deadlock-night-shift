import copy

import pytest
from conftest import make_payload

from dlns_live.ml.features import (
    ALL_FEATURE_KEYS,
    MID_BOSS_CLAIM_DELAY_S,
    PayloadError,
    normalize_match,
    snapshot_rows,
    swap_sides,
    tier_feature_keys,
)


def rows_by_time(payload):
    return {row["game_time_s"]: row for row in snapshot_rows(payload)}


def test_final_sample_is_excluded_and_rows_have_all_contract_keys():
    rows = snapshot_rows(make_payload())
    assert [r["game_time_s"] for r in rows] == [180.0, 360.0, 540.0]
    for row in rows:
        assert set(ALL_FEATURE_KEYS) <= set(row)
        assert row["label"] == 1  # team 0 = amber won


def test_per_match_and_bulk_shapes_give_identical_features():
    a, b = snapshot_rows(make_payload("per_match")), snapshot_rows(make_payload("bulk"))
    for row_a, row_b in zip(a, b, strict=True):
        assert {k: row_a[k] for k in ALL_FEATURE_KEYS} == {k: row_b[k] for k in ALL_FEATURE_KEYS}
        assert row_a["start_time"] == row_b["start_time"]


def test_label_follows_team_zero():
    payload = make_payload()
    payload["match_info"]["winning_team"] = 1
    assert {r["label"] for r in snapshot_rows(payload)} == {0}
    payload["match_info"]["winning_team"] = None
    with pytest.raises(PayloadError):
        snapshot_rows(payload)


def test_feature_values_as_of_t():
    rows = rows_by_time(make_payload())
    r180, r360, r540 = rows[180.0], rows[360.0], rows[540.0]
    # souls: six players per team, base 1000 (amber) / 900 (sapphire) per snapshot index
    assert r180["amber_souls"] == 6 * 1000 + sum(range(1, 7))
    assert r360["sapphire_souls"] == 6 * 1800 + sum(range(7, 13))
    assert r180["amber_souls_180s"] == r180["amber_souls"]  # first window starts at 0 souls
    assert r360["amber_souls_180s"] == 6000.0
    # kills come from the opponent's death_details, not the (wrong) top-level 99
    assert (r180["amber_kills"], r360["amber_kills"], r540["amber_kills"]) == (1.0, 3.0, 3.0)
    assert (r180["sapphire_kills"], r360["sapphire_kills"]) == (0.0, 1.0)  # death at t == 360
    assert (r360["amber_kills_180s"], r540["amber_kills_180s"]) == (2.0, 0.0)
    assert r180["amber_kills_180s"] == 1.0
    # alive: one sapphire player with two overlapping deaths counts once; amber died at 360
    assert (r360["sapphire_alive"], r360["amber_alive"]) == (5.0, 5.0)
    assert (r180["sapphire_alive"], r540["sapphire_alive"]) == (6.0, 6.0)
    # objectives are counted on the owner's side, only once destroyed (0 = standing)
    assert (r180["sapphire_guardians_lost"], r360["sapphire_guardians_lost"]) == (0.0, 1.0)
    assert r540["sapphire_guardians_lost"] == 1.0  # the second falls at 541
    assert (r360["amber_guardians_lost"], r540["amber_walkers_lost"]) == (1.0, 0.0)
    assert r540["sapphire_walkers_lost"] == 1.0
    assert r540["sapphire_base_lost"] == 0.0  # base objectives fall after 540
    assert (r360["amber_mid_boss"], r540["amber_mid_boss"], r540["sapphire_mid_boss"]) == (0, 1, 0)


@pytest.mark.parametrize("shape", ["per_match", "bulk"])
def test_timestamp_audit_future_events_never_change_a_row(shape):
    """Leakage audit: rewrite everything after t and the row at t must stay identical."""
    payload = make_payload(shape)
    baseline = rows_by_time(payload)
    for t in (180, 360):
        future = copy.deepcopy(payload)
        info = future.get("match_info", future)
        team0, team1 = (0, 1) if shape == "per_match" else ("Team0", "Team1")
        for player in info["players"]:
            for sample in player["stats"]:
                if sample["time_stamp_s"] > t:
                    sample["net_worth"] += 50_000
            player["death_details"] = [
                d for d in player["death_details"] if d["game_time_s"] <= t
            ] + [{"game_time_s": t + 1, "death_duration_s": 500, "killer_player_slot": 1}]
        for objective in info["objectives"]:
            if objective["destroyed_time_s"] == 0 or objective["destroyed_time_s"] > t:
                objective["destroyed_time_s"] = t + 1
        info["mid_boss"] = [m for m in info["mid_boss"] if m["destroyed_time_s"] <= t] + [
            {"team_killed": team1, "team_claimed": team1, "destroyed_time_s": t + 1}
        ]
        info["winning_team"] = team1 if shape == "bulk" else 1
        del team0
        changed = rows_by_time(future)[float(t)]
        for key in ALL_FEATURE_KEYS:
            assert changed[key] == baseline[float(t)][key], (t, key)


def test_snapshot_at_or_after_the_end_is_dropped():
    payload = make_payload()
    info = payload["match_info"]
    info["duration_s"] = 540  # the 540 sample is now an end-of-match sample
    assert [r["game_time_s"] for r in snapshot_rows(payload)] == [180.0, 360.0]


def test_malformed_payloads_raise():
    payload = make_payload()
    payload["match_info"]["players"][0]["stats"].pop()
    with pytest.raises(PayloadError):
        normalize_match(payload)
    payload = make_payload()
    payload["match_info"]["players"].pop()
    with pytest.raises(PayloadError):
        normalize_match(payload)


def test_swap_sides_mirrors_every_side_feature():
    row = snapshot_rows(make_payload())[1]
    swapped = swap_sides({k: row[k] for k in ALL_FEATURE_KEYS})
    assert swapped["amber_souls"] == row["sapphire_souls"]
    assert swapped["sapphire_kills"] == row["amber_kills"]
    assert swapped["game_time_s"] == row["game_time_s"]
    assert swap_sides(swapped) == {k: row[k] for k in ALL_FEATURE_KEYS}


def test_tier_keys_are_nested():
    assert tier_feature_keys(0) == ("game_time_s",)
    assert set(tier_feature_keys(1)) < set(tier_feature_keys(2)) < set(tier_feature_keys(3))
    assert len(ALL_FEATURE_KEYS) == 19


@pytest.mark.parametrize("shape", ["per_match", "bulk"])
def test_mid_boss_claim_is_credited_only_once_observable(shape):
    """Review r1 #4: the API stamps the kill time; the claimant is visible 4-10 s later."""
    team0 = 0 if shape == "per_match" else "Team0"
    team1 = 1 if shape == "per_match" else "Team1"

    def amber_claims_at(kill_time):
        payload = make_payload(shape)
        info = payload.get("match_info", payload)
        # killed by sapphire, later claimed by amber: the kill alone does not tell the claimant
        info["mid_boss"] = [
            {"team_killed": team1, "team_claimed": team0, "destroyed_time_s": kill_time}
        ]
        row = rows_by_time(payload)[360.0]
        return row["amber_mid_boss"], row["sapphire_mid_boss"]

    assert amber_claims_at(360) == (0.0, 0.0)  # killed exactly at the snapshot: unknown yet
    assert amber_claims_at(360 - MID_BOSS_CLAIM_DELAY_S + 1) == (0.0, 0.0)
    assert amber_claims_at(360 - MID_BOSS_CLAIM_DELAY_S) == (1.0, 0.0)


@pytest.mark.parametrize("shape", ["per_match", "bulk"])
@pytest.mark.parametrize("collection", ["death_details", "objectives", "mid_boss"])
def test_missing_event_collections_are_not_observed_zeros(shape, collection):
    """Review r1 #17: an absent collection is unknown, so the payload yields no rows."""
    payload = make_payload(shape)
    info = payload.get("match_info", payload)
    if collection == "death_details":
        del info["players"][4]["death_details"]
    else:
        del info[collection]
    with pytest.raises(PayloadError, match=collection):
        snapshot_rows(payload)
    # An explicit empty list is an observation ("nothing happened") and is fine.
    payload = make_payload(shape)
    info = payload.get("match_info", payload)
    info["mid_boss"] = []
    for player in info["players"]:
        player["death_details"] = []
    rows = snapshot_rows(payload)
    assert rows[0]["amber_kills"] == 0.0 and rows[0]["amber_mid_boss"] == 0.0


def test_rows_carry_label_provenance():
    assert {row["label_source"] for row in snapshot_rows(make_payload())} == {"api"}
