"""Chronological, group-aware splits. Rows are never split; groups never straddle a boundary."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Split:
    train: pd.DataFrame
    val: pd.DataFrame
    test: pd.DataFrame
    cut_val: int  # first start_time allowed in validation
    cut_test: int  # first start_time allowed in test
    purged_groups: int  # groups dropped because they straddle a cut

    def parts(self) -> dict[str, pd.DataFrame]:
        return {"train": self.train, "val": self.val, "test": self.test}


def chrono_split(frame: pd.DataFrame, fractions: tuple[float, float] = (0.7, 0.15)) -> Split:
    """Split by ``group`` in time order: train < validation < test by ``start_time``.

    Groups (a DLNS series, or a single ranked match) are ordered by their first start time and
    the cut times are taken at the requested fractions of groups. A group whose games fall on
    both sides of a cut is purged, so every training game starts before every validation game
    and every validation game before every test game.
    """
    spans = frame.groupby("group")["start_time"].agg(["min", "max"]).sort_values(["min", "max"])
    n = len(spans)
    i_val, i_test = int(n * fractions[0]), int(n * (fractions[0] + fractions[1]))
    if not 0 < i_val < i_test < n:
        raise ValueError(f"cannot split {n} groups with fractions {fractions}")
    cut_val, cut_test = int(spans["min"].iloc[i_val]), int(spans["min"].iloc[i_test])
    train_groups = spans.index[spans["max"] < cut_val]
    val_groups = spans.index[(spans["min"] >= cut_val) & (spans["max"] < cut_test)]
    test_groups = spans.index[spans["min"] >= cut_test]
    purged = n - len(train_groups) - len(val_groups) - len(test_groups)
    return Split(
        train=frame[frame["group"].isin(train_groups)],
        val=frame[frame["group"].isin(val_groups)],
        test=frame[frame["group"].isin(test_groups)],
        cut_val=cut_val,
        cut_test=cut_test,
        purged_groups=purged,
    )


def assert_no_leakage(split: Split) -> None:
    """Raise when the split shares a match or group, or is not strictly chronological."""
    parts = split.parts()
    names = list(parts)
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            for column in ("match_id", "group"):
                shared = set(parts[a][column]) & set(parts[b][column])
                if shared:
                    raise AssertionError(
                        f"{column} shared between {a} and {b}: {sorted(shared)[:5]}"
                    )
    if not (
        split.train["start_time"].max() < split.val["start_time"].min()
        and split.val["start_time"].max() < split.test["start_time"].min()
    ):
        raise AssertionError("split is not strictly chronological")
