"""Map observed requests to public targets. A self-labelled case is insufficient evidence."""

from urllib.parse import unquote, urlsplit


def match_case(tracker, case, plan, endpoints):
    target = tracker.targets[case["target_id"]]
    base = {
        k: case[k]
        for k in ("case_id", "target_id", "operation_id", "verdict", "attempt_ids", "intent_valid")
    }
    primary_steps = (
        {
            s.step_id
            for s in plan.steps
            if s.role == "action" and s.operation_id == target.operation_id
        }
        if plan
        else set()
    )
    primary_traces = [
        t for t in case.get("traces", []) if t["step_id"].split(":")[-1] in primary_steps
    ]
    if target.dimension == "sequence":
        primary_traces = case.get("traces", [])
    state_ids = (
        {
            a.assertion_id
            for s in plan.steps
            for a in s.assertions
            if a.kind in ("state", "business_rule")
        }
        if plan
        else set()
    )
    trusted, behavior = [], []
    for assertion in case.get("assertions", []):
        if assertion["verdict"] not in ("PASS", "FAIL") or not assertion.get("oracle"):
            continue
        related = next(
            (
                t
                for t in primary_traces
                if assertion["assertion_id"].startswith(t["attempt_id"] + ".")
            ),
            None,
        )
        if related and related.get("response") and 200 <= related["response"]["status"] < 300:
            trusted.append(assertion["assertion_id"])
        if (
            related
            and assertion["oracle"]["basis"] == "business_rule"
            and (target.dimension == "sequence" or assertion.get("target_id") == target.target_id)
        ):
            if (
                target.dimension != "sequence"
                or any(assertion["assertion_id"].endswith("." + rule_id) for rule_id in state_ids)
                or ".rule." in assertion["assertion_id"]
                and any(
                    s.role == "observation" and related["step_id"].split(":")[-1] == s.step_id
                    for s in plan.steps
                )
            ):
                behavior.append(assertion["assertion_id"])
    tracker.record(
        {
            **base,
            "attempt_ids": [t["attempt_id"] for t in primary_traces],
            "trusted_assertions": behavior if target.intent in ("invalid", "stateful") else trusted,
        }
    )
    for operation_target in tracker.targets.values():
        if (
            operation_target.operation_id == target.operation_id
            and operation_target.dimension == "operation"
        ):
            tracker.record(
                {
                    **base,
                    "target_id": operation_target.target_id,
                    "attempt_ids": [],
                    "trusted_assertions": [],
                }
            )
    if not plan or not case["intent_valid"]:
        return
    definitions = {e.operation_id: e for e in endpoints}
    for trace in case.get("traces", []):
        if trace["delivery"] != "response_received" or trace.get("error"):
            continue
        step = next((s for s in plan.steps if trace["step_id"].endswith(s.step_id)), None)
        if not step or step.role == "cleanup":
            continue
        op = step.operation_id
        request, response = trace["request"], trace["response"]
        related = [
            a
            for a in case.get("assertions", [])
            if a["assertion_id"].startswith(trace["attempt_id"] + ".")
            and a["verdict"] in ("PASS", "FAIL")
        ]
        for candidate in tracker.targets.values():
            if candidate.operation_id != op or candidate.dimension not in (
                "operation",
                "parameter",
                "status",
            ):
                continue
            selector = candidate.selector
            matched = candidate.dimension == "operation"
            if candidate.dimension == "status":
                status = str(response["status"])
                expected = selector["status"]
                matched = expected in (status, status[0] + "XX") or (
                    expected == "default"
                    and status not in definitions[op].responses
                    and status[0] + "XX" not in definitions[op].responses
                )
            elif candidate.dimension == "parameter":
                location, field = selector["location"], selector["field"]
                if location == "path":
                    matched = bool(unquote(urlsplit(request["url"]).path))
                else:
                    section = request.get(
                        {"header": "headers", "query": "query", "body": "body"}.get(location), {}
                    )
                    matched = isinstance(section, dict) and field in section
            if matched:
                tracker.record(
                    {
                        **base,
                        "target_id": candidate.target_id,
                        "operation_id": op,
                        "verdict": "UNKNOWN" if case["verdict"] == "BLOCKED" else case["verdict"],
                        "attempt_ids": [trace["attempt_id"]],
                        "trusted_assertions": [a["assertion_id"] for a in related],
                    }
                )
