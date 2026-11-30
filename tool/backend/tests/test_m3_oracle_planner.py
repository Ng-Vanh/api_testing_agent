import pytest
from test_m3_generation import endpoint

from app.contracts import BusinessRule, ConcreteRequest, ExecutionTrace
from app.engine.coverage.targets import targets_for
from app.engine.defects.analyzer import analyze_defects, confirm_replay
from app.engine.validation.business import evaluate_rules
from app.orchestration.planner import choose_next, feedback_route


def trace(body='{"price": 20}'):
    return ExecutionTrace(
        run_id="r",
        case_id="c",
        step_id="s",
        attempt_id="a",
        request=ConcreteRequest(method="POST", url="http://127.0.0.1/items"),
        delivery="response_received",
        response={"status": 201, "body": body},
    )


def rule(**changes):
    return BusinessRule(
        rule_id="total",
        operation_id="createWidget",
        kind="compare",
        source="test policy v1",
        review="approved",
        reviewer="fixture author",
        evidence="controlled policy in this test",
        parameters={
            "left": {"response": "/price"},
            "op": "eq",
            "right": {"multiply": [{"literal": 2}, {"resource": "unit_price"}]},
        },
        **changes,
    )


def test_business_oracle_correct_wrong_missing_and_unapproved():
    approved = rule()

    def evaluate(r, data, resources):
        return evaluate_rules([r], "createWidget", "valid", {}, data, resources)[0]

    assert evaluate(approved, trace(), {"unit_price": 10}).verdict == "PASS"
    assert evaluate(approved, trace(), {"unit_price": 9}).verdict == "FAIL"
    assert evaluate(approved, trace(), {}).verdict == "UNKNOWN"
    assert (
        evaluate(
            approved.model_copy(update={"review": "draft"}), trace(), {"unit_price": 9}
        ).verdict
        == "UNKNOWN"
    )
    assert (
        evaluate(approved, trace().model_copy(update={"error": "timeout"}), {}).verdict == "ERROR"
    )
    with pytest.raises(ValueError):
        BusinessRule(rule_id="x", operation_id="x", kind="compare", source="LLM", review="approved")


def test_sensitive_leak_checked_before_redaction_without_storing_secret():
    r = rule().model_copy(
        update={"kind": "no_sensitive_fields", "parameters": {"fields": ["password"]}}
    )
    result = evaluate_rules(
        [r], "createWidget", "valid", {}, trace('{"user":{"password":"hidden"}}'), {}
    )[0]
    assert result.verdict == "FAIL"
    assert "hidden" not in result.model_dump_json()


def test_planner_is_seeded_and_routes_without_repairing_negative_cases():
    targets = [t for t in targets_for([endpoint()]) if t.selectable]
    first = choose_next(
        targets, [], seed=7, remaining_requests=20, remaining_seconds=10, max_cases=20
    )
    assert first == choose_next(
        targets, [], seed=7, remaining_requests=20, remaining_seconds=10, max_cases=20
    )
    assert first["target"].intent == "valid"
    assert (
        choose_next(targets, [], seed=7, remaining_requests=0, remaining_seconds=10, max_cases=20)[
            "action"
        ]
        == "stop"
    )
    assert feedback_route("invalid", "BLOCKED", 0, repair_available=True) == "new_case"
    assert feedback_route("valid", "BLOCKED", 2, repair_available=True) == "new_case"
    assert feedback_route("valid", "BLOCKED", 0, repair_available=True) == "repair_setup"


def test_defect_deduplication_and_reset_evidence_required_to_confirm():
    failed = evaluate_rules([rule()], "createWidget", "valid", {}, trace(), {"unit_price": 9})
    cases = [
        {
            "case_id": "c",
            "operation_id": "createWidget",
            "assertions": [a.model_dump() for a in failed],
            "attempt_ids": ["a"],
        }
    ]
    defects = analyze_defects(cases + cases, spec_digest="digest", seed=3)
    assert len(defects) == 1 and defects[0]["status"] == "candidate"
    assert (
        confirm_replay(defects[0], defects, initial_snapshot="same", replay_snapshot="same")[
            "status"
        ]
        == "confirmed"
    )
    assert (
        confirm_replay(defects[0], [], initial_snapshot="same", replay_snapshot="same")["status"]
        == "unreproduced"
    )
    assert (
        confirm_replay(defects[0], defects, initial_snapshot="x", replay_snapshot="y")["status"]
        == "candidate"
    )
    assert (
        confirm_replay(
            defects[0], [], initial_snapshot="same", replay_snapshot="same", target_executed=False
        )["status"]
        == "candidate"
    )


def test_seat_state_rule_requires_both_before_and_after_evidence():
    state_rule = rule().model_copy(
        update={
            "parameters": {
                "left": {"resource": "after.seats"},
                "op": "eq",
                "right": {"resource": "before.seats"},
            }
        }
    )

    def verdict(resources):
        return evaluate_rules([state_rule], "createWidget", "valid", {}, trace(), resources)[
            0
        ].verdict

    assert verdict({"before.seats": 5, "after.seats": 5}) == "PASS"
    assert verdict({"before.seats": 5, "after.seats": 4}) == "FAIL"
    assert verdict({"before.seats": 5}) == "UNKNOWN"
