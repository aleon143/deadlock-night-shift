"""Tests for the K/D/A source rule: top-level values are authoritative."""

from __future__ import annotations

import pytest

from dlns.api import MatchMetadata
from dlns.domain import Kda, final_kda


def test_top_level_deaths_win_over_last_snapshot(matches: dict[int, MatchMetadata]) -> None:
    player = matches[152324662].match_info.player_in_slot(12)
    last = player.stats[-1]
    assert last.time_stamp_s == 2591
    assert last.deaths == 6
    assert final_kda(player) == Kda(kills=0, deaths=4, assists=22)
    assert final_kda(player).deaths == len(player.death_details)


def test_final_kda_matches_death_details_everywhere(matches: dict[int, MatchMetadata]) -> None:
    for meta in matches.values():
        for player in meta.match_info.players:
            assert final_kda(player).deaths == len(player.death_details)


@pytest.mark.parametrize(
    ("kda", "ratio"), [(Kda(0, 4, 22), 5.5), (Kda(3, 0, 1), 4.0), (Kda(0, 0, 0), 0.0)]
)
def test_kda_ratio(kda: Kda, ratio: float) -> None:
    assert kda.ratio == pytest.approx(ratio)
