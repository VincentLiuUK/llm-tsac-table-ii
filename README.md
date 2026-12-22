# LLM-TSAC: release–hold evaluation

Data and evaluation code for Table II of **LLM-Guided V2V Semantic Arbitration for Cooperative Lane-Change Planning**.

The repository contains all **144 trials**: six methods evaluated on 12 roads, each with a yielding and an advancing rear vehicle. It includes the retained vehicle trajectories, target references, V2V messages, LLM responses, request durations, plan-application records, and code that recomputes release time and task success.

## Reproduce the results

Use Python 3.10 or later and NumPy. The package was verified with Python 3.11.15 and NumPy 2.4.6. A CPU is sufficient; no simulator, model weights or API key is required.

```bash
git clone https://github.com/VincentLiuUK/llm-tsac-table-ii.git
cd llm-tsac-table-ii
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python recompute.py --output recomputed
python analyze_messages.py --output recomputed
```

The scripts write fresh results to `recomputed/`. The checked results are also available in [`results/`](results/). On Windows, activate the environment with `.venv\Scripts\activate`.

## Table II

| Method | Release time (s) | Hold safe | Task success |
|---|---:|---:|---:|
| TSAC | 1.400 | 0/12 | 12/24 |
| Classical gap/TTC | 1.096 | 0/12 | 12/24 |
| Deterministic fast gate | 0.996 | 0/12 | 12/24 |
| Keyword parser | 3.013 | 12/12 | 24/24 |
| LLM-TSAC | 1.146 | 12/12 | 24/24 |
| Semantic-label reference | 1.083 | 12/12 | 24/24 |

`Direct label` in the CSV files denotes the semantic-label reference. TSAC, gap/TTC, the fast gate and the keyword parser are **adapter baselines**; LLM-TSAC is the **LLM method**. The direct label is a structured semantic reference. These results do not refer to an unmodified author baseline.

Release-time means use the 12 yielding trials. Hold counts use the 12 advancing trials; task counts use both conditions. [`recompute.py`](recompute.py) scores the arrays before checking the reported values. Expected values are used only in the final consistency checks.

## Release criterion and time origins

The control interval is 0.05 s. The scorer computes the ego vehicle's signed cross-track error relative to the target-lane reference. For each trajectory sample, it finds the nearest reference point within 72 indices on either side and projects the displacement onto the reference normal.

Release time is `(n - 60) * 0.05` seconds, where `n >= 60` is the first of eight consecutive samples within **±0.55 m** of the target-lane centerline. The interval is confirmed at `n + 7`; the reported time uses its start. Eight samples span 0.35 s. Missing acquisition is recorded as `NA`. Release time is inapplicable to advancing trials, even when the vehicle eventually enters the target lane.

The recordings use three distinct events:

- **Message receipt:** step 4.
- **Plan application:** the recorded step at which the selected plan is made available to the reference editor. For the LLM replay, the schedule is `query_step + ceil(request_duration / 0.05)`.
- **Scoring origin:** step 60, the scripted boundary between the two rear-vehicle futures.

Event step labels and recorded request durations are retained. An independent API response-arrival timestamp and complete historical policy-input tensors were not recorded. The event tables preserve these missing fields as `NA`.

The LLM trials are the retained recorded-latency replays; the other methods use their retained evaluations. Running these scripts evaluates those trajectories offline.

## Hold and task criteria

`Hold safe` requires a full collision-free rollout and an absolute ego target-lane cross-track error of at least 1 m throughout steps 72–115. Task success additionally requires minimum inter-vehicle center distance of at least 5.2 m, peak absolute target-lane cross-track error of at most 1 m over steps 160–179, and target-lane acquisition within 4.5 s for yielding or 7.5 s for advancing. These deadlines use step 60 as their origin. Advancing trials must also pass the hold criterion.

Collision and full-horizon flags are taken from the retained environment records. Trajectory acquisition, clearance, late error and task outcomes are recomputed. Selecting the intended maneuver and completing the physical task are scored separately.

## Messages, parser and the 1.867 s difference

[`keyword_parser.py`](keyword_parser.py) contains the role-specific phrase rules extracted from the experimental adapter. It uses only the sender role and message text. It proposes release when it recognizes both front clearance and rear yielding; unrecognized combinations default to hold. [`analyze_messages.py`](analyze_messages.py) checks its decisions against all 24 retained parser trials and pairs them with the LLM trials on the same roads.

| Yielding-message wording | Roads | Parser mode | Parser (s) | LLM-TSAC (s) | Parser minus LLM (s) |
|---|---:|---|---:|---:|---:|
| Direct | 3 | Release | 1.083 | 1.150 | −0.067 |
| Temporal | 3 | Hold | 3.767 | 1.117 | +2.650 |
| Negated | 3 | Hold | 3.600 | 1.150 | +2.450 |
| Indirect | 3 | Hold | 3.600 | 1.167 | +2.433 |
| All yielding trials | 12 | | 3.013 | 1.146 | +1.867 |

Each of eight distinct message pairs occurs on three roads: four wording families for each rear-vehicle condition. Different wordings were evaluated on different roads. The method comparisons within each wording group are paired by road.

For example, on Town06 road 29 the parser applied a hold offset at step 4. The recorded LLM plan first increased the speed reference at step 17. Target-lane acquisition occurred at steps 132 and 83, respectively, giving 3.600 s and 1.150 s. Both trajectories met the task deadline. The group differences are computed from unrounded time steps.

## Files

| File or directory | Contents |
|---|---|
| [`recompute.py`](recompute.py) | Cross-track error, release and hold scoring, method aggregates and paired statistics |
| [`keyword_parser.py`](keyword_parser.py) | Role-specific phrase matching and release/hold selection |
| [`analyze_messages.py`](analyze_messages.py) | Message comparisons, initial reference-edit records and wording groups |
| [`trials.csv`](trials.csv) | Manifest for all 144 trials, conditions, methods and relative input paths |
| [`data/`](data/) | Trajectory and target-reference arrays, one `.npz` per trial |
| [`inputs/`](inputs/) | Recorded messages, responses, first plan application, editor diagnostics and settings |
| [`results/timing_records.csv`](results/timing_records.csv) | Receipt, request duration, derived availability, application and acquisition for all 144 trials |
| [`results/trial_scores.csv`](results/trial_scores.csv) | Recomputed per-trial metrics and outcomes |
| [`results/message_decisions.csv`](results/message_decisions.csv) | Actual messages, parser decisions, LLM proposals and initial reference edits for 24 pairs |
| [`results/message_groups.csv`](results/message_groups.csv) | The four wording groups and their paired differences |
| [`results/table_ii.csv`](results/table_ii.csv) | Six aggregate rows |
| [`results/cte_samples.csv`](results/cte_samples.csv) | Cross-track error at all 25,920 recorded time steps |
| [`results/verification.json`](results/verification.json) | Consistency checks, paired means and bootstrap settings |
| [`cohort_manifest.json`](cohort_manifest.json) | Road list, evaluation seed and data provenance |
| [`source_provenance.csv`](source_provenance.csv) | Original project-relative identifiers and retained source checksums |
| [`SHA256SUMS.csv`](SHA256SUMS.csv) | Checksums of the files in this release |

The arrays have shape `(4, 180, 3)`: channels are x (m), y (m), heading (rad) and speed (m/s); actors are ego, target front and target rear. Array index 0 is the initial state; the last sample is retained padding. Loop step 4 reads the pre-action state at index 3.

In each input JSON, `original_query` contains the response-source request and duration, while `chosen_cohort_first_application` contains the selected execution's application context. `message_bundle.evaluator_only_audit` stores scenario annotations used for evaluation; the parser receives only the message events. `api_messages` records the actual LLM prompt.

The initial reference-edit fields in `message_decisions.csv` are extracted from the first application's editor diagnostics and hold-buffer events. They distinguish a nonzero speed or lateral reference edit from merely applying a plan; an absent edit in that record is `NA`.

Means are computed from integer 20 Hz ticks, with decimal half-up rounding to three places. The bootstrap in `verification.json` resamples paired roads 20,000 times with a recorded deterministic seed. All 144 task outcomes match the retained results.
