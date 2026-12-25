#!/usr/bin/env python3
"""Heatmap of the one-to-one correspondence of dynamic groups across snapshot counts.

For every pair of snapshot counts (S_i, S_j) of the cumulative and the overlapping
approach, the share of dynamic groups with exactly one counterpart (mutual best match,
``one_to_one_min`` of ``one_to_one_matching.py``: relative to the configuration with
fewer compared groups) at the single threshold theta_hat of the approach.

Input: ``outputs/sensitivity_analysis/fixed_window/one_to_one_pairs.csv``.
Output: ``outputs/sensitivity_analysis/figures/sensitivity_S_theta.png``.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "idp_matplotlib"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from one_to_one_matching import APPROACHES, THETA_HAT  # noqa: E402

from dynamic_group_labeling.cli import find_project_root  # noqa: E402


def share_matrix(pairs: pd.DataFrame, approach: str) -> tuple[list[int], np.ndarray]:
    rows = pairs[(pairs["approach"] == approach) & (pairs["threshold"] == "theta_hat")]
    counts = sorted(set(rows["s_i"]) | set(rows["s_j"]))
    index = {count: position for position, count in enumerate(counts)}
    matrix = np.eye(len(counts))
    for row in rows.itertuples():
        matrix[index[row.s_i], index[row.s_j]] = matrix[index[row.s_j], index[row.s_i]] = row.one_to_one_min
    return counts, matrix


def plot(pairs: pd.DataFrame, out: Path) -> None:
    fig, axes = plt.subplots(1, len(APPROACHES), figsize=(5 * len(APPROACHES), 4.4))
    for ax, approach in zip(np.atleast_1d(axes), APPROACHES):
        counts, matrix = share_matrix(pairs, approach)
        ax.imshow(matrix, cmap="Blues", vmin=0.4, vmax=1.0)
        for i in range(len(counts)):
            for j in range(len(counts)):
                ax.text(j, i, f"{matrix[i, j]:.2f}", ha="center", va="center", fontsize=9,
                        color="white" if matrix[i, j] > 0.8 else "#1f2937")
        labels = [f"S={count}" for count in counts]
        ax.set_xticks(range(len(counts)), labels, rotation=45)
        ax.set_yticks(range(len(counts)), labels)
        ax.set_title(f"{approach}, θ̂ = {THETA_HAT[approach]:.2f}\nshare of groups with a 1:1 counterpart", fontsize=11)
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)


def parse_args() -> argparse.Namespace:
    root = find_project_root()
    outputs = root / "code" / "outputs" / "sensitivity_analysis"
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pairs", type=Path, default=outputs / "fixed_window" / "one_to_one_pairs.csv")
    parser.add_argument("--output", type=Path, default=outputs / "figures" / "sensitivity_S_theta.png")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    plot(pd.read_csv(args.pairs), args.output)
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
