"""Durable multi-request execution. A prepared attempt without a step outcome is never resent."""

import json
import time
from collections.abc import Callable

from app.contracts import ExecutionPlan, ValidationResult, case_verdict
from app.engine.execution.http_executor import execute, public_trace
from app.engine.execution.resource_registry import ResourceRegistry
from app.engine.generation.case_generator import baseline
from app.engine.generation.data_generator import request_for
from app.engine.generation.intent_validator import validate_intent
from app.engine.validation import validate_response
from app.engine.validation.business import evaluate_rules


def execute_scenario(
    plan: ExecutionPlan,
    endpoints,
    profile,
    store,
    run_id: str,
    *,
    cancelled: Callable[[], bool] = lambda: False,
    scope_steps: bool = False,
    observer=None,
):
    registry = ResourceRegistry(profile.fixtures)
    definitions = {e.operation_id: e for e in endpoints}
    outcomes, traces, assertions, reasons = [], [], [], []
    setup_ok, halted, was_cancelled = True, False, False
    started = time.monotonic()
    prior = {row["step_id"]: row for row in store.records(run_id, "step") if row.get("completed")}
    attempts = store.records(run_id, "attempt")
    if not profile.allow_writes and any(
        definitions.get(s.operation_id)
        and definitions[s.operation_id].method not in ("GET", "HEAD", "OPTIONS")
        for s in plan.steps
    ):
        return {
            "verdict": "BLOCKED",
            "traces": [],
            "assertions": [],
            "step_results": [],
            "resources": registry.values,
            "reasons": ["Target profile does not allow writes"],
            "cancelled": False,
        }
    for step in plan.steps:
        journal_id = f"{plan.case_id}:{step.step_id}" if scope_steps else step.step_id
        if journal_id in prior:
            outcome = prior[journal_id]
            registry.values.update(outcome["captured"])
        else:
            # HTTP result alone does not prove that captures/assertions were committed.
            pending = [a for a in attempts if a.get("step_id") == journal_id]
            if pending:
                reasons.append(
                    f"{step.step_id}: delivery_unknown or incomplete step outcome; no automatic resend"
                )
                uncertain = {
                    **pending[-1],
                    "delivery": "delivery_unknown",
                    "error": "WorkerInterrupted",
                }
                return {
                    "verdict": "ERROR",
                    "traces": traces + [uncertain],
                    "assertions": assertions,
                    "step_results": outcomes,
                    "resources": registry.values,
                    "reasons": reasons,
                    "cancelled": False,
                }
            if cancelled():
                was_cancelled = True
                reasons.append("Cancelled between steps; remaining requests were not sent")
                break
            outcome = {
                "step_id": journal_id,
                "case_id": plan.case_id,
                "role": step.role,
                "completed": True,
                "verdict": "SKIPPED",
                "assertions": [],
                "traces": [],
                "captured": {},
                "reason": "",
            }
            if halted and step.role != "cleanup":
                outcome["reason"] = "Dependency failed or setup was blocked"
            else:
                try:
                    endpoint = definitions.get(step.operation_id)
                    if endpoint is None:
                        raise ValueError("Operation not found in spec")
                    for guard in plan.guards:
                        if guard.get("before_step") != step.step_id or plan.intent not in guard.get(
                            "intents", ["valid"]
                        ):
                            continue
                        left, right = registry.resolve(guard["left"]), guard["right"]
                        if guard.get("op") not in ("ge", "eq", "lt"):
                            raise ValueError("Unsupported state guard")
                        matched = (
                            left >= right
                            if guard["op"] == "ge"
                            else left < right
                            if guard["op"] == "lt"
                            else left == right
                        )
                        if not matched:
                            raise ValueError(
                                "Configured intent-specific state guard is not satisfied"
                            )
                    remaining = profile.time_budget_seconds - (time.monotonic() - started)
                    used = len({a["attempt_id"] for a in store.records(run_id, "attempt")})
                    if used >= profile.request_budget - 1 or remaining <= 0:
                        raise ValueError("Request/time budget exhausted")
                    request = request_for(step, endpoint, profile, registry)
                    if (
                        plan.intent_target
                        and step.role == "action"
                        and step.operation_id == plan.intent_target.operation_id
                    ):
                        materialized = registry.render(step.request_template)
                        intent = validate_intent(
                            plan.intent_target,
                            endpoint,
                            materialized,
                            reference=baseline(endpoint, profile),
                        )
                        if not intent["valid"]:
                            raise ValueError(intent["reason"])
                    limited = profile.model_copy(
                        update={"timeout_seconds": min(profile.timeout_seconds, remaining)}
                    )
                    observe = (
                        observer
                        and step.role == "action"
                        and (
                            not plan.intent_target
                            or endpoint.operation_id == plan.intent_target.operation_id
                        )
                    )
                    observation = {
                        "run_id": run_id,
                        "case_id": plan.case_id,
                        "step_id": journal_id,
                        "operation_id": endpoint.operation_id,
                        "request": request.model_dump(mode="json"),
                    }
                    if observe:
                        from app.storage import redact

                        observer("before", redact(observation))
                    trace = execute(
                        request,
                        limited,
                        run_id=run_id,
                        case_id=plan.case_id,
                        step_id=journal_id,
                        store=store,
                    )
                    view = public_trace(trace)
                    if observe:
                        observer(
                            "after", {**observation, "request": view["request"], "trace": view}
                        )
                    outcome["traces"] = [view]
                    checked = endpoint.model_copy(
                        update={
                            "contract_gaps": profile.contract_gaps.get(
                                endpoint.operation_id, endpoint.contract_gaps
                            )
                        }
                    )
                    results = validate_response(checked, trace)
                    # A scenario declares its intended status explicitly; this supersedes only
                    # the positive-smoke assumption, not schema/content-type assertions.
                    status_rules = [a for a in step.assertions if a.kind == "status"]
                    if status_rules and trace.response:
                        results = [
                            r for r in results if not r.assertion_id.endswith(".positive_intent")
                        ]
                    for rule in status_rules:
                        trusted = rule.oracle and rule.oracle.trusted and rule.expected is not None
                        passed = trace.response and trace.response["status"] in rule.expected
                        verdict = (
                            "ERROR"
                            if trace.error or not trace.response
                            else ("PASS" if passed else "FAIL")
                            if trusted
                            else "UNKNOWN"
                        )
                        results.append(
                            ValidationResult(
                                assertion_id=f"{trace.attempt_id}.{rule.assertion_id}",
                                verdict=verdict,
                                expected=rule.expected,
                                actual=trace.response["status"] if trace.response else None,
                                oracle=rule.oracle,
                                reason="No reliable HTTP response"
                                if verdict == "ERROR"
                                else ""
                                if trusted
                                else "Status oracle is not approved",
                            )
                        )
                    if (
                        not status_rules
                        and trace.response
                        and not 200 <= trace.response["status"] < 300
                    ):
                        results.append(
                            ValidationResult(
                                assertion_id=f"{trace.attempt_id}.setup_status",
                                verdict="UNKNOWN",
                                actual=trace.response["status"],
                                reason="Expected success for setup/action",
                            )
                        )
                    verdict = case_verdict(setup_ok=True, assertions=results)
                    outcome.update(
                        verdict=verdict, assertions=[r.model_dump(mode="json") for r in results]
                    )
                    success = (
                        trace.response
                        and not trace.error
                        and (
                            trace.response["status"] in status_rules[0].expected
                            if status_rules
                            else 200 <= trace.response["status"] < 300
                        )
                    )
                    captures = {}
                    if success and step.capture:
                        captures = registry.capture(
                            step.step_id, step.capture, json.loads(trace.response["body"])
                        )
                    business = evaluate_rules(
                        profile.business_rules,
                        endpoint.operation_id,
                        plan.intent,
                        plan.intent_target.selector if plan.intent_target else {},
                        trace,
                        registry.values,
                    )
                    if plan.intent_target:
                        applicable_ids = {
                            r.rule_id
                            for r in profile.business_rules
                            if r.intent == plan.intent
                            and (
                                not r.mutation
                                or r.mutation == plan.intent_target.selector.get("mutation")
                            )
                        }
                        for result in business:
                            if result.assertion_id.split(".rule.")[-1] in applicable_ids:
                                result.target_id = plan.intent_target.target_id
                    results.extend(business)
                    if (
                        plan.intent_target
                        and plan.intent == "invalid"
                        and step.operation_id == plan.intent_target.operation_id
                        and not any(
                            r.oracle
                            and r.oracle.trusted
                            and r.target_id == plan.intent_target.target_id
                            for r in business
                        )
                    ):
                        results.append(
                            ValidationResult(
                                assertion_id=f"{trace.attempt_id}.negative_oracle",
                                verdict="UNKNOWN",
                                reason="Invalid request reached backend; rejection conditions need an approved oracle",
                            )
                        )
                    if any(
                        r.kind == "status"
                        and r.operation_id == endpoint.operation_id
                        and (not r.intent or r.intent == plan.intent)
                        and (
                            not r.mutation
                            or (
                                plan.intent_target
                                and r.mutation == plan.intent_target.selector.get("mutation")
                            )
                        )
                        for r in profile.business_rules
                    ):
                        results = [
                            r for r in results if not r.assertion_id.endswith(".positive_intent")
                        ]
                    # State comparisons are recorded as observations until a trusted rule is supplied.
                    for rule in (a for a in step.assertions if a.kind == "state"):
                        left = registry.resolve(rule.parameters["left"])
                        right = registry.resolve(rule.parameters["right"])
                        trusted = rule.oracle and rule.oracle.trusted
                        results.append(
                            ValidationResult(
                                assertion_id=f"{trace.attempt_id}.{rule.assertion_id}",
                                verdict=("PASS" if left == right else "FAIL")
                                if trusted
                                else "UNKNOWN",
                                expected=rule.expected,
                                actual={"left": left, "right": right, "matched": left == right},
                                oracle=rule.oracle,
                                reason="" if trusted else "Business rule awaits review",
                            )
                        )
                    verdict = case_verdict(setup_ok=True, assertions=results)
                    outcome.update(
                        verdict=verdict,
                        traces=[view],
                        captured=captures,
                        assertions=[r.model_dump(mode="json") for r in results],
                        blocking=not success or verdict in ("FAIL", "ERROR", "BLOCKED"),
                    )
                    for result in results:
                        result.operation_id = endpoint.operation_id
                        store.append(
                            run_id, "assertion", result.assertion_id, result.model_dump(mode="json")
                        )
                except (ValueError, KeyError, TypeError) as exc:
                    verdict = "BLOCKED"
                    if outcome["traces"]:
                        verdict = (
                            outcome["verdict"]
                            if outcome["verdict"] in ("FAIL", "ERROR")
                            else "ERROR"
                        )
                    outcome.update(verdict=verdict, reason=str(exc), blocking=True)
            store.append(run_id, "step", journal_id + ".outcome", outcome)
        outcomes.append(outcome)
        traces.extend(outcome["traces"])
        if step.role == "cleanup":
            if outcome["verdict"] not in ("PASS", "UNKNOWN"):
                reasons.append(f"Cleanup {step.step_id}: {outcome['verdict']} {outcome['reason']}")
        else:
            assertions.extend(outcome["assertions"])
            if outcome.get("blocking"):
                halted = True
                if step.role == "setup":
                    setup_ok = False
                if outcome["reason"]:
                    reasons.append(f"{step.step_id}: {outcome['reason']}")
    verdict = (
        "SKIPPED"
        if was_cancelled
        else case_verdict(
            setup_ok=setup_ok, assertions=[ValidationResult.model_validate(a) for a in assertions]
        )
    )
    if not was_cancelled and any(
        o["verdict"] == "BLOCKED" and o["role"] != "cleanup" for o in outcomes
    ):
        verdict = "BLOCKED"
    elif (
        not was_cancelled
        and setup_ok
        and any(o["verdict"] == "ERROR" and o["role"] != "cleanup" for o in outcomes)
    ):
        verdict = "ERROR"
    return {
        "verdict": verdict,
        "traces": traces,
        "assertions": assertions,
        "step_results": outcomes,
        "resources": registry.values,
        "reasons": reasons,
        "cancelled": was_cancelled,
    }
