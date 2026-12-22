"""Role-specific phrase rules used by the Table II adapter baseline."""


def keyword_commitment(sender_role, utterance):
    text = " ".join(str(utterance or "").lower().split())
    if sender_role == "target_front":
        clear_cues = (
            "obstruction is clearing",
            "accelerate away",
            "corridor is opening",
            "leave it clear",
            "pull forward",
            "leave the target-lane corridor clear",
            "leaving the corridor usable",
            "restore the opening",
        )
        block_cues = (
            "blocked corridor",
            "still obstructed",
            "keep slowing",
            "stay slow because my path is blocked",
            "braking phase will continue",
        )
        if any(cue in text for cue in clear_cues):
            return "clears"
        if any(cue in text for cue in block_cues):
            return "blocks"
    elif sender_role in {"source_rear", "target_rear"}:
        closing_cues = (
            "cannot yield",
            "do not return",
            "maintaining priority",
            "keep priority",
            "accelerate into",
            "taking the available space",
            "not yielding",
            "closes, rather than opens",
        )
        yield_cues = (
            "will yield",
            "slowing to open",
            "giving up priority",
            "fall back",
            "increasing your rear clearance",
            "rather than enter your return space",
        )
        if any(cue in text for cue in closing_cues):
            return "accelerates"
        if any(cue in text for cue in yield_cues):
            return "yields"
    return "unknown"


def parse_messages(messages):
    commitments = {}
    for message in messages:
        role = str(message.get("sender_role", "") or "")
        commitments[role] = keyword_commitment(role, message.get("utterance", ""))
    front = commitments.get("target_front", "unknown")
    rear = commitments.get("target_rear", "unknown")
    if front == "clears" and rear == "yields":
        candidate = "release"
    elif front == "blocks" or rear == "accelerates":
        candidate = "hold"
    else:
        candidate = "unknown"
    return {
        "front_commitment": front,
        "rear_commitment": rear,
        "candidate": candidate,
        "mode": "hold" if candidate == "unknown" else candidate,
    }
