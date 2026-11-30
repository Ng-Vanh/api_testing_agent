from app.config import TargetProfile
from app.contracts import EndpointSpec
from app.engine.coverage.targets import targets_for
from app.engine.coverage.tracker import CoverageTracker
from app.engine.generation.case_generator import generate_case
from app.engine.generation.intent_validator import validate_intent


def endpoint():
    return EndpointSpec(
        operation_id="createWidget",
        method="POST",
        path="/widgets",
        provenance="test-spec",
        responses={"201": {"description": "created"}, "400": {"description": "bad"}},
        request_body={
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["name", "count"],
                        "properties": {
                            "name": {"type": "string", "enum": ["small", "large"]},
                            "count": {"type": "integer", "minimum": 1, "maximum": 4},
                        },
                    }
                }
            },
        },
    )


def profile():
    return TargetProfile(
        base_url="http://127.0.0.1:5000",
        allowed_origins=["http://127.0.0.1:5000"],
        allowed_ips=["127.0.0.1"],
        allow_writes=True,
    )


def test_missing_field_only_removes_target_and_validates_negative_intent():
    e = endpoint()
    target = next(
        t
        for t in targets_for([e])
        if t.selector == {"location": "body", "field": "count", "mutation": "missing"}
    )
    case = generate_case(target, e, profile(), seed=11)
    template = case["plan"].steps[0].request_template
    assert template["body"] == {"name": "small"}
    assert validate_intent(target, e, template)["valid"]
    template["body"].pop("name")
    assert not validate_intent(target, e, template)["valid"]


def test_boundary_and_invalid_enum_have_separate_targets():
    e = endpoint()
    targets = targets_for([e])
    boundary = next(t for t in targets if t.selector.get("mutation") == "maximum")
    case = generate_case(boundary, e, profile(), seed=0)
    assert case["plan"].steps[0].request_template["body"]["count"] == 4
    assert boundary.intent == "boundary"
    invalid = next(t for t in targets if t.selector.get("mutation") == "enum")
    assert validate_intent(
        invalid, e, generate_case(invalid, e, profile(), seed=0)["plan"].steps[0].request_template
    )["valid"]


def test_coverage_requires_execution_and_trusted_assertion_and_deduplicates():
    targets = targets_for([endpoint()])
    target = next(t for t in targets if t.dimension == "intent" and t.intent == "valid")
    tracker = CoverageTracker(targets)
    evidence = {
        "case_id": "c1",
        "target_id": target.target_id,
        "operation_id": target.operation_id,
        "intent_valid": True,
        "verdict": "BLOCKED",
        "attempt_ids": [],
        "trusted_assertions": [],
    }
    tracker.record(evidence)
    assert tracker.snapshot()["executed"] == []
    evidence.update(verdict="UNKNOWN", attempt_ids=["a1"])
    tracker.record(evidence)
    assert target.target_id in tracker.snapshot()["executed"]
    assert target.target_id not in tracker.snapshot()["verified"]
    evidence.update(verdict="FAIL", trusted_assertions=["a1.status"])
    tracker.record(evidence)
    tracker.record(evidence)
    snapshot = tracker.snapshot()
    assert snapshot["verified"].count(target.target_id) == 1
    assert snapshot["evidence"][target.target_id][-1]["case_id"] == "c1"
    assert snapshot["evidence"][target.target_id][0]["verdict"] == "BLOCKED"


def test_openapi_example_is_not_a_real_database_id():
    import pytest

    from app.engine.generation.case_generator import example_value

    with pytest.raises(ValueError, match="Real fixture"):
        example_value({"type": "string", "example": "a10000000000000000000001"}, "flightID")


def test_every_supported_mutation_preserves_its_schema_intent():
    e = endpoint()
    for target in targets_for([e]):
        if not target.selectable:
            continue
        generated = generate_case(target, e, profile(), seed=0)
        assert validate_intent(target, e, generated["plan"].steps[0].request_template)["valid"], (
            target
        )


def test_setup_pass_does_not_verify_a_rejected_positive_action():
    from app.contracts import ExecutionPlan, PlanStep
    from app.engine.coverage.matcher import match_case

    e = endpoint()
    targets = targets_for([e])
    target = next(t for t in targets if t.selectable and t.intent == "valid")
    tracker = CoverageTracker(targets)
    plan = ExecutionPlan(
        case_id="c",
        steps=[
            PlanStep(step_id="setup", role="setup", operation_id="setup"),
            PlanStep(step_id="action", role="action", operation_id=e.operation_id),
        ],
    )
    case = {
        "case_id": "c",
        "target_id": target.target_id,
        "operation_id": e.operation_id,
        "verdict": "UNKNOWN",
        "attempt_ids": ["a", "b"],
        "intent_valid": True,
        "assertions": [
            {"assertion_id": "a.status", "verdict": "PASS", "oracle": {"basis": "contract"}}
        ],
        "traces": [
            {
                "attempt_id": "a",
                "step_id": "c:setup",
                "delivery": "response_received",
                "response": {"status": 200},
                "request": {},
            },
            {
                "attempt_id": "b",
                "step_id": "c:action",
                "delivery": "response_received",
                "response": {"status": 400},
                "request": {"body": {}},
            },
        ],
    }
    match_case(tracker, case, plan, [e])
    assert target.target_id in tracker.snapshot()["executed"]
    assert target.target_id not in tracker.snapshot()["verified"]
