"""Command-line entry points of the pipeline steps and project path discovery.

The library modules take explicit paths and data. Only this module knows the project
layout (``dataset/`` next to ``code/outputs/``) and the default parameters of the study.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .pipeline import (
    APPROACHES,
    combine_final_communities,
    combine_stage_outputs,
    run_events,
    run_graph_matching,
    run_identity,
    run_stage_analysis,
)
from .snapshots import load_edges

DATASET = Path("dataset") / "email-Eu-core-temporal.txt"


def find_project_root(start: Path | None = None) -> Path:
    """The folder that contains ``dataset/email-Eu-core-temporal.txt``.

    Searched upwards from ``start`` (default: the working directory), then from this
    file (an editable install lives inside the project). Falls back to the working
    directory.
    """
    for origin in (Path(start) if start else Path.cwd(), Path(__file__)):
        current = origin.resolve()
        if current.is_file():
            current = current.parent
        for candidate in (current, *current.parents):
            if (candidate / DATASET).exists():
                return candidate
    return Path.cwd()


def default_paths() -> dict[str, Path]:
    """Default data and output paths.

    In the project checkout the outputs live in ``code/outputs`` next to ``dataset/``.
    Elsewhere (the package imported into another project, no ``dataset/`` found) the
    defaults are ``dataset/...`` and ``outputs/`` under the working directory.
    """
    root = find_project_root()
    outputs = root / "code" / "outputs" if (root / "code").is_dir() else root / "outputs"
    return {
        "data": root / DATASET,
        "graph_matching": outputs / "graph_matching",
        "stage_identification": outputs / "stage_identification",
        "stage_analysis": outputs / "stage_analysis",
    }


def _approaches(value: str) -> list[str]:
    return APPROACHES if value == "all" else [value]


def graph_matching_main(argv: list[str] | None = None) -> None:
    """Step 1: snapshots, Louvain communities and the Jaccard audit list."""
    paths = default_paths()
    parser = argparse.ArgumentParser(description="Run temporal graph matching on SNAP Email-EU-core.")
    parser.add_argument("--data", type=Path, default=paths["data"])
    parser.add_argument("--output", type=Path, default=paths["graph_matching"])
    parser.add_argument("--approach", choices=[*APPROACHES, "all"], default="all")
    parser.add_argument("--cutoff-days", type=int, default=526)
    parser.add_argument("--snapshot-days", type=int, default=50)
    parser.add_argument("--overlap-fraction", type=float, default=0.5)
    parser.add_argument("--match-threshold", type=float, default=0.5)
    parser.add_argument("--min-community-size", type=int, default=3)
    parser.add_argument("--resolution", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)

    edges = load_edges(args.data, cutoff_days=args.cutoff_days)
    for approach in _approaches(args.approach):
        run_graph_matching(
            edges=edges,
            approach=approach,
            output_dir=args.output,
            cutoff_days=args.cutoff_days,
            snapshot_days=args.snapshot_days,
            overlap_fraction=args.overlap_fraction,
            seed=args.seed,
            resolution=args.resolution,
            min_community_size=args.min_community_size,
            match_threshold=args.match_threshold,
        )


def _identity_parser(description: str) -> argparse.ArgumentParser:
    paths = default_paths()
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--input", type=Path, default=paths["graph_matching"])
    parser.add_argument("--output", type=Path, default=paths["stage_identification"])
    parser.add_argument("--approach", choices=[*APPROACHES, "all"], default="all")
    parser.add_argument("--jaccard-threshold", type=float, default=0.0,
                        help="Minimum Jaccard used for identity inheritance candidates.")
    parser.add_argument("--stability-threshold", type=float, default=0.4)
    return parser


def identity_events_main(argv: list[str] | None = None) -> None:
    """Step 2: observation IDs, identity transitions, identity groups and final groups."""
    args = _identity_parser("Assign persistent IDs to temporal Louvain communities.").parse_args(argv)
    for approach in _approaches(args.approach):
        run_identity(args.input, args.output, approach, args.jaccard_threshold, args.stability_threshold)


def stage_events_main(argv: list[str] | None = None) -> None:
    """Step 3: lifecycle events and the final groups with their event history."""
    args = _identity_parser("Classify temporal community lifecycle events.").parse_args(argv)
    approaches = _approaches(args.approach)
    for approach in approaches:
        run_events(args.input, args.output, approach, args.jaccard_threshold, args.stability_threshold)
    combine_final_communities(args.output, approaches)


def stage_identification_main(argv: list[str] | None = None) -> None:
    """Step 4: (u, g, t) tables and classic / event-based stages with the framework."""
    paths = default_paths()
    parser = argparse.ArgumentParser(
        description="Run classic and event-based stage analysis on final labeled groups."
    )
    parser.add_argument("--input", type=Path, default=paths["stage_identification"])
    parser.add_argument("--output", type=Path, default=paths["stage_analysis"])
    parser.add_argument("--approach", choices=[*APPROACHES, "all"], default="overlap",
                        help="Use overlap as the baseline; pass all to include comparison approaches.")
    parser.add_argument("--max-error", type=float, default=100.0,
                        help="Maximum bottom-up segmentation merge error used by Group.identify_stages.")
    args = parser.parse_args(argv)
    approaches = _approaches(args.approach)
    for approach in approaches:
        run_stage_analysis(args.input, args.output, approach, args.max_error)
    combine_stage_outputs(args.output, approaches)
