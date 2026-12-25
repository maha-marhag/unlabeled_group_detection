#!/usr/bin/env python3
"""Step 1 of the labeling pipeline: snapshots, Louvain communities and the Jaccard audit list.

Command-line wrapper around ``dynamic_group_labeling.cli.graph_matching_main``; run with
``--help`` for the options. The implementation lives in the package.
"""

from dynamic_group_labeling.cli import graph_matching_main

if __name__ == "__main__":
    graph_matching_main()
