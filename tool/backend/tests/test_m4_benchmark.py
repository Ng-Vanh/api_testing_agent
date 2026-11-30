import copy

from app.benchmark.evaluator import evaluate
from app.contracts import EndpointSpec

ENDPOINTS = [
    EndpointSpec(
        operation_id="add",
        method="POST",
        path="/items",
        provenance="fixture",
        responses={"201": {"description": "created"}},
        request_body={
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["count"],
                        "properties": {"count": {"type": "integer"}},
                    }
                }
            },
        },
    )
]


def obligation(review="approved"):
    return {
        "id": "add.valid",
        "operation_id": "add",
        "category": "valid",
        "subcategory": "happy_path",
        "_operation": {"operationId": "add", "method": "POST", "path": "/items"},
        "coverage_target": {
            "request_predicates": [{"kind": "valid_request", "scope": "operation_schema"}],
            "preconditions": [],
            "evidence_required": ["request", "response", "oracle_result"],
        },
        "expected": {"status": [201], "assertions": []},
        "readiness": "ready",
        "oracle": {
            "review": review,
            "approved_by": "independent fixture reviewer",
            "approved_at": "2026-11-30T00:00:00Z",
            "verification_evidence": ["controlled fixture policy"],
        },
    }


def report(verdict="PASS", status=201):
    trace = {
        "attempt_id": "a",
        "case_id": "c",
        "step_id": "s",
        "delivery": "response_received",
        "request": {
            "method": "POST",
            "url": "http://127.0.0.1/items",
            "body": {"count": 1},
            "query": {},
            "headers": {},
        },
        "response": {
            "status": status,
            "headers": {"content-type": "application/json"},
            "body": "{}",
        },
    }
    return {
        "run": {"run_id": "r", "mode": "schema-only"},
        "duration_seconds": 1.5,
        "cases": [
            {
                "case_id": "c",
                "operation_id": "add",
                "intent": "valid",
                "stage": "completed",
                "verdict": verdict,
                "traces": [trace],
                "assertions": [
                    {
                        "assertion_id": "a.status",
                        "verdict": verdict,
                        "expected": [201],
                        "oracle": {"basis": "contract"},
                    }
                ],
            }
        ],
        "traces": [trace],
        "defects": [],
    }


def test_draft_labels_do_not_create_formal_accuracy_or_coverage():
    result = evaluate(report(), [obligation("draft")], endpoints=ENDPOINTS)
    assert result["metrics"]["API Endpoint Coverage"]["value"] is None
    assert result["metrics"]["Response Validation Accuracy"]["value"] is None
    assert result["catalog"]["excluded"] == 1


def test_coverage_deduplicates_and_accuracy_counts_abstention():
    data = report(verdict="UNKNOWN")
    duplicate = copy.deepcopy(data["cases"][0])
    duplicate["case_id"] = "c2"
    duplicate["traces"][0].update(attempt_id="b", case_id="c2")
    duplicate["assertions"][0]["assertion_id"] = "b.status"
    data["cases"].append(duplicate)
    result = evaluate(data, [obligation()], endpoints=ENDPOINTS)
    assert result["metrics"]["API Endpoint Coverage"] == {
        "value": 1.0,
        "numerator": 1,
        "denominator": 1,
    }
    assert result["metrics"]["Response Validation Accuracy"]["denominator"] == 2
    assert result["metrics"]["Response Validation Accuracy"]["value"] == 0
    assert result["abstentions"] == 2


def test_wrong_status_is_reference_failure_not_invalid_testcase():
    result = evaluate(report(verdict="FAIL", status=500), [obligation()], endpoints=ENDPOINTS)
    assert result["metrics"]["Response Validation Accuracy"]["value"] == 1
    assert result["matches"][0]["reference_verdict"] == "FAIL"


def test_response_accuracy_uses_matching_oracle_scope_not_whole_case_verdict():
    data = report()
    data["cases"][0]["verdict"] = "UNKNOWN"
    data["cases"][0]["assertions"].append(
        {
            "assertion_id": "a.rule.unreviewed_price",
            "verdict": "UNKNOWN",
            "oracle": {"basis": "business_rule", "approved": False},
        }
    )
    assert (
        evaluate(data, [obligation()], endpoints=ENDPOINTS)["metrics"][
            "Response Validation Accuracy"
        ]["value"]
        == 1
    )


def test_invalid_positive_request_reduces_validity_without_inventing_response_labels():
    data = report()
    data["cases"][0]["traces"][0]["request"]["body"]["count"] = "wrong-type"
    result = evaluate(data, [obligation()], endpoints=ENDPOINTS)
    assert result["metrics"]["Test Case Validity"] == {"value": 0, "numerator": 0, "denominator": 1}
    assert result["metrics"]["Response Validation Accuracy"]["value"] is None


def test_matching_another_intent_does_not_rescue_invalid_generated_test():
    data = report()
    case = data["cases"][0]
    case["intent"] = "invalid"
    case["plan"] = {
        "intent_target": {"selector": {"mutation": "missing", "location": "body", "field": "count"}}
    }
    missing = obligation()
    missing.update(id="add.missing_count", category="invalid")
    missing["coverage_target"]["request_predicates"] = [
        {"kind": "field_absent", "location": "body", "field": "count"},
        {"kind": "otherwise_valid"},
    ]
    result = evaluate(data, [obligation(), missing], endpoints=ENDPOINTS)
    # The sent body is valid but it failed to omit the field as intended.
    assert result["metrics"]["Test Case Validity"] == {"value": 0, "numerator": 0, "denominator": 1}
    assert "add.valid" in result["covered_obligation_ids"]


def test_missing_state_evidence_is_unscorable_not_a_false_hit():
    item = obligation()
    item["coverage_target"]["evidence_required"].extend(["state_before", "state_after"])
    result = evaluate(report(), [item], endpoints=ENDPOINTS)
    assert result["matches"] == []
    assert result["metrics"]["API Endpoint Coverage"]["value"] == 0


def test_known_fault_requires_exact_failed_check_evidence():
    data = report(verdict="FAIL", status=500)
    data["cases"][0]["assertions"] = [{"assertion_id": "a.other", "verdict": "FAIL"}]
    faults = [
        {
            "id": "f1",
            "verified_present": True,
            "review": "approved",
            "approved_by": "reviewer",
            "verification_evidence": ["fixture"],
            "evidence": [{"case_id": "c", "check": "rule.expected"}],
        }
    ]
    result = evaluate(data, [obligation()], endpoints=ENDPOINTS, faults=faults)
    assert result["metrics"]["Defect Detection Rate"]["value"] == 0
    data["cases"][0]["assertions"].append({"assertion_id": "a.rule.expected", "verdict": "FAIL"})
    assert (
        evaluate(data, [obligation()], endpoints=ENDPOINTS, faults=faults)["metrics"][
            "Defect Detection Rate"
        ]["value"]
        == 1
    )
