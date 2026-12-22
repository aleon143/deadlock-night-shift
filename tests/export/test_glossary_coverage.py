"""Every glossary metric is pinned by at least one named, hand-computed unit test (plan §20).

``COVERAGE`` maps each ``metric_id`` of ``src/dlns/export/glossary.json`` to the pytest node ids
that check its formula, denominator or rule. The test fails when a glossary metric has no entry,
when an entry names a metric the glossary no longer has, or when a node id does not name a test
function that exists. The browser mirror (``site/src/lib/metrics.ts``) is held to the same
numbers by ``site/tests/payload-parity.test.ts`` and ``site/tests/metrics.test.ts``.
"""

from __future__ import annotations

import ast
from functools import cache
from pathlib import Path

import pytest

from dlns.export.glossary import glossary_entries

ROOT = Path(__file__).resolve().parents[2]

METRICS = "tests/export/test_metrics.py"
FACTS = "tests/db/test_facts.py"
MVP = "tests/export/test_mvp.py"
RECAP = "tests/export/test_recap.py"

COVERAGE: dict[str, tuple[str, ...]] = {
    "games": (
        f"{METRICS}::test_player_games_and_win_rate_sum_before_dividing",
        f"{FACTS}::test_player_facts_sum_across_matches",
        f"{FACTS}::test_scope_keeps_only_eligible_statuses",
    ),
    "win_rate": (
        f"{METRICS}::test_wilson_matches_hand_computation",
        f"{METRICS}::test_player_games_and_win_rate_sum_before_dividing",
        f"{METRICS}::test_rate_with_empty_denominator_is_unavailable",
    ),
    "series_result": (
        "tests/registry/test_registry_series_result.py::test_awarded_winner_beats_game_count",
        "tests/registry/test_registry_series_result.py::"
        "test_inferred_when_completed_and_win_condition_met",
        "tests/registry/test_registry_series_result.py::test_partial_series_is_unresolved",
        "tests/registry/test_registry_series_result.py::"
        "test_more_wins_is_not_enough_below_the_win_condition",
        "tests/export/test_series.py::test_toy_series_is_loaded_from_the_database",
    ),
    "kda": (f"{METRICS}::test_kda_sums_before_dividing_and_floors_deaths",),
    "souls_per_min": (
        f"{METRICS}::test_souls_and_healing_per_min_sum_both_terms_over_counted_rows",
    ),
    "damage_per_min": (
        f"{METRICS}::test_per_minute_drops_abandons_and_missing_values_from_both_terms",
        f"{FACTS}::test_team_facts_comeback_and_incomplete_damage",
    ),
    "healing_per_min": (
        f"{METRICS}::test_souls_and_healing_per_min_sum_both_terms_over_counted_rows",
    ),
    "objective_damage": (
        f"{METRICS}::test_objective_damage_is_a_team_mean_and_never_a_player_stat",
        f"{FACTS}::test_team_facts_for_real_match",
    ),
    "soul_lead_720": (
        f"{METRICS}::test_per_game_averages_recorded_rows_only",
        f"{FACTS}::test_team_facts_for_real_match",
    ),
    "first_guardian_rate": (
        f"{METRICS}::test_team_rates_use_their_own_denominators",
        f"{FACTS}::test_first_guardian_regression_fixture",
        f"{FACTS}::test_first_guardian_is_undecided_when_both_sides_take_one_in_the_same_second",
    ),
    "mid_boss_control": (
        f"{METRICS}::test_team_rates_use_their_own_denominators",
        f"{FACTS}::test_team_facts_for_real_match",
    ),
    "comeback_rate": (
        f"{METRICS}::test_team_rates_use_their_own_denominators",
        f"{FACTS}::test_team_facts_comeback_and_incomplete_damage",
        f"{FACTS}::test_comeback_is_undecided_without_complete_snapshots",
    ),
    "elo": (
        "tests/export/test_elo.py::test_expected_score_and_update",
        "tests/export/test_elo.py::test_three_game_toy_history",
        "tests/export/test_elo.py::test_games_replay_in_start_time_order_then_match_id",
    ),
    "side_win_rate": (
        f"{METRICS}::test_side_win_rates_count_each_side_on_its_own",
        f"{FACTS}::test_team_facts_sum_over_scope",
    ),
    "pick_rate": (
        f"{METRICS}::test_hero_pick_rate_has_no_low_sample_flag",
        f"{FACTS}::test_hero_pick_rate_inputs_follow_side_rule",
    ),
    "hero_win_rate": (f"{METRICS}::test_hero_win_rate_is_wins_over_picks",),
    "ban_rate": (
        f"{METRICS}::test_ban_rate_is_bans_over_drafted_matches",
        f"{METRICS}::test_ban_rate_without_a_draft_is_unavailable",
        "tests/export/test_bans.py::test_banned_only_heroes_are_listed_without_a_win_rate",
    ),
    "percentile": (
        f"{METRICS}::test_percentile_ranks_from_the_bottom_with_ties_sharing_the_lower_rank",
        "tests/export/test_percentile_parity.py::test_python_percentile_reproduces_the_shared_cases",
    ),
    "mvps": (
        f"{MVP}::test_estimate_is_the_winners_best_player_by_mvp_points",
        f"{MVP}::test_estimate_weights_and_ties",
        f"{MVP}::test_the_games_own_pick_beats_the_estimate",
    ),
    "series_mvp": (
        f"{MVP}::test_series_mvp_has_the_most_match_mvps_of_the_winning_team",
        f"{MVP}::test_series_mvp_tie_breaks",
        f"{MVP}::test_no_series_mvp_without_a_winner_or_a_winning_mvp",
    ),
    "event_mvp": (
        f"{RECAP}::test_event_mvp_counts_every_series_of_the_winner_and_no_other",
        f"{RECAP}::test_no_event_mvp_when_a_game_of_the_winner_is_unknown",
        f"{RECAP}::test_the_last_finals_series_decides",
    ),
    "leaderboard_total": (
        "tests/export/test_leaderboards_search.py::test_totals_rank_every_player",
    ),
    "standings": (
        "tests/export/test_entity_pages.py::test_event_standings_and_series",
        "tests/export/test_entity_pages.py::test_tied_teams_share_a_rank",
    ),
    "patch": (
        "tests/build/test_build_rules.py::test_patch_of_match_boundaries",
        "tests/build/test_build_rules.py::test_build_assigns_patches_across_a_boundary",
        "tests/build/test_build_rules.py::test_patch_one_second_after_the_start_does_not_apply",
    ),
    "win_probability": (
        "tests/winprob/test_model.py::test_score_by_hand",
        "tests/winprob/test_model.py::test_swapping_sides_gives_the_complement",
        "tests/winprob/test_model.py::test_more_souls_never_lowers_the_probability",
        "tests/winprob/test_timeline_moments.py::test_kills_alive_and_the_180_s_window",
        "tests/winprob/test_timeline_moments.py::"
        "test_structures_are_grouped_and_patron_phases_are_not_counted",
        "tests/winprob/test_timeline_moments.py::test_a_mid_boss_claim_counts_10_s_after_the_kill",
        "tests/build/test_winprob_parity.py::test_probabilities_match_the_research_model",
    ),
    "win_probability_swing": (
        "tests/winprob/test_timeline_moments.py::"
        "test_key_moments_are_the_largest_swings_of_at_least_10_points",
        "tests/winprob/test_timeline_moments.py::"
        "test_a_moment_lists_what_happened_in_its_stretch_only",
        "tests/winprob/test_credit.py::test_kills_in_the_stretch_and_assist_and_soul_gains",
        "tests/winprob/test_credit.py::test_order_is_takedowns_then_kills_then_souls",
        "tests/export/test_winprob.py::test_percentage_points_round_half_up",
        "tests/export/test_winprob.py::test_biggest_swing_record",
    ),
    "comeback": (
        "tests/export/test_comebacks.py::test_side_ranges_round_amber_once_and_mirror_sapphire",
        "tests/export/test_comebacks.py::test_comeback_and_throw_lines_are_inclusive",
        "tests/export/test_comebacks.py::"
        "test_match_comebacks_rank_by_the_losers_peak_and_name_both_teams",
        "tests/export/test_comebacks.py::test_biggest_comeback_record",
    ),
    "throw": (
        "tests/export/test_comebacks.py::test_comeback_and_throw_lines_are_inclusive",
        "tests/export/test_comebacks.py::test_team_summary_picks_the_lowest_win_and_the_highest_loss",
        "tests/export/test_comebacks.py::test_team_pages_carry_comebacks_and_throws",
    ),
}


@cache
def _test_functions(path: str) -> frozenset[str]:
    """Names of the module-level ``test_*`` functions of a test file."""
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"), filename=path)
    return frozenset(
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    )


def _glossary_ids() -> list[str]:
    return [str(entry["metric_id"]) for entry in glossary_entries()]


def test_every_glossary_metric_has_a_test() -> None:
    missing = [metric for metric in _glossary_ids() if not COVERAGE.get(metric)]
    assert missing == [], f"glossary metrics without a mapped test: {missing}"


def test_the_table_names_only_glossary_metrics() -> None:
    stale = sorted(set(COVERAGE) - set(_glossary_ids()))
    assert stale == [], f"COVERAGE names metrics the glossary does not have: {stale}"


@pytest.mark.parametrize("node_id", sorted({node for nodes in COVERAGE.values() for node in nodes}))
def test_mapped_test_exists(node_id: str) -> None:
    path, _, name = node_id.partition("::")
    assert name.startswith("test_"), f"{node_id} does not name a test function"
    assert (ROOT / path).is_file(), f"{path} does not exist"
    assert name in _test_functions(path), f"{path} has no test function {name}"
