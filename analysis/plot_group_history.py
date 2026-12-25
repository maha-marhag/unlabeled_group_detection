#!/usr/bin/env python3
"""History of one final labeled group: its identity chain, the related communities and events.

The chain of a final group (``identity_groups.csv``) is drawn along the snapshot axis.
Every event that involves a chain member (``community_events.csv``) adds the related
communities of the neighbouring snapshot, including the other branches of a split or
merge, with their size or observation ID and their final label (or ``dead``). Stars mark the communities that split (source of a split event) or
that merged several predecessors (target of a merge event). Communities whose final group
is alive are drawn above the chain, dead ones below.

Two variants are written: node labels as community sizes (``group_history_<g>.png``) and
as observation IDs (``group_history_<g>_ids.png``).

Inputs: ``outputs/stage_identification/<approach>/{identity_groups,identified_communities,
community_events}.csv``. Output: ``outputs/stage_analysis/figures/``.
"""

from __future__ import annotations

import argparse
import os
import tempfile
from collections import defaultdict
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "idp_matplotlib"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import pandas as pd

from dynamic_group_labeling.cli import find_project_root
from dynamic_group_labeling.identity import is_final_label
from dynamic_group_labeling.pipeline import APPROACHES

CHAIN_COLOR, RELATED_COLOR, EDGE_COLOR = "#1f6fd1", "#d4d4d8", "#9ca3af"
SPLIT_COLOR, MERGE_COLOR = "#f59e0b", "#8b5cf6"


def split_ids(value) -> list[str]:
    return [] if pd.isna(value) or value == "" else str(value).split(";")


def load_history(stage_dir: Path, approach: str, group: str) -> dict:
    folder = stage_dir / approach
    groups = pd.read_csv(folder / "identity_groups.csv")
    communities = pd.read_csv(folder / "identified_communities.csv").set_index("observation_id")
    events = pd.read_csv(folder / "community_events.csv")
    if group not in set(groups["identity_group"]):
        raise SystemExit(f"{group!r} is not a group of the {approach} approach.")
    chain = groups.loc[groups["identity_group"] == group, "observation_ids"].iloc[0].split("=")
    chain_set = set(chain)

    relations, split_sources, merge_targets, related = set(), set(), set(), set()
    for event in events.itertuples():
        sources, targets = split_ids(event.source_observation_ids), split_ids(event.target_observation_ids)
        if not (chain_set & set(sources)) and not (chain_set & set(targets)):
            continue
        if event.event_type == "split":
            split_sources.update(sources)
        if event.event_type == "merge":
            merge_targets.update(targets)
        # Every relation of an event that involves a chain member is drawn, so the other
        # branches of a split or merge appear next to the chain.
        for source in sources:
            for target in targets:
                relations.add((source, target))
                related.update((source, target))
    related -= chain_set
    return {
        "group": group, "chain": chain, "related": sorted(related), "relations": sorted(relations),
        "split_sources": split_sources & (chain_set | related), "merge_targets": merge_targets & (chain_set | related),
        "communities": communities,
    }


def layout(history: dict) -> dict[str, tuple[int, float]]:
    """x = snapshot index, y = 0 for the chain, +k for alive related groups, -k for dead ones."""
    communities = history["communities"]
    positions = {obs: (int(communities.loc[obs, "snapshot_index"]), 0.0) for obs in history["chain"]}
    above, below = defaultdict(list), defaultdict(list)
    for obs in history["related"]:
        snapshot = int(communities.loc[obs, "snapshot_index"])
        (above if is_final_label(communities.loc[obs, "identity_group"]) else below)[snapshot].append(obs)
    for snapshot, members in above.items():
        for level, obs in enumerate(sorted(members, key=lambda o: -communities.loc[o, "size"]), start=1):
            positions[obs] = (snapshot, float(level))
    for snapshot, members in below.items():
        for level, obs in enumerate(sorted(members, key=lambda o: -communities.loc[o, "size"]), start=1):
            positions[obs] = (snapshot, -float(level))
    return positions


def short_id(observation_id: str) -> str:
    return observation_id.split("-", 1)[1] if "-" in observation_id else observation_id


def draw(history: dict, labels: str, approach: str, out: Path) -> None:
    communities, group = history["communities"], history["group"]
    positions = layout(history)
    chain_set = set(history["chain"])
    fig, ax = plt.subplots(figsize=(8.4, 4.9))

    for source, target in history["relations"]:
        (x0, y0), (x1, y1) = positions[source], positions[target]
        in_chain = source in chain_set and target in chain_set
        ax.annotate("", xy=(x1 - 0.12, y1 - 0.12 * (y1 - y0) / max(abs(x1 - x0), 1)), xytext=(x0 + 0.12, y0 + 0.12 * (y1 - y0) / max(abs(x1 - x0), 1)),
                    arrowprops=dict(arrowstyle="-|>", color=CHAIN_COLOR if in_chain else EDGE_COLOR,
                                    linewidth=2.2 if in_chain else 1.4, shrinkA=0, shrinkB=0))

    for obs, (x, y) in positions.items():
        in_chain = obs in chain_set
        size = int(communities.loc[obs, "size"])
        final = communities.loc[obs, "identity_group"]
        ax.scatter([x], [y], s=520 if in_chain else 380, color=CHAIN_COLOR if in_chain else RELATED_COLOR,
                   edgecolor="#374151", linewidth=0.8, zorder=3)
        if obs in history["split_sources"]:
            ax.scatter([x - 0.07 if obs in history["merge_targets"] else x], [y], marker="*", s=150,
                       color=SPLIT_COLOR, edgecolor="#374151", linewidth=0.5, zorder=4)
        if obs in history["merge_targets"]:
            ax.scatter([x + 0.07 if obs in history["split_sources"] else x], [y], marker="*", s=150,
                       color=MERGE_COLOR, edgecolor="#374151", linewidth=0.5, zorder=4)
        text = str(size) if labels == "size" else short_id(obs)
        if in_chain:
            last = obs == history["chain"][-1]
            if labels == "ids" and last:
                ax.text(x, y + 0.42, group, ha="center", va="bottom", fontsize=12, color=CHAIN_COLOR, weight="bold")
                ax.text(x, y - 0.42, text, ha="center", va="top", fontsize=10, color="#374151")
            else:
                ax.text(x, y + 0.42, text, ha="center", va="bottom", fontsize=10, color="#111827")
        else:
            tag = final if is_final_label(final) else "dead"
            offset, va = (0.42, "bottom") if y > 0 else (-0.42, "top")
            ax.text(x, y + offset, f"{text}\n({tag})" if y > 0 else f"{text}\n({tag})", ha="center", va=va,
                    fontsize=10, color="#6b7280", linespacing=1.3)

    xs = sorted({x for x, _ in positions.values()})
    ys = [y for _, y in positions.values()]
    ax.set_xticks(xs, [f"s{x}" for x in xs])
    ax.set_xlim(min(xs) - 0.7, max(xs) + 0.7)
    ax.set_ylim(min(ys) - 1.1, max(ys) + 1.1)
    ax.set_yticks([])
    ax.set_xlabel("snapshot")
    for side in ("left", "right", "top"):
        ax.spines[side].set_visible(False)
    if labels == "size":
        ax.set_title(f"Final group {group} ({approach})", fontsize=12)

    what = "size" if labels == "size" else "temporary ID"
    handles = [
        Line2D([], [], marker="o", color="w", markerfacecolor=CHAIN_COLOR, markeredgecolor="#374151", markersize=11,
               label=f"{group} chain (label = {what})"),
        Line2D([], [], marker="o", color="w", markerfacecolor=RELATED_COLOR, markeredgecolor="#374151", markersize=11,
               label=f"related community ({what}, final label)"),
        Line2D([], [], color=EDGE_COLOR, linewidth=1.6, label="accepted relation"),
        Line2D([], [], marker="*", color="w", markerfacecolor=SPLIT_COLOR, markeredgecolor="#374151", markersize=13,
               label="split (several successors)"),
        Line2D([], [], marker="*", color="w", markerfacecolor=MERGE_COLOR, markeredgecolor="#374151", markersize=13,
               label="merge (several predecessors)"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=3 if labels == "size" else 2, fontsize=9, frameon=False)
    fig.tight_layout(rect=(0, 0.14 if labels == "size" else 0.17, 1, 1))
    fig.savefig(out, dpi=170)
    plt.close(fig)


def parse_args() -> argparse.Namespace:
    root = find_project_root()
    outputs = root / "code" / "outputs"
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--approach", choices=APPROACHES, default="overlap")
    parser.add_argument("--group", default="c04", help="final label, e.g. c04")
    parser.add_argument("--stage-dir", type=Path, default=outputs / "stage_identification")
    parser.add_argument("--output-dir", type=Path, default=outputs / "stage_analysis" / "figures")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    history = load_history(args.stage_dir, args.approach, args.group)
    for labels, suffix in (("size", ""), ("ids", "_ids")):
        out = args.output_dir / f"group_history_{args.group}{suffix}.png"
        draw(history, labels, args.approach, out)
        print(f"wrote {out}")


if __name__ == "__main__":
    main()
