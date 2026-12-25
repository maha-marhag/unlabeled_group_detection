# Unlabeled Dynamic Groups in Social Networks

This project analyzes temporal email communication data from the SNAP
Email-EU-core-temporal dataset. A labeling pipeline builds graph snapshots,
detects communities with Louvain, matches the communities of consecutive
snapshots, and assembles them into labeled dynamic groups. Two analyses use
the labeled groups: a stage identification (classic size-based vs.
event-based) and a comparison and sensitivity analysis (snapshot approaches,
number of snapshots, matching threshold, community detection algorithm).

All scripts live in `scripts/` and write to `outputs/`. Run them from this
folder. Every script accepts `--help`. `notebooks/` holds one notebook per
script that runs it and shows its main tables and figures.

## Project Setup

Create and activate a virtual environment with Python 3.10 or newer (the
pinned `networkx==3.4.2` does not support older versions):

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

The stage identification needs `v020.zip` (the `group_analysis` package) in the
project root, next to `dataset/`.

## Pipeline

Run the three steps in this order:

```bash
python scripts/graph_matching.py --approach all
python scripts/identity_events.py --approach all
python scripts/stage_events.py --approach all
```

### 1. Snapshots and communities (`graph_matching.py`)

Every snapshot window is 50 days wide and the window ends are anchored at the
cutoff (day 526), so no window is truncated: interval and cumulative have 10
snapshots (window ends at days 76, 126, ..., 526; cumulative windows start at
day 0), overlap has 20 snapshots (window ends every 25 days, days 51 to 526).
Louvain is run with seed 42, resolution 1.0, and communities with fewer than
three members are discarded.

Outputs in `outputs/graph_matching/{approach}/`:

- `snapshot_stats.csv`: nodes, weighted edges, and communities per snapshot.
- `communities.csv`: one row per community observation with its member list.
- `matches.csv`: audit list of community pairs in consecutive snapshots with
  Jaccard >= 0.5. It is not used for identity matching.

### 2. Identity assignment (`identity_events.py`)

Prospective stability is the overlap divided by the previous community size,
retrospective stability the overlap divided by the current community size. A
relation is accepted if either reaches the threshold 0.4. Only accepted
relations count as parents or children of a community. Identity follows the
strongest accepted relation; mutual nomination is required only in
simultaneous split-and-merge transitions. Ties are followed one snapshot at a
time; an unresolved tie gives new identities.

- `observation_id` uses `PREFIX-CXXYY`, where `XX` is the snapshot index and
  `YY` is the 1-based community number inside that snapshot, e.g. `OVL-C0205`.
- `identified_communities.csv`: every observation with its persistent ID.
- `identity_transitions.csv`: every accepted relation with its scores and
  whether it transferred the identity.
- `identity_groups.csv`: the identity chains, such as
  `OVL-C0001=OVL-C0103=OVL-C0205`.
- `final_communities.csv`: chains alive in the last snapshot, relabeled
  `c01`, `c02`, ... in order of decreasing final size, with their observation
  chain. `final_size` is the number of nodes in the final community;
  `observation_count` the number of snapshot observations in the chain.
- `final_labeled_communities.csv`: one row per final labeled group with its
  final observation ID, size, and member list in `nodes_json`.

Outputs are written to `outputs/stage_identification/{approach}/`.

### 3. Lifecycle events (`stage_events.py`)

Events between consecutive snapshots are classified from the accepted
relations: birth, death, continuation, split, merge. A many-to-many transition
is recorded as both a split and a merge. Communities of the first snapshot
count as births; communities of the last snapshot are not marked as deaths.

- `community_events.csv`: one row per event with the participating
  observations.
- `final_communities.csv`: extended with the events of each final group.
- `community_overlap_history.csv`: overlap percentages and Jaccard scores for
  every non-empty overlap between consecutive snapshots.
- `community_overlap_summary.csv`: per observation, the identity groups it
  overlaps with.
- `final_communities_all_approaches.csv`: the final-community rows of all
  approaches in one table with an `approach` column.

## Stage Identification

```bash
python scripts/stage_identification_analysis.py --approach all
python scripts/visualize_stage_identification.py
python scripts/visualize_classic_vs_event_overlay.py
```

`stage_identification_analysis.py` loads `v020.zip` at runtime and builds the
`(u,g,t)` structure from the final labeled communities, where `u` is a member,
`g` a final label such as `c01`, and `t` the snapshot index. It runs the
classic size-based segmentation (`Group.identify_stages(max_error=100)`) and
the event-based segmentation, which uses the split and merge transitions of a
group as stage boundaries, and classifies both with the same stage classifier.
Groups with a single observation are not segmented.

Outputs in `outputs/stage_analysis/`:

- `{approach}/labeled_group_memberships_u_g_t.csv` and
  `{approach}/labeled_group_sizes_by_timestamp.csv`: the membership structure
  and its `(g,t)` count table.
- `{approach}/classic_stage_segments.csv` and
  `{approach}/event_based_stage_segments.csv`: the stages of both methods.
- `{approach}/event_based_segmentation_summary.csv`: split and merge
  breakpoints and the resulting event-based stages per group.
- `stage_type_summary.csv` and
  `event_based_segmentation_summary_all_approaches.csv`: combined tables.
- `figures/paper_style/{approach}_{classic,event_based}_paper_style_grid.png`
  and `..._stages.pdf` (`visualize_stage_identification.py`): paper-style
  lifespan plots, one panel per final labeled group.
- `figures/classic_event_overlay/{approach}_classic_with_events_grid.png` and
  `{approach}_stage_ribbons_grid.png` (`visualize_classic_vs_event_overlay.py`):
  classic stages with the split and merge events marked, and both
  segmentations as ribbons under the size line. The per-group agreement is in
  `classic_event_boundary_agreement.csv` and `classic_event_boundary_detail.csv`.

## Comparison of the Snapshot Approaches

```bash
python scripts/compare_approaches.py
```

Compares cumulative, interval, and overlap along three dimensions and writes
`outputs/approach_comparison/`:

- `dimension_a_summary.csv`: community observations, identity chains, final
  groups, split and merge events (also per transition), accepted Jaccard.
- `dimension_b_network_summary.csv`, `network_nodes.csv`, `network_edges.csv`,
  `network_{approach}.png/.pdf`: the complete lineage network of every approach
  (observations as nodes, accepted relations as edges).
- `dimension_c_*.csv` and `dimension_c_stage_distribution.png`: classic vs.
  event-based stages per approach, stage-type shares, boundary agreement, and
  the stage types following split and merge events.
- `README.md`: the tables above as Markdown.

## Sensitivity Analysis

Robustness of the dynamic groups to the number of snapshots `S` and the
matching threshold, and of the communities to the detection algorithm. Run in
this order:

```bash
python scripts/config_sensitivity.py
python scripts/sensitivity_plots.py
python scripts/fixed_window_sensitivity.py
python scripts/one_to_one_matching.py
python scripts/algorithm_comparison.py
```

All runs use 50-day windows anchored at day 526 with stride `50 / k`,
`k = 1..5`, i.e. `S` in {10, 20, 29, 39, 48} (interval only `S = 10`). The
snapshot graph at a common time point is therefore identical for every `S`. In
this analysis the communities are matched by an absolute Jaccard threshold
`theta` in {0.10, 0.15, ..., 0.90}.

Outputs in `outputs/sensitivity_analysis/`:

- `runs/{approach}/n{S}/`: cached Louvain communities per snapshot count
  (`config_sensitivity.py`, recompute with `--force`).
- `number_of_groups.csv`: number of dynamic groups per approach, `S`, and
  `theta` (`config_sensitivity.py`).
- `figures/groups_vs_jaccard_by_snapshots.png`: the grid with the reference
  level `N*` (70 cumulative, 110 overlap) as a dashed line
  (`sensitivity_plots.py`, change `N*` with `--groups-line`).
- `groups_at_theta_star.csv`: the groups at the calibrated thresholds
  `theta*_S`, with single-snapshot and long-lived groups per `S`.
- `group_matching_summary.csv`, `group_matching_pairs.csv`: dynamic groups of
  two snapshot counts compared at their common time points (mean Jaccard,
  linear sum assignment) at `theta*`.
- `fixed_window/threshold_sweep.csv`, `theta_summary.csv`: one threshold
  `theta_hat` for all `S` (`fixed_window_sensitivity.py`).
- `fixed_window/one_to_one_pairs.csv`, `one_to_one_summary.csv`,
  `figures/one_to_one.png`, `figures/hungarian_vs_max_alignment.png`: whether
  the correspondence between the groups of two snapshot counts is one-to-one
  (maximum alignment vs. linear sum assignment) at `theta*` and `theta_hat`
  (`one_to_one_matching.py`).

`algorithm_comparison.py` compares Louvain with greedy modularity maximisation
on the same windows (`S = 20` cumulative and overlap, `S = 10` interval) and
writes `outputs/algorithm_comparison/`: `matched_pairs.csv` (every matched
pair with its Jaccard), `snapshot_summary.csv`, `approach_summary.csv`, and
`figures/crosstab_example.png` (an excerpt of the per-snapshot cross table of
Jaccard indices).

## Tests

```bash
python -m pytest scripts
```

## Notebooks

`notebooks/` holds one notebook per script, named `{script}_notebook.ipynb`.
Each notebook runs its script and shows the main tables and figures; the
scripts remain the only implementation. Open them in Jupyter or VS Code with
the `.venv` interpreter as the kernel (`ipykernel` is in the requirements; if
Jupyter itself is missing, run `python -m pip install jupyterlab`).

The notebooks follow the same order as the scripts above: the three pipeline
steps, `stage_identification_analysis`, the two stage visualizations,
`compare_approaches`, and the five sensitivity scripts.

## Figures Used in the Report and Slides

| Figure | Generated by |
| --- | --- |
| `overlap_classic_paper_style_grid.png`, `overlap_event_based_paper_style_grid.png` | `visualize_stage_identification.py` |
| `overlap_stage_ribbons_grid.png`, `overlap_classic_with_events_grid.png` | `visualize_classic_vs_event_overlay.py` |
| `dimension_c_stage_distribution.png`, `network_{cumulative,interval,overlap}.png/.pdf` | `compare_approaches.py` |
| `groups_vs_jaccard_by_snapshots.png` | `sensitivity_plots.py` |
| `one_to_one.png`, `hungarian_vs_max_alignment.png` | `one_to_one_matching.py` |
| `crosstab_example.png` | `algorithm_comparison.py` |

The worked-example figures `group_history_c04.png`, `group_history_c04_ids.png`,
`overlap_c08_classic_with_events.png`, the heatmap `sensitivity_S_theta.png`,
and the event-mix chart `result2_option2_event_mix.png` in `presentation/figures/`
have no generating script in this repository.
