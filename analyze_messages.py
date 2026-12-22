"""Pair recorded messages, initial plan edits and scored release times by road."""

import argparse
from fractions import Fraction
import json
from pathlib import Path

from keyword_parser import parse_messages
from recompute import display, read_csv, semantic_action, write_csv


def edit_record(evidence):
    application = evidence["chosen_cohort_first_application"]
    diagnostics = application.get("editor_diagnostics") or {}
    ego = diagnostics.get("vehicles", {}).get("vehicle_1", {})
    speed_delta = ego.get("speed_delta_mps")
    hold_events = [
        event
        for event in diagnostics.get("runtime_deadline_shaping", {}).get("events", [])
        if event.get("type") == "online_hold_reference_buffer"
        and event.get("vehicle") == 0
        and event.get("hold_offset_m", 0) != 0
    ]
    hold_event = hold_events[0] if hold_events else {}
    return {
        "plan_application_step": application.get("application_step", "NA"),
        "speed_reference_update_step": (
            application["application_step"]
            if speed_delta is not None and speed_delta != 0
            else "NA"
        ),
        "speed_reference_delta_mps": speed_delta if speed_delta is not None else "NA",
        "hold_reference_update_step": hold_event.get("step_index", "NA"),
        "hold_offset_m": hold_event.get("hold_offset_m", "NA"),
    }


def main():
    argument_parser = argparse.ArgumentParser(description=__doc__)
    argument_parser.add_argument("--output", type=Path, default=Path("results"))
    arguments = argument_parser.parse_args()
    root = Path(__file__).resolve().parent
    output = arguments.output.resolve()
    rows = read_csv(root / "trials.csv")
    scores = {
        row["trial_id"]: row for row in read_csv(output / "trial_scores.csv")
    }
    llm_trials = {
        (row["road"], row["condition"]): row
        for row in rows if row["method"] == "LLM-TSAC"
    }
    decisions = []
    for row in rows:
        if row["method"] != "Keyword parser":
            continue
        llm_row = llm_trials[(row["road"], row["condition"])]
        parser_evidence = json.loads((root / row["input_file"]).read_text())
        llm_evidence = json.loads((root / llm_row["input_file"]).read_text())
        parser_messages = parser_evidence["message_bundle"]["events"]
        llm_messages = llm_evidence["message_bundle"]["events"]
        message_text = lambda events: [
            (event["sender_role"], event["utterance"]) for event in events
        ]
        assert message_text(parser_messages) == message_text(llm_messages)
        parsed = parse_messages(parser_messages)
        recorded = semantic_action(parser_evidence["semantic_scoring_events"])
        assert parsed["mode"] == recorded, (row["trial_id"], parsed, recorded)
        parser_score = scores[row["trial_id"]]
        llm_score = scores[llm_row["trial_id"]]
        source_query = llm_evidence["original_query"]
        response = json.loads(source_query["raw_response"])
        is_release = row["condition"] == "yielding"
        decision = {
            "road": row["road"],
            "condition": row["condition"],
            "wording_family": row["paraphrase_family"],
            "parser_trial_id": row["trial_id"],
            "llm_trial_id": llm_row["trial_id"],
            "message_receipt_step": min(event["received_step"] for event in parser_messages),
            "target_front_message": next(event["utterance"] for event in parser_messages if event["sender_role"] == "target_front"),
            "target_rear_message": next(event["utterance"] for event in parser_messages if event["sender_role"] == "target_rear"),
            "parser_front_commitment": parsed["front_commitment"],
            "parser_rear_commitment": parsed["rear_commitment"],
            "parser_candidate": parsed["candidate"],
            "parser_mode": parsed["mode"],
            "llm_source_query_step": source_query["step_label"],
            "llm_recorded_request_duration_s": source_query["recorded_request_duration_s"],
            "llm_proposal": response["a"],
            "parser_acquisition_step": parser_score["first_8_sample_acquisition_step"],
            "llm_acquisition_step": llm_score["first_8_sample_acquisition_step"],
            "parser_release_time_s": parser_score["release_time_s"],
            "llm_release_time_s": llm_score["release_time_s"],
            "parser_task_success": parser_score["task_success"],
            "llm_task_success": llm_score["task_success"],
            "parser_release_ticks": int(parser_score["release_step"]) - 60 if is_release else "NA",
            "llm_release_ticks": int(llm_score["release_step"]) - 60 if is_release else "NA",
        }
        for method, evidence in (("parser", parser_evidence), ("llm", llm_evidence)):
            decision.update({method + "_" + key: value for key, value in edit_record(evidence).items()})
        decisions.append(decision)
    assert len(decisions) == 24
    grouped = []
    for family in ("direct_v1", "temporal_v2", "negation_v3", "indirect_v4", "all"):
        selected = [
            row for row in decisions
            if row["condition"] == "yielding"
            and (family == "all" or row["wording_family"] == family)
        ]
        assert len(selected) == (12 if family == "all" else 3), family
        parser_mean = Fraction(sum(row["parser_release_ticks"] for row in selected), 20 * len(selected))
        llm_mean = Fraction(sum(row["llm_release_ticks"] for row in selected), 20 * len(selected))
        grouped.append({
            "wording_family": family,
            "roads": len(selected),
            "parser_release_proposals": sum(row["parser_mode"] == "release" for row in selected),
            "llm_release_proposals": sum(row["llm_proposal"] == "release" for row in selected),
            "parser_mean_s": display(parser_mean),
            "llm_mean_s": display(llm_mean),
            "parser_minus_llm_s": display(parser_mean - llm_mean),
        })
    write_csv(output / "message_decisions.csv", decisions)
    write_csv(output / "message_groups.csv", grouped)
    print(json.dumps(grouped, indent=2))


if __name__ == "__main__":
    main()
