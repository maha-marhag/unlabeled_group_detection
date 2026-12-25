"""End to end: temporal edges -> labeled groups -> framework System -> stages.

A synthetic edge list with known dynamics: cliques A (12 members) and B (8 members)
merge at the fourth window, clique C splits into C1 (6) and C2 (4) at the fifth.
"""

from __future__ import annotations

import itertools
from pathlib import Path

import pandas as pd

from dynamic_group_labeling import label_dynamic_groups
from dynamic_group_labeling.pipeline import run_events, run_graph_matching, run_identity, run_stage_analysis
from dynamic_group_labeling.segmentation import classic_stages, event_stages, parse_major_event_boundaries
from dynamic_group_labeling.snapshots import SECONDS_PER_DAY

A, B, C1, C2 = range(0, 12), range(12, 20), range(20, 26), range(26, 30)
CUTOFF_DAYS, WINDOW_DAYS = 100, 20  # five interval windows ending at days 20, 40, ..., 100


def synthetic_edges() -> pd.DataFrame:
    rows = []

    def clique(nodes, day):
        for u, v in itertools.combinations(nodes, 2):
            rows.append((u, v, day * SECONDS_PER_DAY + u))

    for day in range(CUTOFF_DAYS):
        if day < 60:
            clique(A, day)
            clique(B, day)
        else:
            clique([*A, *B], day)
        if day < 80:
            clique([*C1, *C2], day)
        else:
            clique(C1, day)
            clique(C2, day)
    return pd.DataFrame(rows, columns=["src", "dst", "ts"]).sort_values("ts", kind="mergesort")


def label(edges):
    return label_dynamic_groups(edges, "interval", cutoff_days=CUTOFF_DAYS, snapshot_days=WINDOW_DAYS,
                                min_community_size=3)


def test_memberships_feed_the_framework_system() -> None:
    result = label(synthetic_edges())
    memberships = result.memberships()

    assert len(result.windows) == 5
    assert memberships and all(group.startswith("c") for _, group, _ in memberships)
    system = result.to_system()
    assert set(system.group_profiles) == {group for _, group, _ in memberships}
    assert system.dates == [0, 1, 2, 3, 4]


def test_event_boundaries_match_the_event_history_of_the_final_rows() -> None:
    result = label(synthetic_edges())
    boundaries = result.event_boundaries()
    final_rows = {row["identity_group"]: row for row in result.final_groups}

    for group, row in final_rows.items():
        parsed, _, _ = parse_major_event_boundaries(row)
        assert boundaries.get(group, []) == parsed

    merged = {group for (u, group, t) in result.memberships() if u == 0 and t == 4}.pop()
    split = {group for (u, group, t) in result.memberships() if u == 20 and t == 4}.pop()
    assert 3 in boundaries[merged]
    assert 4 in boundaries[split]


def test_both_segmentations_return_framework_stages() -> None:
    result = label(synthetic_edges())
    system = result.to_system()
    boundaries = result.event_boundaries()

    for name, profile in system.group_profiles.items():
        classic = classic_stages(profile, max_error=100)
        event_based = event_stages(profile, boundaries.get(name, []))
        for stage in [*classic, *event_based]:
            assert stage.t_start < stage.t_end
            assert isinstance(stage.stage_type, str) and stage.stage_type
        if len(profile.presence_dates) > 1:
            assert classic and event_based
            assert event_based[0].t_start == profile.presence_dates[0]
            assert event_based[-1].t_end == profile.presence_dates[-1]


def test_in_memory_result_writes_the_same_tables_as_the_file_pipeline(tmp_path: Path) -> None:
    edges = synthetic_edges()
    files = tmp_path / "files"
    run_graph_matching(edges, "interval", files / "graph_matching", CUTOFF_DAYS, WINDOW_DAYS, 0.5,
                       seed=42, resolution=1.0, min_community_size=3, match_threshold=0.5)
    run_identity(files / "graph_matching", files / "stage_identification", "interval", 0.0, 0.4)
    run_events(files / "graph_matching", files / "stage_identification", "interval", 0.0, 0.4)

    memory = tmp_path / "memory"
    label(edges).write_outputs(memory)

    written = sorted(path.relative_to(files) for path in files.rglob("*.csv"))
    assert written == sorted(path.relative_to(memory) for path in memory.rglob("*.csv"))
    for relative in written:
        assert (files / relative).read_bytes() == (memory / relative).read_bytes(), relative


def test_file_based_stage_analysis_agrees_with_the_api(tmp_path: Path) -> None:
    edges = synthetic_edges()
    result = label(edges)
    result.write_outputs(tmp_path)
    classic_rows, event_rows = run_stage_analysis(tmp_path / "stage_identification", tmp_path / "stage_analysis",
                                                  "interval", max_error=100)

    system = result.to_system()
    boundaries = result.event_boundaries()
    assert len(event_rows) == sum(len(event_stages(p, boundaries.get(g, []))) for g, p in system.group_profiles.items())
    assert len(classic_rows) == sum(len(classic_stages(p, 100)) for p in system.group_profiles.values())
