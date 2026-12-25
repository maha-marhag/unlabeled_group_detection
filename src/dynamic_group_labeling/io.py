"""CSV readers and writers for the pipeline tables."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Iterable

from .communities import CommunityRecord
from .identity import is_final_label


def write_csv(path: Path, rows: Iterable[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def load_snapshots(path: Path) -> tuple[str, list[list[CommunityRecord]]]:
    """Load phase-one communities.csv into CommunityRecord snapshots."""
    by_snapshot: dict[int, list[CommunityRecord]] = defaultdict(list)
    approach = ""

    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            approach = row["approach"]
            snapshot_index = int(row["snapshot_index"])
            by_snapshot[snapshot_index].append(
                CommunityRecord(
                    approach=approach,
                    snapshot_index=snapshot_index,
                    snapshot_label=row["snapshot_label"],
                    window_start_ts=int(row["window_start_ts"]),
                    window_end_ts=int(row["window_end_ts"]),
                    local_id=int(row["local_id"]),
                    nodes=frozenset(json.loads(row["nodes_json"])),
                )
            )

    if not by_snapshot:
        return approach, []

    snapshots = []
    for snapshot_index in range(max(by_snapshot) + 1):
        records = sorted(by_snapshot.get(snapshot_index, []), key=lambda item: item.local_id)
        snapshots.append(records)
    return approach, snapshots


def load_identified_communities(stage_dir: Path, approach: str) -> list[dict]:
    rows = []
    for row in read_csv(stage_dir / approach / "identified_communities.csv"):
        group = row["identity_group"]
        if not is_final_label(group):
            continue
        rows.append(
            {
                "approach": approach,
                "snapshot_index": int(row["snapshot_index"]),
                "snapshot_label": row["snapshot_label"],
                "observation_id": row["observation_id"],
                "identity_group": group,
                "size": int(row["size"]),
                "nodes": set(json.loads(row["nodes_json"])),
            }
        )
    return rows


def load_final_communities(stage_dir: Path, approach: str) -> dict[str, dict]:
    rows = {}
    for row in read_csv(stage_dir / approach / "final_communities.csv"):
        rows[row["identity_group"]] = row
    return rows


def membership_rows(communities: list[dict]) -> list[dict]:
    rows = []
    for community in sorted(
        communities,
        key=lambda item: (item["snapshot_index"], item["identity_group"]),
    ):
        for member in sorted(community["nodes"]):
            rows.append(
                {
                    "approach": community["approach"],
                    "user_id": member,
                    "identity_group": community["identity_group"],
                    "snapshot_index": community["snapshot_index"],
                    "snapshot_label": community["snapshot_label"],
                    "observation_id": community["observation_id"],
                }
            )
    return rows


def group_timestamp_rows(communities: list[dict]) -> list[dict]:
    return [
        {
            "approach": item["approach"],
            "identity_group": item["identity_group"],
            "snapshot_index": item["snapshot_index"],
            "snapshot_label": item["snapshot_label"],
            "observation_id": item["observation_id"],
            "member_count": item["size"],
        }
        for item in sorted(
            communities,
            key=lambda row: (row["identity_group"], row["snapshot_index"]),
        )
    ]
