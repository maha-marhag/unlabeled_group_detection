"""Input validation and the real-data regression of the public API."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from dynamic_group_labeling import label_dynamic_groups
from dynamic_group_labeling.snapshots import SECONDS_PER_DAY, SnapshotWindow, load_edges

DATASET = Path(__file__).resolve().parents[2] / "dataset" / "email-Eu-core-temporal.txt"


def small_edges() -> pd.DataFrame:
    rows = [(u, v, day * SECONDS_PER_DAY) for day in range(40) for u in range(5) for v in range(u + 1, 5)]
    return pd.DataFrame(rows, columns=["src", "dst", "ts"])


def test_unknown_approach_is_rejected_even_with_explicit_windows() -> None:
    windows = [SnapshotWindow(0, "w0", 0, 20 * SECONDS_PER_DAY), SnapshotWindow(1, "w1", 20 * SECONDS_PER_DAY, 40 * SECONDS_PER_DAY)]
    with pytest.raises(ValueError, match="Unknown approach"):
        label_dynamic_groups(small_edges(), "bogus", windows=windows)


def test_missing_and_non_integer_columns_are_rejected() -> None:
    with pytest.raises(ValueError, match="lacks the column"):
        label_dynamic_groups(small_edges().rename(columns={"ts": "time"}), "interval")
    with pytest.raises(ValueError, match="integer column"):
        label_dynamic_groups(small_edges().assign(src=lambda d: d["src"].astype(str)), "interval")
    with pytest.raises(ValueError, match="empty"):
        label_dynamic_groups(small_edges().iloc[0:0], "interval")


def test_windows_must_be_indexed_in_order() -> None:
    windows = [SnapshotWindow(1, "w1", 0, 20 * SECONDS_PER_DAY), SnapshotWindow(2, "w2", 20 * SECONDS_PER_DAY, 40 * SECONDS_PER_DAY)]
    with pytest.raises(ValueError, match="indexed 0, 1, 2"):
        label_dynamic_groups(small_edges(), "interval", windows=windows)


def test_window_longer_than_the_data_is_rejected() -> None:
    with pytest.raises(ValueError, match="No snapshot window fits"):
        label_dynamic_groups(small_edges(), "interval", snapshot_days=1000)


def test_cutoff_defaults_to_the_data_extent() -> None:
    result = label_dynamic_groups(small_edges(), "interval", snapshot_days=20)
    assert [w.end_ts for w in result.windows] == [20 * SECONDS_PER_DAY, 40 * SECONDS_PER_DAY]


def test_custom_detector_is_used() -> None:
    def one_community(graph):
        return [frozenset(int(n) for n in graph.nodes)] if graph.number_of_nodes() else []

    result = label_dynamic_groups(small_edges(), "interval", snapshot_days=20, detector=one_community)
    assert [len(s) for s in result.snapshots] == [1, 1]
    assert len(result.final_groups) == 1 and result.final_groups[0]["lifespan_snapshots"] == 2


def test_to_system_without_final_groups_raises_a_clear_error() -> None:
    def nothing(graph):
        return []

    result = label_dynamic_groups(small_edges(), "interval", snapshot_days=20, detector=nothing)
    with pytest.raises(ValueError, match="No \\(u, g, t\\) memberships"):
        result.to_system()


@pytest.mark.skipif(not DATASET.exists(), reason="Email-EU-core data set not available")
@pytest.mark.parametrize(
    "approach, snapshots, final_groups, membership_rows",
    [("cumulative", 10, 15, 7843), ("interval", 10, 17, 5450), ("overlap", 20, 17, 8556)],
)
def test_study_results_are_reproduced(approach: str, snapshots: int, final_groups: int, membership_rows: int) -> None:
    edges = load_edges(DATASET, cutoff_days=526)
    result = label_dynamic_groups(edges, approach)
    assert len(result.windows) == snapshots
    assert len(result.final_groups) == final_groups
    assert len(result.memberships()) == membership_rows
