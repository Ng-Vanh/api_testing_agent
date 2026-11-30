"""Single deterministic planner. LLM assistance is a later, optional strategy."""

import hashlib


def choose_next(
    targets, cases, *, seed, remaining_requests, remaining_seconds, max_cases, readiness=None
):
    if remaining_requests <= 0 or remaining_seconds <= 0 or len(cases) >= max_cases:
        return {"action": "stop", "reason": "request/time/case budget reached"}
    seen = {case["target_id"] for case in cases}
    candidates = [t for t in targets if t.selectable and t.target_id not in seen]
    if not candidates:
        return {"action": "stop", "reason": "all selectable targets attempted"}
    ranks = {"valid": 0, "stateful": 1, "invalid": 2, "boundary": 3}
    readiness = readiness or {}
    candidates.sort(
        key=lambda t: (
            not readiness.get(t.target_id, True),
            ranks[t.intent],
            hashlib.sha256(f"{seed}:{t.target_id}".encode()).hexdigest(),
        )
    )
    return {
        "action": "new_case",
        "target": candidates[0],
        "reason": "unattempted target; fixture/dependency readiness, valid/setup first, seeded tie-break",
    }


def feedback_route(intent, verdict, repairs, *, repair_available=False, data_problem=False):
    if intent == "invalid" or repairs >= 2 or not repair_available:
        return "new_case"
    if verdict == "BLOCKED":
        return "repair_data" if data_problem else "repair_setup"
    return "new_case"
