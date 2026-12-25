#!/usr/bin/env python3
"""Step 3 of the labeling pipeline: lifecycle events and the final groups with their events.

Command-line wrapper around ``dynamic_group_labeling.cli.stage_events_main``; run with
``--help`` for the options. The implementation lives in the package.
"""

from dynamic_group_labeling.cli import stage_events_main

if __name__ == "__main__":
    stage_events_main()
