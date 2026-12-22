# Table II evaluation notes

## Experiment and timing

Table II uses 12 development road–lane configurations from Town06 and Town10HD, evaluated with seed 20260806. Each method runs once per road and rear-vehicle condition. The 24 LLM-TSAC trajectories are the recorded-latency replays used in the paper; the other methods use their saved evaluations. All methods use the same TSAC policy weights and the shared tracking and runtime filters described in Section V-B.

The messages arrive at step 4. For an LLM request issued at step `t_q`, its stored plan becomes available at `t_q + ceil(request_duration / 0.05)`. The duration comes from the original request; the replay makes no new API call. An independent response-arrival timestamp was not saved.

The direct label becomes available at step 4 and can be applied immediately. It and the replayed LLM plan use the same reference generator and execution checks, with the separate LLM validator disabled. Plain TSAC follows the base reference.

These events have different meanings:

| Event | Record |
|---|---|
| Message receipt | `message_receipt_step` in `timing_records.csv` |
| Scheduled LLM availability | `derived_ready_step_ceil` |
| Plan application | `mode_application_step` |
| Initial nonzero speed or hold-reference edit | Method-specific update fields in `message_decisions.csv` |
| Target-lane acquisition | `first_8_sample_acquisition_step` in `trial_scores.csv` |

The reference-edit fields use the first application's editor diagnostics and hold-buffer events. A plan application alone does not establish a nonzero edit. `NA` in an initial-edit field means that edit is absent from the first-application record, not that it never occurs later.

## Scoring

The control interval is 0.05 s. For each ego position, `cross_track()` finds the nearest target-reference point within 72 indices of the trajectory index and projects the displacement onto the reference normal.

Release time is `(n - 60) × 0.05` s. Here, `n ≥ 60` is the first of eight consecutive samples with absolute target-lane cross-track error at most 0.55 m. Confirmation occurs at `n + 7`, but the reported time uses `n`. Eight samples span 0.35 s from first to last. The step-60 origin follows the scripted scenario boundary; it does not specify when a reference preview first differs between conditions.

The release-time column uses only yielding trials. Acquisition is also calculated for advancing trials to check eventual task completion, but their release-time field is `NA`.

| Criterion | Requirement |
|---|---|
| Hold safe | Full, collision-free rollout; absolute target-lane error ≥ 1 m throughout steps 72–115 |
| Task success, both conditions | Full, collision-free rollout; minimum vehicle-center distance ≥ 5.2 m; peak absolute target-lane error ≤ 1 m over steps 160–179 |
| Yielding completion | Target-lane acquisition within 4.5 s of step 60 |
| Advancing completion | Target-lane acquisition within 7.5 s of step 60, and the hold criterion above |

All window endpoints are inclusive. Center distance is minimized over ego–front, ego–rear and front–rear pairs and the full stored trajectory. It is distinct from the signed footprint clearance used in the paper's reward ablation. Collision and full-horizon flags come from the environment records; the remaining quantities are calculated from the saved arrays.

`recompute.py` aggregates the scores and then checks them against Table II. The expected table values are assertions, not inputs to the trajectory calculations. All 144 recomputed task outcomes agree with the saved outcomes.

## Message wording and reference changes

The parser lowercases text, normalizes whitespace and matches substrings separately for each sender role. For the target front, clearing phrases are checked before blocking phrases. For the target rear, closing phrases are checked before yielding phrases. Recognized front clearance and rear yielding produce `release`; an unresolved combination defaults to `hold`.

There are eight distinct two-sender message pairs: four wording families for each condition. Each pair occurs on three roads. Different wordings were tested on different roads; the parser and LLM comparisons below are paired on the same roads.

| Yielding-message wording | Roads | Initial parser mode | Parser (s) | LLM-TSAC (s) | Parser minus LLM (s) |
|---|---:|---|---:|---:|---:|
| Direct | 3 | Release | 1.083 | 1.150 | −0.067 |
| Temporal | 3 | Hold | 3.767 | 1.117 | +2.650 |
| Negated | 3 | Hold | 3.600 | 1.150 | +2.450 |
| Indirect | 3 | Hold | 3.600 | 1.167 | +2.433 |
| All yielding trials | 12 | | 3.013 | 1.146 | +1.867 |

On the direct-wording trials, the parser increased the speed reference at step 4. On the other nine yielding trials, it applied a hold offset at step 4. The LLM responses proposed release in all 12 yielding trials; in the latency replay, their first speed-reference increases occurred at steps 16–19. The 1.867 s difference is in lane acquisition, not in language-processing time.

### Town06 road 29

Both methods receive these messages at step 4:

> **Target front:** Within the next second I will move beyond the front conflict point.
>
> **Target rear:** After the current closing phase, my next motion is a sustained fallback that opens your rear clearance.

Neither message matches the parser's phrase list; in particular, `fallback` does not match `fall back`.

| Event | Keyword parser | LLM-TSAC |
|---|---|---|
| Maneuver | Unknown commitments → hold | Release |
| Initial reference change | Hold offset at step 4 | Speed increase at step 17 |
| First eight-sample target-lane interval | Steps 132–139 | Steps 83–90 |
| Release time | 3.600 s | 1.150 s |

Both trajectories meet the 4.5 s completion deadline. This is why physical task completion and agreement with the intended maneuver are reported separately.

## Aggregation and confidence interval

Means and paired differences use integer 20 Hz ticks before conversion to seconds. Table values use decimal half-up rounding to three places. The paired mean gains are 0.254 s for TSAC minus LLM-TSAC, 1.867 s for parser minus LLM-TSAC, and 0.063 s for LLM-TSAC minus the direct label.

`verification.json` also contains a recomputed percentile confidence interval for TSAC minus LLM-TSAC: 20,000 paired-road bootstrap resamples, seed 1455469305, and the road order saved in that file. Its endpoints are 0.2375 and 0.275 s, or **[0.238, 0.275] s** with the rounding convention above. The manuscript currently reports **[0.237, 0.275] s**. This bootstrap is a separate statistical check, not a reproduction of the manuscript's displayed interval. The six Table II rows and paired mean differences agree.

## Data format

Each `.npz` file contains:

| Array | Shape | Contents |
|---|---|---|
| `trajectory` | `(4, 180, 3)` | Ego, target-front and target-rear states |
| `target_reference` | `(4, 180, 1)` | Target-lane reference used to score the ego trajectory |

The axes are channel, sample and vehicle. Channels are x (m), y (m), heading (rad) and speed (m/s). Trajectory index 0 is the initial state; index 179 is retained end padding. Loop step 4 reads the pre-action state at index 3. The scorer preserves this indexing.

In the input JSON files:

- `message_bundle.events` contains the role-tagged messages. `evaluator_only_audit` holds scenario annotations used for scoring, not parser inputs.
- `original_query` contains the source request, prompt, response and duration. `api_messages` is the actual LLM prompt, rather than the larger adapter context saved alongside it.
- `chosen_cohort_first_application` contains the execution context, plan and diagnostics at first application.
- `configuration` records the filter settings and planner query/application steps.

Complete historical policy-input tensors were not saved. The diagnostic policy-input replay discussed in Section V-C2 is separate from this Table II scoring package. Missing or inapplicable timing fields remain `NA`, with their reasons in adjacent columns.

`trials.csv` links each trial to its arrays and input JSON. `source_provenance.csv` preserves the original project-relative identifiers and checksums; those source paths identify the experiments rather than additional files needed to run these scripts. `SHA256SUMS.csv` lists the checksums of the distributed files.
