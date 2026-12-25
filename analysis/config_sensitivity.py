#!/usr/bin/env python3
"""Number of dynamic groups as a function of the Jaccard threshold and the number of snapshots.

For every approach (cumulative, interval, overlap) the snapshot windows have a fixed
width of WINDOW_DAYS days and end every WINDOW_DAYS / k days, anchored at the cutoff
(``dynamic_group_labeling.snapshots.make_fixed_windows``); the stride divisor k sets the number of
snapshots (k = 1..5 gives 10, 20, 29, 39, 48 snapshots). Interval windows do not
overlap, so interval only has k = 1. For every approach and k, the Louvain pipeline
is run once and cached. The identity matching is then repeated over a grid of
absolute Jaccard thresholds (a relation is accepted if its Jaccard index is at least
the threshold) and the number of dynamic groups is recorded.

Outputs (``outputs/sensitivity_analysis``):

- ``runs/{approach}/n{count}/graph_matching``: cached communities (count = number of snapshots).
- ``number_of_groups.csv``: number of groups per (approach, snapshot_count, threshold).

The figures and the comparisons across snapshot counts are built from this grid and
the cached runs by ``sensitivity_plots.py``, ``fixed_window_sensitivity.py`` and
``one_to_one_matching.py``.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from dynamic_group_labeling.cli import find_project_root
from dynamic_group_labeling.identity import assign_ids, build_identity_groups
from dynamic_group_labeling.io import load_snapshots
from dynamic_group_labeling.pipeline import run_graph_matching
from dynamic_group_labeling.snapshots import load_edges, make_fixed_windows

APPROACHES = ["cumulative", "interval", "overlap"]
WINDOW_DAYS = 50
CUTOFF_DAYS = 526
STRIDE_DIVISORS = {"cumulative": [1, 2, 3, 4, 5], "interval": [1], "overlap": [1, 2, 3, 4, 5]}
THRESHOLDS = [round(0.1 + 0.05 * i, 2) for i in range(17)]  # 0.10 ... 0.90
CRITERION = "jaccard"


def ensure_run(edges, approach: str, k: int, runs: Path, force: bool) -> Path:
    """Run the Louvain pipeline for one approach and stride divisor, unless cached."""
    windows = make_fixed_windows(approach, CUTOFF_DAYS, WINDOW_DAYS, k)
    run_dir = runs / approach / f"n{len(windows)}" / "graph_matching"
    communities = run_dir / approach / "communities.csv"
    if communities.exists() and not force:
        return communities
    run_graph_matching(
        edges=edges,
        approach=approach,
        output_dir=run_dir,
        cutoff_days=CUTOFF_DAYS,
        snapshot_days=WINDOW_DAYS,
        overlap_fraction=1 - 1 / k,
        seed=42,
        resolution=1.0,
        min_community_size=3,
        match_threshold=0.5,
        windows=windows,
    )
    return communities


def evaluate(snapshots, approach: str, threshold: float) -> dict:
    """Number of dynamic groups produced by one Jaccard threshold."""
    ids, transitions = assign_ids(snapshots, approach, jaccard_threshold=threshold, criterion=CRITERION)
    groups, _ = build_identity_groups(snapshots, ids, transitions)
    return {
        "approach": approach,
        "snapshot_count": len(snapshots),
        "criterion": CRITERION,
        "threshold": threshold,
        "number_of_groups": len(groups),
    }


def build_grid(data_path: Path, output: Path, approaches, force: bool) -> pd.DataFrame:
    edges = load_edges(data_path, cutoff_days=CUTOFF_DAYS)
    rows = []
    for approach in approaches:
        for k in STRIDE_DIVISORS[approach]:
            communities = ensure_run(edges, approach, k, output / "runs", force)
            _, snapshots = load_snapshots(communities)
            rows.extend(evaluate(snapshots, approach, threshold) for threshold in THRESHOLDS)
            print(f"{approach} n={len(snapshots)}", flush=True)
    grid = pd.DataFrame(rows)
    grid.to_csv(output / "number_of_groups.csv", index=False)
    return grid


def parse_args() -> argparse.Namespace:
    root = find_project_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=root / "dataset" / "email-Eu-core-temporal.txt")
    parser.add_argument(
        "--output", type=Path,
        default=root / "code" / "outputs" / "sensitivity_analysis",
    )
    parser.add_argument("--approach", choices=[*APPROACHES, "all"], default="all")
    parser.add_argument("--force", action="store_true", help="Recompute cached Louvain runs.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    approaches = APPROACHES if args.approach == "all" else [args.approach]
    args.output.mkdir(parents=True, exist_ok=True)
    build_grid(args.data, args.output, approaches, args.force)


if __name__ == "__main__":
    main()
