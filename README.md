# LLM-Guided V2V Semantic Arbitration for Cooperative Lane-Change Planning

This repository provides the trial records and scoring code for **Table II (Case 2: Selecting Release Versus Hold)**. The comparison covers six methods on 12 road–lane configurations, with one yielding and one advancing condition per road: 144 trials in total.

The scripts evaluate the saved trajectories. They reproduce the table and summarize the parser results by message wording without running CARLA or making LLM requests. Training and simulation code are outside this release.

## Run the evaluation

Requirements: Python 3.10 or later and NumPy. Tested with Python 3.11.15 and NumPy 2.4.6 on CPU.

```bash
git clone https://github.com/VincentLiuUK/llm-tsac-table-ii.git
cd llm-tsac-table-ii
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python recompute.py --output recomputed
python analyze_messages.py --output recomputed
```

The commands write to `recomputed/`; [`results/`](results/) contains the reference outputs. On Windows, use `.venv\Scripts\activate` to activate the environment.

## Table II

| Method | Release time (s) | Hold safe | Task success |
|---|---:|---:|---:|
| TSAC | 1.400 | 0/12 | 12/24 |
| Classical gap/TTC | 1.096 | 0/12 | 12/24 |
| Deterministic fast gate | 0.996 | 0/12 | 12/24 |
| Keyword parser | 3.013 | 12/12 | 24/24 |
| LLM-TSAC | 1.146 | 12/12 | 24/24 |
| Semantic-label ref. | 1.083 | 12/12 | 24/24 |

Release time is averaged over the 12 yielding trials. Hold safe counts the 12 advancing trials; task success covers both conditions. Here, release means reaching the target lane, not issuing a maneuver label. It is measured from step 60 to the first of eight consecutive samples within ±0.55 m of the target-lane centerline, at a control interval of 0.05 s.

The CSV label `Direct label` denotes the paper's semantic-label reference. TSAC, gap/TTC, the fast gate and the keyword parser are adapter baselines; LLM-TSAC is the LLM method. No unmodified author baseline is evaluated in this table.

## Parser comparison

[`keyword_parser.py`](keyword_parser.py) applies the experimental phrase rules to the sender role and message text. It releases only when it recognizes both front clearance and rear yielding; otherwise it holds. [`analyze_messages.py`](analyze_messages.py) checks the 24 parser decisions against the recorded decisions and pairs each trial with LLM-TSAC on the same road.

On the three yielding roads with direct wording, the parser recognized both commitments and the vehicle arrived 0.067 s earlier than with LLM-TSAC. On the other nine roads, it initially held and the vehicle arrived 2.511 s later. Across all 12 yielding roads, the mean difference was 1.867 s. Both methods completed 24/24 physical tasks; the parser's initial maneuver matched the intended label in 15/24 trials.

The [evaluation notes](docs/evaluation.md) give the wording groups, the Town06 road 29 example, timing conventions, scoring thresholds and a note on the recomputed confidence interval.

## Code and records

| File or directory | Contents |
|---|---|
| [`recompute.py`](recompute.py) | Recompute cross-track error, release time, hold and task scores, and paired statistics |
| [`keyword_parser.py`](keyword_parser.py) | Role-specific phrase matching and release/hold selection |
| [`analyze_messages.py`](analyze_messages.py) | Message comparisons, initial reference-edit records and wording groups |
| [`trials.csv`](trials.csv) | Manifest for all 144 trials, conditions, methods and relative input paths |
| [`data/`](data/) | Trajectory and target-reference arrays, one `.npz` per trial |
| [`inputs/`](inputs/) | Recorded messages, responses, first plan application, editor diagnostics and settings |
| [`results/timing_records.csv`](results/timing_records.csv) | Message receipt, request duration, scheduled availability, application and lane acquisition |
| [`results/trial_scores.csv`](results/trial_scores.csv) | Recomputed per-trial metrics and outcomes |
| [`results/message_decisions.csv`](results/message_decisions.csv) | Actual messages, parser decisions, LLM proposals and initial reference edits for 24 matched trials |
| [`results/message_groups.csv`](results/message_groups.csv) | The four wording groups and their paired differences |
| [`results/table_ii.csv`](results/table_ii.csv) | Six aggregate rows |
| [`results/cte_samples.csv`](results/cte_samples.csv) | Cross-track error for the 25,920 stored trajectory samples, including end padding |
| [`results/verification.json`](results/verification.json) | Consistency checks, paired means and bootstrap settings |
| [`cohort_manifest.json`](cohort_manifest.json) | Road list, evaluation seed and data provenance |
| [`source_provenance.csv`](source_provenance.csv) | Original project-relative identifiers and retained source checksums |
| [`SHA256SUMS.csv`](SHA256SUMS.csv) | Checksums of the files in this release |

Array shapes and record fields are described in the [data format section](docs/evaluation.md#data-format). Historical filenames use `case1_cooperative_merge` for the experiment called **Case 2** in the paper.
