"""Community detection per snapshot and the Jaccard audit list.

``detect_communities`` (Louvain) is the pipeline's detector; ``greedy_communities`` is
the alternative used in the algorithm comparison. Any callable ``graph -> list[frozenset]``
can be passed as ``detector`` to :func:`detect_snapshot_communities`.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Callable

import networkx as nx
import pandas as pd
from networkx.algorithms.community import greedy_modularity_communities, louvain_communities

from .snapshots import SnapshotWindow, build_graph, edges_for_window

Detector = Callable[[nx.Graph], list[frozenset[int]]]


@dataclass
class CommunityRecord:
    approach: str
    snapshot_index: int
    snapshot_label: str
    window_start_ts: int
    window_end_ts: int
    local_id: int
    nodes: frozenset[int]


def detect_communities(graph: nx.Graph, seed: int, resolution: float, min_size: int) -> list[frozenset[int]]:
    if graph.number_of_nodes() == 0:
        return []

    communities = louvain_communities(graph, weight="weight", seed=seed, resolution=resolution)
    cleaned = [frozenset(int(node) for node in community) for community in communities if len(community) >= min_size]
    return sorted(cleaned, key=lambda community: (-len(community), min(community)))


def greedy_communities(graph, resolution: float, min_size: int) -> list[frozenset[int]]:
    """Greedy modularity communities, filtered and ordered like ``detect_communities``."""
    if graph.number_of_nodes() == 0:
        return []
    communities = greedy_modularity_communities(graph, weight="weight", resolution=resolution)
    cleaned = [frozenset(int(node) for node in community) for community in communities if len(community) >= min_size]
    return sorted(cleaned, key=lambda community: (-len(community), min(community)))


def detect_snapshot_communities(
    edges: pd.DataFrame,
    approach: str,
    windows: list[SnapshotWindow],
    detector: Detector,
) -> tuple[list[list[CommunityRecord]], list[dict]]:
    """Detect the communities of every snapshot window.

    Returns the community records per snapshot and one statistics row per snapshot
    (temporal edges, nodes, weighted edges, communities).
    """
    snapshots: list[list[CommunityRecord]] = []
    stats_rows = []
    for window in windows:
        window_edges = edges_for_window(edges, window)
        graph = build_graph(window_edges)
        communities = detector(graph)
        records = [
            CommunityRecord(
                approach=approach,
                snapshot_index=window.index,
                snapshot_label=window.label,
                window_start_ts=window.start_ts,
                window_end_ts=window.end_ts,
                local_id=i,
                nodes=community,
            )
            for i, community in enumerate(communities)
        ]
        snapshots.append(records)
        stats_rows.append(
            {
                "approach": approach,
                "snapshot_index": window.index,
                "snapshot_label": window.label,
                "start_day": f"{window.start_day:.2f}",
                "end_day": f"{window.end_day:.2f}",
                "temporal_edges": len(window_edges),
                "nodes": graph.number_of_nodes(),
                "weighted_edges": graph.number_of_edges(),
                "communities": len(communities),
            }
        )
    return snapshots, stats_rows


def jaccard(left: frozenset[int], right: frozenset[int]) -> float:
    union_size = len(left | right)
    if union_size == 0:
        return 0.0
    return len(left & right) / union_size


def match_pair(
    previous: list[CommunityRecord],
    current: list[CommunityRecord],
    threshold: float,
) -> tuple[list[dict], dict[int, list[dict]], dict[int, list[dict]]]:
    matches = []
    prev_to_curr: dict[int, list[dict]] = defaultdict(list)
    curr_to_prev: dict[int, list[dict]] = defaultdict(list)

    for prev in previous:
        for curr in current:
            overlap = len(prev.nodes & curr.nodes)
            if overlap == 0:
                continue
            score = jaccard(prev.nodes, curr.nodes)
            if score < threshold:
                continue
            row = {
                "from_snapshot": prev.snapshot_index,
                "to_snapshot": curr.snapshot_index,
                "from_local_id": prev.local_id,
                "to_local_id": curr.local_id,
                "overlap_size": overlap,
                "jaccard": score,
                "prev_size": len(prev.nodes),
                "curr_size": len(curr.nodes),
            }
            matches.append(row)
            prev_to_curr[prev.local_id].append(row)
            curr_to_prev[curr.local_id].append(row)

    sort_key = lambda row: (-row["jaccard"], -row["overlap_size"], row["from_local_id"], row["to_local_id"])
    for rows in prev_to_curr.values():
        rows.sort(key=sort_key)
    for rows in curr_to_prev.values():
        rows.sort(key=sort_key)
    matches.sort(key=lambda row: (row["from_snapshot"], row["to_snapshot"], row["from_local_id"], row["to_local_id"]))
    return matches, prev_to_curr, curr_to_prev


def match_snapshots(all_snapshots: list[list[CommunityRecord]], threshold: float) -> list[dict]:
    matches_out: list[dict] = []
    for snapshot_index in range(1, len(all_snapshots)):
        previous = all_snapshots[snapshot_index - 1]
        current = all_snapshots[snapshot_index]
        matches, _, _ = match_pair(previous, current, threshold)
        matches_out.extend(matches)
    return matches_out
