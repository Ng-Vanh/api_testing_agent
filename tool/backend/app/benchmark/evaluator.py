from collections import Counter

from .catalog import approved
from .matcher import engine_prediction, match_obligation, operation_request, reference_verdict


def ratio(numerator, denominator):
    return {
        "value": numerator / denominator if denominator else None,
        "numerator": numerator,
        "denominator": denominator,
    }


def aligned_intent(case, item):
    if case.get("intent") == item.get("category") == "valid":
        return True
    if case.get("intent") != item.get("category"):
        return False
    selector = ((case.get("plan") or {}).get("intent_target") or {}).get("selector", {})
    predicate_kind = {"missing": "field_absent", "enum": "value_outside_enum"}.get(
        selector.get("mutation")
    )
    return bool(predicate_kind) and any(
        p["kind"] == predicate_kind
        and selector.get("field") == p.get("field")
        and selector.get("location") == p.get("location")
        for p in item["coverage_target"]["request_predicates"]
    )


def evaluate(report, obligations, *, endpoints, observations=None, faults=()):
    observations = observations or {}
    if isinstance(faults, dict):
        faults = faults.get("faults", [])
    definitions = {e.operation_id: e for e in endpoints}
    eligible = [
        o for o in obligations if approved(o.get("oracle", {})) and o.get("readiness") == "ready"
    ]
    matches, unmatched, covered, labelled, correct, abstentions = [], [], set(), 0, 0, 0
    case_hits = set()
    validity_labelled, validity_correct = 0, 0
    graded_decisions = set()
    for case in report.get("cases", []):
        if case.get("stage") != "completed":
            continue
        facts = observations.get(case["case_id"], {})
        found = []
        intent_hit, intent_invalid = False, False
        for item in eligible:
            aligned = aligned_intent(case, item)
            trace, reason = match_obligation(case, item, definitions, facts)
            if trace is None:
                if (
                    reason == "Request does not satisfy semantic target"
                    and aligned
                    and any(
                        operation_request(t, item["_operation"]) is not None
                        for t in case.get("traces", [])
                    )
                ):
                    intent_invalid = True
                continue
            intent_hit = intent_hit or aligned
            reference, reason = reference_verdict(
                trace, item, definitions.get(item["operation_id"]), facts
            )
            if reference == "UNKNOWN":
                unmatched.append(
                    {"case_id": case["case_id"], "obligation_id": item["id"], "reason": reason}
                )
                continue
            found.append(
                {
                    "case_id": case["case_id"],
                    "obligation_id": item["id"],
                    "attempt_id": trace["attempt_id"],
                    "reference_verdict": reference,
                    "engine_verdict": engine_prediction(case, trace, item, facts),
                    "case_verdict": case.get("verdict"),
                    "reason": reason,
                }
            )
            covered.add(item["id"])
        if found:
            matches.extend(found)
            case_hits.add(case["case_id"])
            for matched in found:
                key = (matched["attempt_id"], matched["obligation_id"])
                if key not in graded_decisions:
                    graded_decisions.add(key)
                    labelled += 1
                    correct += matched["engine_verdict"] == matched["reference_verdict"]
                    abstentions += matched["engine_verdict"] not in ("PASS", "FAIL")
        else:
            unmatched.append(
                {
                    "case_id": case["case_id"],
                    "reason": "No approved semantic obligation with sufficient evidence",
                }
            )
        if intent_hit or intent_invalid:
            validity_labelled += 1
            validity_correct += intent_hit
    operations = {o["operation_id"] for o in eligible}
    hit_operations = {o["operation_id"] for o in eligible if o["id"] in covered}
    active_faults = [
        f
        for f in faults
        if f.get("verified_present")
        and f.get("review") == "approved"
        and f.get("approved_by")
        and f.get("verification_evidence")
    ]
    detected = set()
    for fault in active_faults:
        for evidence in fault.get("evidence", []):
            case = next(
                (c for c in report.get("cases", []) if c["case_id"] == evidence["case_id"]), {}
            )
            if any(
                a.get("verdict") == "FAIL"
                and a["assertion_id"].partition(".")[2] == evidence["check"]
                for a in case.get("assertions", [])
            ):
                detected.add(fault["id"])
    return {
        "version": "1",
        "run_id": report["run"]["run_id"],
        "official_ground_truth_available": bool(eligible),
        "catalog": {
            "total": len(obligations),
            "approved_ready": len(eligible),
            "excluded": len(obligations) - len(eligible),
            "exclusion_reasons": dict(
                Counter(
                    "not_approved"
                    if not approved(o.get("oracle", {}))
                    else o.get("readiness", "unknown")
                    for o in obligations
                    if o not in eligible
                )
            ),
        },
        "metrics": {
            "API Endpoint Coverage": ratio(len(hit_operations), len(operations)),
            "Test Case Validity": ratio(validity_correct, validity_labelled),
            "Response Validation Accuracy": ratio(correct, labelled),
            "Defect Detection Rate": ratio(len(detected), len(active_faults)),
            "Testing Time": {
                "value": report["duration_seconds"],
                "unit": "seconds",
                "source": "run.duration_seconds",
            },
        },
        "obligation_coverage": ratio(len(covered), len(eligible)),
        "covered_obligation_ids": sorted(covered),
        "uncovered_obligation_ids": sorted({o["id"] for o in eligible} - covered),
        "matches": matches,
        "unscorable": unmatched,
        "abstentions": abstentions,
        "detected_fault_ids": sorted(detected),
        "validity_scope": "Scorable generated intents aligned to approved obligations; proven mismatches count invalid, unaligned or insufficient evidence remains unscorable",
        "accuracy_scope": "Distinct (attempt_id, obligation_id) decisions in the matching oracle scope; abstentions remain in denominator",
    }
