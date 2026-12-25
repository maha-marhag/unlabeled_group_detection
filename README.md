# dynamic_group_labeling

Python package that labels dynamic groups in a temporal interaction network and
hands them to the Dynamic Groups Framework (`group_analysis`). It builds graph
snapshots, detects communities, links them across snapshots into identity
chains, classifies lifecycle events, and provides the `(u, g, t)` relation and
an event-based stage segmentation for the framework.

```
src/dynamic_group_labeling/   the package
scripts/                      command lines of the four pipeline steps
analysis/                     comparison, sensitivity and figure scripts of the study
notebooks/                    one notebook per script, plus the framework demo
tests/                        unit tests and the end-to-end framework test
outputs/                      tables and figures of the study
```

## Installation

Requires Python 3.10 or newer. Louvain results depend on the `networkx`
version: the tables under `outputs/` were produced with networkx 3.4.2, and the
package accepts any 3.4.x release. Install the framework before this package;
`group_analysis` is not on PyPI, so pip cannot resolve it on its own.

```bash
python3 -m venv .venv && source .venv/bin/activate

# 1. the framework (not on PyPI); v020.zip lies in the project root
unzip -q ../v020.zip -d /tmp/v020
python -m pip install /tmp/v020/v020/group_analysis

# 2. this package; add the extras for the analysis scripts and the tests
python -m pip install -e ".[analysis,test]"
```

## Usage

```python
from dynamic_group_labeling import label_dynamic_groups, classic_stages, event_stages
from dynamic_group_labeling.snapshots import load_edges

edges = load_edges("dataset/email-Eu-core-temporal.txt", cutoff_days=526)
result = label_dynamic_groups(edges, approach="overlap")

memberships = result.memberships()      # [(u, g, t), ...]: member, final label, snapshot
system = result.to_system()             # group_analysis.System, group profiles prepared
boundaries = result.event_boundaries()  # {g: [split / merge snapshots]}

for name, group in system.group_profiles.items():
    classic = classic_stages(group, max_error=100)               # Group.identify_stages
    event_based = event_stages(group, boundaries.get(name, []))  # events as boundaries
```

Input: a DataFrame with integer columns `src`, `dst`, `ts` (seconds).
`load_edges` reads a whitespace-separated edge list and cuts it at
`cutoff_days`; any other temporal edge list works the same way.

`label_dynamic_groups(edges, approach, **options)`:

| Option | Default | Meaning |
| --- | --- | --- |
| `approach` | `"overlap"` | `cumulative`, `interval` or `overlap` snapshot windows |
| `cutoff_days`, `snapshot_days`, `overlap_fraction` | data extent, 50, 0.5 | window geometry; window ends are anchored at the cutoff, which defaults to the day after the last edge (526 for the study, whose edges are cut at day 526 by `load_edges`) |
| `windows` | derived | explicit `SnapshotWindow` list instead of the geometry |
| `detector` | Louvain | `graph -> list[frozenset]`; `seed`, `resolution`, `min_community_size` configure the default |
| `stability_threshold` | 0.4 | a relation is accepted if prospective or retrospective stability reaches it; identity is inherited only along a relation that reaches it in the direction of the decision (see below) |
| `jaccard_threshold` | 0.0 | pre-filter on candidate relations |

`edges` must be a non-empty DataFrame with integer columns `src`, `dst`, `ts`;
anything else raises `ValueError` before any work is done. Edges after the
cutoff and before the first window start are not part of any snapshot.

Acceptance and inheritance use the threshold differently. A relation between
two communities of consecutive snapshots is accepted, and so counts for the
split and merge events, when either stability measure reaches the threshold.
Identity is carried only along relations that reach it in the direction of the
decision: in a split the parent's identity goes to the child with the highest
prospective stability among the children retaining at least the threshold of
the parent, and in a merge the merged community inherits from the parent with
the highest retrospective stability among the parents that account for at
least the threshold of it. A branch accepted on the other measure alone is
part of the event but cannot inherit; if no branch is eligible, every child
starts a new identity.

The returned `LabelingResult` holds `snapshots`, `assigned_ids`,
`transitions`, `groups`, `events` and `final_groups`.
`result.write_outputs(folder)` writes the tables of pipeline steps 1 to 3
in the layout of `outputs/`.

Modules: `snapshots` (edge list, windows, graphs), `communities` (detection,
Jaccard audit list), `identity` (observation IDs, identity groups), `events`
(lifecycle events), `segmentation` (framework `System`, classic and
event-based stages), `pipeline` (file-based steps), `io` (CSV), `cli`.

## Command lines

Run from this folder; every script accepts `--help`. Pipeline, in order
(also available as `dgl-graph-matching`, `dgl-identity-events`,
`dgl-stage-events`, `dgl-stage-identification`):

```bash
python scripts/graph_matching.py --approach all      # -> outputs/graph_matching/
python scripts/identity_events.py --approach all     # -> outputs/stage_identification/
python scripts/stage_events.py --approach all        # -> outputs/stage_identification/
python scripts/stage_identification_analysis.py --approach all   # -> outputs/stage_analysis/
```

Analysis of the study, in order:

```bash
python analysis/visualize_stage_identification.py    # paper-style stage figures
python analysis/visualize_classic_vs_event_overlay.py
python analysis/compare_approaches.py                # -> outputs/approach_comparison/
python analysis/config_sensitivity.py                # -> outputs/sensitivity_analysis/ (cached runs/)
python analysis/sensitivity_plots.py
python analysis/fixed_window_sensitivity.py
python analysis/one_to_one_matching.py
python analysis/plot_sensitivity_heatmap.py          # -> outputs/sensitivity_analysis/figures/sensitivity_S_theta.png
python analysis/plot_group_history.py --approach overlap --group c04   # -> outputs/stage_analysis/figures/
python analysis/algorithm_comparison.py              # -> outputs/algorithm_comparison/
```

Default parameters are those of the study (50-day windows anchored at day
526, Louvain seed 42, resolution 1.0, minimum community size 3, stability
threshold 0.4). Figure files differ in bytes between matplotlib versions;
the CSV tables reproduce exactly.

## Tests

```bash
python -m pytest
```

`tests/test_framework_integration.py` is the end-to-end check: a synthetic
edge list with a known merge and split goes through `label_dynamic_groups`,
into a framework `System` and through both segmentations, and the in-memory
result is compared byte for byte with the file-based steps.

## Notebooks

One notebook per script in `notebooks/` (`{script}_notebook.ipynb`) and
`framework_integration_notebook.ipynb` for the API above. Use the `.venv`
interpreter as the kernel; install `jupyterlab` if Jupyter is missing.
