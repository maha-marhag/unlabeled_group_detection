#!/usr/bin/env python3
"""Step 2 of the labeling pipeline: observation IDs, identity transitions and identity groups.

Command-line wrapper around ``dynamic_group_labeling.cli.identity_events_main``; run with
``--help`` for the options. The implementation lives in the package.
"""

from dynamic_group_labeling.cli import identity_events_main

if __name__ == "__main__":
    identity_events_main()
