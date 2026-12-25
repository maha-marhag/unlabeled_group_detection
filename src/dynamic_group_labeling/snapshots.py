"""Temporal edge lists, snapshot windows and snapshot graphs.

A snapshot is a time window over the temporal edge list, turned into an undirected
weighted graph. Window ends are anchored at the cutoff so that no window is truncated.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import networkx as nx
import pandas as pd

SECONDS_PER_DAY = 24 * 60 * 60


@dataclass(frozen=True)
class SnapshotWindow:
    index: int
    label: str
    start_ts: int
    end_ts: int

    # Convert the snapshot start from seconds to days for readable outputs.
    @property
    def start_day(self) -> float:
        return self.start_ts / SECONDS_PER_DAY

    # Convert the snapshot end from seconds to days for readable outputs.
    @property
    def end_day(self) -> float:
        return self.end_ts / SECONDS_PER_DAY


def load_edges(path: Path, cutoff_days: int) -> pd.DataFrame:
    edges = pd.read_csv(path, sep=r"\s+", names=["src", "dst", "ts"], dtype=int)
    cutoff_ts = cutoff_days * SECONDS_PER_DAY
    edges = edges.loc[(edges["ts"] >= 0) & (edges["ts"] < cutoff_ts)].copy()
    edges = edges.sort_values("ts", kind="mergesort")
    return edges


def anchored_windows(approach: str, cutoff_ts: int, window_ts: int, stride_ts: int) -> list[SnapshotWindow]:
    """Windows of width ``window_ts`` ending at cutoff - j * stride (end >= window width).

    Every window is a full window and the last one ends exactly at the cutoff. A
    cumulative window ending at t is [0, t], an interval or overlap window [t - W, t].
    """
    if stride_ts < 1:
        raise ValueError("The stride must be at least one second.")
    ends = sorted(cutoff_ts - j * stride_ts for j in range((cutoff_ts - window_ts) // stride_ts + 1))
    windows = []
    for index, end_ts in enumerate(ends):
        start_ts = 0 if approach == "cumulative" else end_ts - window_ts
        windows.append(SnapshotWindow(
            index, f"days_{start_ts / SECONDS_PER_DAY:.2f}_{end_ts / SECONDS_PER_DAY:.2f}", start_ts, end_ts))
    return windows


def make_windows(
    approach: str,
    cutoff_days: int,
    snapshot_days: int,
    overlap_fraction: float,
) -> list[SnapshotWindow]:
    """Snapshot windows of one approach.

    Every window is ``snapshot_days`` wide and the window ends are anchored at the
    cutoff: interval and cumulative windows end every ``snapshot_days`` days, overlap
    windows every ``snapshot_days * (1 - overlap_fraction)`` days. With 526 days and
    50-day windows this gives 10 interval / cumulative snapshots (ends 76, 126, ...,
    526) and 20 overlap snapshots (ends 51, 76, ..., 526).
    """
    snapshot_ts = snapshot_days * SECONDS_PER_DAY
    cutoff_ts = cutoff_days * SECONDS_PER_DAY
    if approach not in {"interval", "cumulative", "overlap"}:
        raise ValueError(f"Unknown approach: {approach}")
    if approach == "overlap":
        if not 0 <= overlap_fraction < 1:
            raise ValueError("overlap_fraction must be in [0, 1).")
        stride_ts = max(1, int(snapshot_ts * (1 - overlap_fraction)))
    else:
        stride_ts = snapshot_ts
    return anchored_windows(approach, cutoff_ts, snapshot_ts, stride_ts)


def make_fixed_windows(
    approach: str,
    cutoff_days: int,
    window_days: int,
    stride_divisor: int,
) -> list[SnapshotWindow]:
    """Windows of a fixed width W ending every W / stride_divisor days.

    The window ends are anchored at the cutoff, t = cutoff - j * W / k for t >= W,
    so every stride shares the last snapshot and the ends cutoff - m * W are common
    to all strides. A cumulative window ending at t is [0, t], an interval or overlap
    window is [t - W, t]. Interval windows do not overlap, so they only exist for k = 1.
    """
    if approach == "interval" and stride_divisor != 1:
        raise ValueError("Interval windows require stride_divisor 1 (stride = window width).")
    window_ts = window_days * SECONDS_PER_DAY
    if stride_divisor < 1 or window_ts % stride_divisor:
        raise ValueError("stride_divisor must be a positive divisor of the window width in seconds.")
    stride_ts = window_ts // stride_divisor
    return anchored_windows(approach, cutoff_days * SECONDS_PER_DAY, window_ts, stride_ts)


def edges_for_window(edges: pd.DataFrame, window: SnapshotWindow) -> pd.DataFrame:
    return edges.loc[(edges["ts"] >= window.start_ts) & (edges["ts"] < window.end_ts)]


def build_graph(window_edges: pd.DataFrame) -> nx.Graph:
    graph = nx.Graph()
    if window_edges.empty:
        return graph

    weighted_edges = defaultdict(int)
    for src, dst in zip(window_edges["src"], window_edges["dst"]):
        if src == dst:
            continue
        u, v = sorted((int(src), int(dst)))
        weighted_edges[(u, v)] += 1

    graph.add_weighted_edges_from((u, v, weight) for (u, v), weight in weighted_edges.items())
    return graph
