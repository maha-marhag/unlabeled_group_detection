"""Stage identification of the final labeled groups with the Dynamic Groups Framework.

The framework (``group_analysis``) takes the labeled membership relation ``(u, g, t)``
and segments every group's lifespan into stages by its size series
(``Group.identify_stages``). This module adds the event-based segmentation, where the
split and merge transitions of a group are the stage boundaries, and builds the
``(u, g, t)`` relation from the labeled communities.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

from .events import event_participants

EVENT_PATTERN = re.compile(
    r"(?P<event_id>[^:;]+):(?P<event_type>[^@;]+)@s(?P<from>\d+)->s(?P<to>\d+)"
)


def build_system_data(communities: list[dict]) -> list[tuple[int, str, int]]:
    data = []
    for row in communities:
        for member in row["nodes"]:
            data.append((member, row["identity_group"], row["snapshot_index"]))
    return data


def build_system(memberships, perform_checks: bool = True):
    """Create a framework ``System`` from ``(u, g, t)`` tuples and prepare its group profiles."""
    from group_analysis import System

    memberships = list(memberships)
    if not memberships:
        raise ValueError("No (u, g, t) memberships: the labeling produced no final groups.")
    system = System(memberships, perform_checks=perform_checks)
    system.init_group_analysis()
    return system


def classic_stages(profile, max_error: float = 100.0) -> list:
    """Classic size-based stages of a framework ``Group`` (``Group.identify_stages``).

    A group observed once has no stages; a group observed twice is one stage.
    """
    dates = profile.presence_dates
    if len(dates) == 1:
        return []
    if len(dates) == 2:
        return [profile.make_stage(dates[0], dates[1])]
    return list(profile.identify_stages(max_error=max_error))


def event_stages(profile, boundaries: list[int]) -> list:
    """Event-based stages of a framework ``Group``: split and merge snapshots as boundaries.

    Returns framework ``Stage`` objects built with ``Group.make_stage``, so they carry
    the same metrics and stage type as the classic stages.
    """
    if len(profile.presence_dates) == 1:
        return []
    return [profile.make_stage(start, end)
            for start, end in segments_from_boundaries(profile.presence_dates, boundaries)]


def event_boundaries_by_group(events: list[dict], observation_to_group: dict[str, str]) -> dict[str, list[int]]:
    """Landing snapshots of the split and merge events of every identity group."""
    boundaries: dict[str, set[int]] = defaultdict(set)
    for event in events:
        if event["event_type"] not in {"split", "merge"}:
            continue
        groups = {
            observation_to_group[observation]
            for observation in event_participants(event)
            if observation in observation_to_group
        }
        for group in groups:
            boundaries[group].add(int(event["to_snapshot"]))
    return {group: sorted(values) for group, values in sorted(boundaries.items())}


def finite(value) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return ""
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)


def stage_to_row(approach: str, method: str, group: str, index: int, stage) -> dict:
    info = stage.to_dict()
    return {
        "approach": approach,
        "method": method,
        "identity_group": group,
        "stage_index": index,
        "t_start": stage.t_start,
        "t_end": stage.t_end,
        "length": stage.length,
        "stage_type": stage.stage_type,
        "start_size": len(stage.timeline[stage.t_start]),
        "end_size": len(stage.timeline[stage.t_end]),
        "global_P": info.get("global_P", ""),
        "global_C": info.get("global_C", ""),
        "global_L": info.get("global_L", ""),
        "global_R": info.get("global_R", ""),
        "global_N": info.get("global_N", ""),
        "global_growth": finite(info.get("global_growth", "")),
        "global_churn": finite(info.get("global_churn", "")),
        "global_revitalization": finite(info.get("global_revitalization", "")),
        "global_prosp_stability": finite(info.get("global_prosp_stability", "")),
        "global_retro_stability": finite(info.get("global_retro_stability", "")),
        "solidity": finite(info.get("solidity", "")),
        "density": finite(info.get("density", "")),
        "segmentation_error": finite(info.get("segmentation_error", "")),
    }


def classic_stage_rows(approach: str, system, max_error: float) -> list[dict]:
    rows = []
    for group_name, profile in sorted(system.group_profiles.items()):
        if len(profile.presence_dates) == 1:
            continue
        if len(profile.presence_dates) == 2:
            start, end = profile.presence_dates
            rows.append(
                stage_to_row(
                    approach,
                    "classic_size_bottom_up",
                    group_name,
                    1,
                    profile.make_stage(start, end),
                )
            )
            continue

        for index, stage in enumerate(profile.identify_stages(max_error=max_error), start=1):
            rows.append(
                stage_to_row(
                    approach,
                    "classic_size_bottom_up",
                    group_name,
                    index,
                    stage,
                )
            )
    return rows


def parse_major_event_boundaries(final_row: dict) -> tuple[list[int], int, int]:
    split_merge_events = []
    boundaries = set()
    for match in EVENT_PATTERN.finditer(final_row.get("events", "")):
        event_type = match.group("event_type")
        if event_type not in {"split", "merge"}:
            continue
        split_merge_events.append(match.group("event_id"))
        boundaries.add(int(match.group("to")))
    return sorted(boundaries), len(split_merge_events), len(set(boundaries))


def segments_from_boundaries(
    presence_dates: list[int], boundaries: list[int]
) -> list[tuple[int, int]]:
    """Stages of a group delimited by event snapshots.

    An event snapshot is a shared change point, as in the classic segmentation: it
    closes the preceding stage and opens the following one. Boundaries outside
    ``(first, last]`` presence date are ignored.
    """
    start, end = min(presence_dates), max(presence_dates)
    usable_boundaries = [boundary for boundary in boundaries if start < boundary <= end]

    segments = []
    segment_start = start
    for boundary in usable_boundaries:
        if segment_start < boundary:
            segments.append((segment_start, boundary))
        segment_start = boundary
    if segment_start < end:
        segments.append((segment_start, end))
    return segments


def event_segments_for_group(profile, final_row: dict) -> tuple[list[tuple[int, int]], int, int]:
    """Event-based segments of a group from the ``events`` column of its final row."""
    boundaries, event_count, unique_transition_count = parse_major_event_boundaries(final_row)
    return segments_from_boundaries(profile.presence_dates, boundaries), event_count, unique_transition_count


def event_stage_rows(approach: str, system, final_rows: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    rows = []
    summary = []
    for group_name, profile in sorted(system.group_profiles.items()):
        # A group observed only once has no temporal change from which to infer a
        # meaningful lifecycle stage.
        if len(profile.presence_dates) == 1:
            continue
        segments, event_count, unique_transition_count = event_segments_for_group(
            profile,
            final_rows[group_name],
        )
        summary.append(
            {
                "approach": approach,
                "identity_group": group_name,
                "birth_snapshot": min(profile.presence_dates),
                "last_snapshot": max(profile.presence_dates),
                "lifespan_snapshots": len(profile.presence_dates),
                "split_merge_event_rows": event_count,
                "split_merge_transition_breakpoints": unique_transition_count,
                "event_based_stage_count": len(segments),
                "point_observation_count": sum(1 for start, end in segments if start == end),
                "segment_bounds": ";".join(f"{start}-{end}" for start, end in segments),
            }
        )
        stage_index = 1
        for start, end in segments:
            rows.append(
                stage_to_row(
                    approach,
                    "event_split_merge_boundaries",
                    group_name,
                    stage_index,
                    profile.make_stage(start, end),
                )
            )
            stage_index += 1
    return rows, summary


def stage_summary_rows(rows: list[dict]) -> list[dict]:
    counts = Counter(
        (row["approach"], row["method"], row["stage_type"]) for row in rows
    )
    return [
        {
            "approach": approach,
            "method": method,
            "stage_type": stage_type,
            "stage_count": count,
        }
        for (approach, method, stage_type), count in sorted(counts.items())
    ]
