"""The labeling pipeline as file-based steps, each writing the tables under ``outputs/``.

1. :func:`run_graph_matching`: snapshots, communities and the Jaccard audit list.
2. :func:`run_identity`: observation IDs, identity transitions, identity groups, final groups.
3. :func:`run_events`: lifecycle events, final groups with their events, overlap tables.
4. :func:`run_stage_analysis`: ``(u, g, t)`` tables and classic / event-based stages.

The ``write_*`` functions take the in-memory objects, so the same tables can be written
from a :class:`~dynamic_group_labeling.labeling.LabelingResult`.
"""

from __future__ import annotations

import csv
import json
from functools import partial
from pathlib import Path

import pandas as pd

from .communities import CommunityRecord, detect_communities, detect_snapshot_communities, match_snapshots
from .events import classify_events, final_community_event_rows, overlap_history_rows, overlap_summary_rows
from .identity import (
    assign_ids,
    build_identity_groups,
    final_community_rows,
    final_labeled_community_rows,
    identified_community_rows,
    identity_group_rows,
)
from .io import (
    group_timestamp_rows,
    load_final_communities,
    load_identified_communities,
    load_snapshots,
    membership_rows,
    read_csv,
    write_csv,
)
from .segmentation import build_system, build_system_data, classic_stage_rows, event_stage_rows, stage_summary_rows
from .snapshots import SnapshotWindow, make_windows

APPROACHES = ["cumulative", "interval", "overlap"]

FINAL_GROUP_FIELDS = [
    "identity_group",
    "birth_snapshot",
    "last_snapshot",
    "lifespan_snapshots",
    "final_size",
    "observation_ids",
    "observation_count",
    "events",
]

STAGE_FIELDS = [
    "approach",
    "method",
    "identity_group",
    "stage_index",
    "t_start",
    "t_end",
    "length",
    "stage_type",
    "start_size",
    "end_size",
    "global_P",
    "global_C",
    "global_L",
    "global_R",
    "global_N",
    "global_growth",
    "global_churn",
    "global_revitalization",
    "global_prosp_stability",
    "global_retro_stability",
    "solidity",
    "density",
    "segmentation_error",
]

EVENT_SUMMARY_FIELDS = [
    "approach",
    "identity_group",
    "birth_snapshot",
    "last_snapshot",
    "lifespan_snapshots",
    "split_merge_event_rows",
    "split_merge_transition_breakpoints",
    "event_based_stage_count",
    "point_observation_count",
    "segment_bounds",
]


# --------------------------------------------------------------------------- step 1
def write_snapshot_outputs(
    output_dir: Path,
    approach: str,
    snapshots: list[list[CommunityRecord]],
    stats_rows: list[dict],
    matches: list[dict],
) -> None:
    """Write ``snapshot_stats.csv``, ``communities.csv`` and ``matches.csv``."""
    community_rows = []
    for snapshot in snapshots:
        for community in snapshot:
            community_rows.append(
                {
                    "approach": approach,
                    "snapshot_index": community.snapshot_index,
                    "snapshot_label": community.snapshot_label,
                    "window_start_ts": community.window_start_ts,
                    "window_end_ts": community.window_end_ts,
                    "local_id": community.local_id,
                    "size": len(community.nodes),
                    "nodes_json": json.dumps(sorted(community.nodes)),
                }
            )

    base = output_dir / approach
    write_csv(
        base / "snapshot_stats.csv",
        stats_rows,
        ["approach", "snapshot_index", "snapshot_label", "start_day", "end_day", "temporal_edges", "nodes", "weighted_edges", "communities"],
    )
    write_csv(
        base / "communities.csv",
        community_rows,
        ["approach", "snapshot_index", "snapshot_label", "window_start_ts", "window_end_ts", "local_id", "size", "nodes_json"],
    )
    write_csv(
        base / "matches.csv",
        matches,
        [
            "from_snapshot",
            "to_snapshot",
            "from_local_id",
            "to_local_id",
            "overlap_size",
            "jaccard",
            "prev_size",
            "curr_size",
        ],
    )


def run_graph_matching(
    edges: pd.DataFrame,
    approach: str,
    output_dir: Path,
    cutoff_days: int,
    snapshot_days: int,
    overlap_fraction: float,
    seed: int,
    resolution: float,
    min_community_size: int,
    match_threshold: float,
    windows: list[SnapshotWindow] | None = None,
) -> None:
    """Step 1 for one snapshot construction approach."""
    if windows is None:
        windows = make_windows(approach, cutoff_days, snapshot_days, overlap_fraction)
    detector = partial(detect_communities, seed=seed, resolution=resolution, min_size=min_community_size)
    snapshots, stats_rows = detect_snapshot_communities(edges, approach, windows, detector)
    matches = match_snapshots(snapshots, match_threshold)
    write_snapshot_outputs(output_dir, approach, snapshots, stats_rows, matches)


# --------------------------------------------------------------------------- step 2
def write_identity_outputs(
    base: Path,
    snapshots: list[list[CommunityRecord]],
    assigned_ids: dict[tuple[int, int], str],
    transitions: list[dict],
    groups: dict[str, dict],
    observation_to_group: dict[str, str],
) -> None:
    """Write the identity tables of one approach into ``base``."""
    write_csv(
        base / "identified_communities.csv",
        identified_community_rows(snapshots, assigned_ids, observation_to_group),
        [
            "approach",
            "snapshot_index",
            "snapshot_label",
            "window_start_ts",
            "window_end_ts",
            "local_id",
            "observation_id",
            "identity_group",
            "size",
            "nodes_json",
        ],
    )
    write_csv(
        base / "identity_transitions.csv",
        transitions,
        [
            "approach",
            "snapshot_index",
            "local_id",
            "observation_id",
            "decision",
            "from_snapshot",
            "from_local_id",
            "from_observation_id",
            "overlap_size",
            "jaccard",
            "prospective_stability",
            "retrospective_stability",
            "candidate_parent_local_ids",
            "candidate_parent_observation_ids",
        ],
    )
    group_fields = [
        "identity_group",
        "status",
        "birth_snapshot",
        "last_snapshot",
        "lifespan_snapshots",
        "observation_ids",
        "observation_count",
    ]
    write_csv(base / "identity_groups.csv", identity_group_rows(groups), group_fields)
    write_csv(
        base / "final_communities.csv",
        final_community_rows(groups, snapshots, assigned_ids, observation_to_group),
        FINAL_GROUP_FIELDS,
    )
    write_csv(
        base / "final_labeled_communities.csv",
        final_labeled_community_rows(snapshots, assigned_ids, observation_to_group),
        [
            "identity_group",
            "final_observation_id",
            "snapshot_index",
            "snapshot_label",
            "local_id",
            "size",
            "nodes_json",
        ],
    )


def load_approach_snapshots(input_dir: Path, approach: str) -> list[list[CommunityRecord]]:
    """Load ``communities.csv`` of one approach written by step 1."""
    input_path = input_dir / approach / "communities.csv"
    loaded_approach, snapshots = load_snapshots(input_path)
    if loaded_approach and loaded_approach != approach:
        raise ValueError(
            f"Expected approach {approach!r}, found {loaded_approach!r} in {input_path}."
        )
    return snapshots


def run_identity(
    input_dir: Path,
    output_dir: Path,
    approach: str,
    jaccard_threshold: float,
    stability_threshold: float,
) -> None:
    """Step 2 for one approach: assign IDs and write the auditable identity tables."""
    snapshots = load_approach_snapshots(input_dir, approach)
    assigned_ids, transitions = assign_ids(
        snapshots,
        approach=approach,
        jaccard_threshold=jaccard_threshold,
        stability_threshold=stability_threshold,
    )
    groups, observation_to_group = build_identity_groups(snapshots, assigned_ids, transitions)
    write_identity_outputs(output_dir / approach, snapshots, assigned_ids, transitions, groups, observation_to_group)


# --------------------------------------------------------------------------- step 3
def write_event_outputs(
    base: Path,
    snapshots: list[list[CommunityRecord]],
    assigned_ids: dict[tuple[int, int], str],
    groups: dict[str, dict],
    observation_to_group: dict[str, str],
    events: list[dict],
) -> None:
    """Write the event tables of one approach into ``base``."""
    overlaps = overlap_history_rows(snapshots, assigned_ids, observation_to_group)
    write_csv(
        base / "community_events.csv",
        events,
        [
            "approach",
            "event_id",
            "event_type",
            "from_snapshot",
            "to_snapshot",
            "source_local_ids",
            "source_observation_ids",
            "target_local_ids",
            "target_observation_ids",
            "source_count",
            "target_count",
            "overlap_sizes",
            "jaccard_scores",
            "prospective_stabilities",
            "retrospective_stabilities",
            "relation_qualifiers",
        ],
    )
    write_csv(
        base / "final_communities.csv",
        final_community_event_rows(groups, events, observation_to_group, snapshots, assigned_ids),
        FINAL_GROUP_FIELDS,
    )
    write_csv(
        base / "community_overlap_history.csv",
        overlaps,
        [
            "from_snapshot",
            "to_snapshot",
            "source_observation_id",
            "target_observation_id",
            "source_identity_group",
            "target_identity_group",
            "overlap_size",
            "source_overlap_pct",
            "target_overlap_pct",
            "jaccard",
        ],
    )
    write_csv(
        base / "community_overlap_summary.csv",
        overlap_summary_rows(overlaps),
        [
            "observation_id",
            "overlapped_identity_groups",
            "overlapped_group_count",
        ],
    )


def run_events(
    input_dir: Path,
    output_dir: Path,
    approach: str,
    jaccard_threshold: float,
    stability_threshold: float,
) -> None:
    """Step 3 for one approach: classify the lifecycle events and write the event tables."""
    snapshots = load_approach_snapshots(input_dir, approach)
    assigned_ids, transitions = assign_ids(
        snapshots,
        approach=approach,
        jaccard_threshold=jaccard_threshold,
        stability_threshold=stability_threshold,
    )
    groups, observation_to_group = build_identity_groups(snapshots, assigned_ids, transitions)
    events = classify_events(
        snapshots,
        approach=approach,
        assigned_ids=assigned_ids,
        stability_threshold=stability_threshold,
    )
    write_event_outputs(output_dir / approach, snapshots, assigned_ids, groups, observation_to_group, events)


def combine_final_communities(output_dir: Path, approaches: list[str]) -> None:
    """Write one final-community table containing every selected approach."""
    rows = []
    for approach in approaches:
        path = output_dir / approach / "final_communities.csv"
        if not path.exists():
            continue
        with path.open(newline="") as handle:
            for row in csv.DictReader(handle):
                rows.append({"approach": approach, **row})

    write_csv(
        output_dir / "final_communities_all_approaches.csv",
        rows,
        ["approach", *FINAL_GROUP_FIELDS],
    )


# --------------------------------------------------------------------------- step 4
def run_stage_analysis(
    input_dir: Path,
    output_dir: Path,
    approach: str,
    max_error: float,
) -> tuple[list[dict], list[dict]]:
    """Step 4 for one approach: ``(u, g, t)`` tables, classic and event-based stages."""
    communities = load_identified_communities(input_dir, approach)
    final_rows = load_final_communities(input_dir, approach)

    system = build_system(build_system_data(communities), perform_checks=True)

    membership = membership_rows(communities)
    group_sizes = group_timestamp_rows(communities)
    classic = classic_stage_rows(approach, system, max_error)
    event_based, event_summary = event_stage_rows(approach, system, final_rows)

    approach_dir = output_dir / approach
    write_csv(
        approach_dir / "labeled_group_memberships_u_g_t.csv",
        membership,
        [
            "approach",
            "user_id",
            "identity_group",
            "snapshot_index",
            "snapshot_label",
            "observation_id",
        ],
    )
    write_csv(
        approach_dir / "labeled_group_sizes_by_timestamp.csv",
        group_sizes,
        [
            "approach",
            "identity_group",
            "snapshot_index",
            "snapshot_label",
            "observation_id",
            "member_count",
        ],
    )
    write_csv(approach_dir / "classic_stage_segments.csv", classic, STAGE_FIELDS)
    write_csv(approach_dir / "event_based_stage_segments.csv", event_based, STAGE_FIELDS)
    write_csv(approach_dir / "event_based_segmentation_summary.csv", event_summary, EVENT_SUMMARY_FIELDS)
    return classic, event_based


def combine_stage_outputs(output_dir: Path, approaches: list[str]) -> None:
    """Combined stage-type counts and event-segmentation summary over the approaches."""
    combined_stages = []
    combined_summary = []
    for approach in approaches:
        approach_dir = output_dir / approach
        for filename in ["classic_stage_segments.csv", "event_based_stage_segments.csv"]:
            path = approach_dir / filename
            if path.exists():
                combined_stages.extend(read_csv(path))
        summary_path = approach_dir / "event_based_segmentation_summary.csv"
        if summary_path.exists():
            combined_summary.extend(read_csv(summary_path))

    if combined_stages:
        write_csv(
            output_dir / "stage_type_summary.csv",
            stage_summary_rows(combined_stages),
            ["approach", "method", "stage_type", "stage_count"],
        )
    if combined_summary:
        write_csv(
            output_dir / "event_based_segmentation_summary_all_approaches.csv",
            combined_summary,
            EVENT_SUMMARY_FIELDS,
        )
