"""In-memory entry point: temporal edges in, labeled dynamic groups out."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

import pandas as pd

from .communities import CommunityRecord, Detector, detect_communities, detect_snapshot_communities, match_snapshots
from .events import classify_events, final_community_event_rows
from .identity import assign_ids, build_identity_groups
from .pipeline import write_event_outputs, write_identity_outputs, write_snapshot_outputs
from .segmentation import build_system, event_boundaries_by_group
from .snapshots import SnapshotWindow, make_windows


@dataclass
class LabelingResult:
    """Everything the labeling pipeline derives from one run.

    ``snapshots`` holds the community observations per snapshot, ``assigned_ids`` their
    observation IDs, ``transitions`` the identity decisions, ``groups`` the identity
    groups (final labels ``c01``, ``c02``, ... for the groups alive in the last snapshot,
    ``dead-...`` otherwise), ``events`` the lifecycle events.
    """

    approach: str
    windows: list[SnapshotWindow]
    snapshots: list[list[CommunityRecord]]
    snapshot_stats: list[dict]
    assigned_ids: dict[tuple[int, int], str]
    transitions: list[dict]
    groups: dict[str, dict]
    observation_to_group: dict[str, str]
    events: list[dict]
    match_threshold: float = 0.5
    _matches: list[dict] | None = field(default=None, repr=False)

    # ---- lookups
    def observation_id(self, community: CommunityRecord) -> str:
        return self.assigned_ids[(community.snapshot_index, community.local_id)]

    def group_of(self, community: CommunityRecord) -> str:
        return self.observation_to_group[self.observation_id(community)]

    @property
    def final_groups(self) -> list[dict]:
        """Final labeled groups with their lifespan, final size and event history."""
        return final_community_event_rows(
            self.groups, self.events, self.observation_to_group, self.snapshots, self.assigned_ids
        )

    @property
    def matches(self) -> list[dict]:
        """Jaccard audit list of community pairs in consecutive snapshots."""
        if self._matches is None:
            self._matches = match_snapshots(self.snapshots, self.match_threshold)
        return self._matches

    # ---- framework interface
    def memberships(self, include_dead: bool = False) -> list[tuple[int, str, int]]:
        """The ``(u, g, t)`` relation: member, group label, snapshot index.

        By default only the final labeled groups are included, as in the stage analysis
        of the pipeline. With ``include_dead`` the groups that end before the last
        snapshot are included under their ``dead-...`` label.
        """
        rows = []
        for snapshot in self.snapshots:
            for community in snapshot:
                group = self.group_of(community)
                if not include_dead and not group.startswith("c"):
                    continue
                rows.extend((member, group, community.snapshot_index) for member in sorted(community.nodes))
        return rows

    def event_boundaries(self) -> dict[str, list[int]]:
        """Split and merge snapshots per group, the boundaries of the event-based stages."""
        return event_boundaries_by_group(self.events, self.observation_to_group)

    def to_system(self, include_dead: bool = False, perform_checks: bool = True):
        """A framework ``System`` of the labeled groups with its group profiles prepared."""
        return build_system(self.memberships(include_dead), perform_checks=perform_checks)

    # ---- files
    def write_outputs(self, output_dir: Path) -> None:
        """Write the tables of pipeline steps 1 to 3 under ``output_dir``.

        ``graph_matching/{approach}/`` holds the snapshot tables and
        ``stage_identification/{approach}/`` the identity and event tables, in the
        layout of ``outputs/``.
        """
        output_dir = Path(output_dir)
        write_snapshot_outputs(output_dir / "graph_matching", self.approach, self.snapshots,
                               self.snapshot_stats, self.matches)
        base = output_dir / "stage_identification" / self.approach
        write_identity_outputs(base, self.snapshots, self.assigned_ids, self.transitions,
                               self.groups, self.observation_to_group)
        write_event_outputs(base, self.snapshots, self.assigned_ids, self.groups,
                            self.observation_to_group, self.events)


def label_dynamic_groups(
    edges: pd.DataFrame,
    approach: str = "overlap",
    *,
    cutoff_days: int = 526,
    snapshot_days: int = 50,
    overlap_fraction: float = 0.5,
    windows: list[SnapshotWindow] | None = None,
    detector: Detector | None = None,
    seed: int = 42,
    resolution: float = 1.0,
    min_community_size: int = 3,
    jaccard_threshold: float = 0.0,
    stability_threshold: float = 0.4,
    match_threshold: float = 0.5,
) -> LabelingResult:
    """Run the labeling pipeline in memory.

    ``edges`` is a temporal edge list with integer columns ``src``, ``dst`` and ``ts``
    (seconds), for example from :func:`~dynamic_group_labeling.snapshots.load_edges`.
    ``approach`` is ``"cumulative"``, ``"interval"`` or ``"overlap"``; the windows are
    ``snapshot_days`` wide and anchored at ``cutoff_days`` unless ``windows`` is given.
    ``detector`` maps a snapshot graph to its communities; the default is Louvain with
    ``seed``, ``resolution`` and ``min_community_size``. Identity and events use the
    stability threshold (either direction) after the Jaccard pre-filter.
    """
    if windows is None:
        windows = make_windows(approach, cutoff_days, snapshot_days, overlap_fraction)
    if detector is None:
        detector = partial(detect_communities, seed=seed, resolution=resolution, min_size=min_community_size)
    snapshots, stats_rows = detect_snapshot_communities(edges, approach, windows, detector)
    assigned_ids, transitions = assign_ids(
        snapshots, approach=approach, jaccard_threshold=jaccard_threshold, stability_threshold=stability_threshold
    )
    groups, observation_to_group = build_identity_groups(snapshots, assigned_ids, transitions)
    events = classify_events(snapshots, approach=approach, assigned_ids=assigned_ids,
                             stability_threshold=stability_threshold)
    return LabelingResult(
        approach=approach,
        windows=windows,
        snapshots=snapshots,
        snapshot_stats=stats_rows,
        assigned_ids=assigned_ids,
        transitions=transitions,
        groups=groups,
        observation_to_group=observation_to_group,
        events=events,
        match_threshold=match_threshold,
    )
