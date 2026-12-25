"""Labeling of unlabeled dynamic groups in temporal interaction networks.

The package turns a temporal edge list into labeled dynamic groups and hands them to
the Dynamic Groups Framework (``group_analysis``)::

    from dynamic_group_labeling import label_dynamic_groups, classic_stages, event_stages
    from dynamic_group_labeling.snapshots import load_edges

    edges = load_edges("dataset/email-Eu-core-temporal.txt", cutoff_days=526)
    result = label_dynamic_groups(edges, approach="overlap")
    system = result.to_system()                      # group_analysis.System of (u, g, t)
    boundaries = result.event_boundaries()
    for name, group in system.group_profiles.items():
        classic = classic_stages(group, max_error=100)
        event_based = event_stages(group, boundaries.get(name, []))

Modules: :mod:`snapshots` (windows and graphs), :mod:`communities` (detection and the
Jaccard audit list), :mod:`identity` (observation IDs and identity groups), :mod:`events`
(lifecycle events), :mod:`segmentation` (stages with the framework), :mod:`pipeline`
(file-based steps), :mod:`io` (CSV tables), :mod:`cli` (command lines).
"""

from .communities import CommunityRecord, detect_communities, greedy_communities, jaccard
from .events import classify_events
from .identity import assign_ids, build_identity_groups
from .labeling import LabelingResult, label_dynamic_groups
from .segmentation import build_system, classic_stages, event_boundaries_by_group, event_stages
from .snapshots import SnapshotWindow, build_graph, load_edges, make_fixed_windows, make_windows

__version__ = "0.1.0"

__all__ = [
    "CommunityRecord",
    "LabelingResult",
    "SnapshotWindow",
    "assign_ids",
    "build_graph",
    "build_identity_groups",
    "build_system",
    "classic_stages",
    "classify_events",
    "detect_communities",
    "event_boundaries_by_group",
    "event_stages",
    "greedy_communities",
    "jaccard",
    "label_dynamic_groups",
    "load_edges",
    "make_fixed_windows",
    "make_windows",
]
