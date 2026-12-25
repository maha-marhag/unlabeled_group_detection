#!/usr/bin/env python3
"""Stage identification: (u, g, t) tables and classic / event-based stages with the framework.

Command-line wrapper around ``dynamic_group_labeling.cli.stage_identification_main``; run with
``--help`` for the options. The implementation lives in the package.
"""

from dynamic_group_labeling.cli import stage_identification_main

if __name__ == "__main__":
    stage_identification_main()
