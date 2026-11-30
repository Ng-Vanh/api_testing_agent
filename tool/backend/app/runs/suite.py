"""Adaptive schema-only loop shared by CLI, worker and UI; durable records are authoritative."""

import hashlib
from datetime import UTC, datetime
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from app.contracts import ExecutionPlan, RunReport
from app.engine.coverage.matcher import match_case
from app.engine.coverage.targets import targets_for
from app.engine.coverage.tracker import CoverageTracker
from app.engine.defects.analyzer import analyze_defects, confirm_replay, oracle_executed
from app.engine.execution.scenario_executor import execute_scenario
from app.engine.generation.case_generator import baseline, generate_case
from app.engine.generation.intent_validator import validate_intent
from app.engine.preflight import check
from app.engine.reporting import write_report
from app.engine.reporting.metrics import runtime_metrics
from app.engine.spec import analyze
from app.orchestration.assistance import Assistance
from app.orchestration.planner import choose_next, feedback_route
from app.storage import Store


def latest_cases(store, run_id):
    cases = {}
    for row in store.records(run_id, "case"):
        if row.get("stage") not in ("generated", "completed"):
            continue
        cases[row["case_id"]] = row
    return list(cases.values())


class SuiteState(TypedDict, total=False):
    run_id: str
    stop_reason: str
    selected: str
    report: dict
    proposal_template: dict | None


def run_suite(
    spec_path,
    profile,
    options,
    directory,
    run_id,
    *,
    scenarios=(),
    cancelled=lambda: False,
    replay=None,
    model_client=None,
    model_config=None,
    observer=None,
):
    store = Store(directory)
    manifest = store.finish_run(run_id, "running")
    endpoints = analyze(spec_path)
    selected = options.get("operations") or [e.operation_id for e in endpoints]
    selected = set(selected) | {s.operation_id for _, p in scenarios for s in p.steps}
    definitions = {e.operation_id: e for e in endpoints}
    targets = targets_for([e for e in endpoints if e.operation_id in selected], scenarios)
    by_id = {t.target_id: t for t in targets}
    scenario_map = dict(scenarios)
    seed = manifest.seed
    assistance = Assistance(store, run_id, options, client=model_client, model_config=model_config)
    readiness = {}
    for target in targets:
        if not target.selectable:
            continue
        try:
            if target.dimension == "sequence":
                ready = all(
                    profile.allow_writes
                    or definitions[s.operation_id].method in ("GET", "HEAD", "OPTIONS")
                    for s in scenario_map[target.selector["scenario_id"]].steps
                )
            else:
                generate_case(target, definitions[target.operation_id], profile, seed=seed)
                ready = profile.allow_writes or definitions[target.operation_id].method in (
                    "GET",
                    "HEAD",
                    "OPTIONS",
                )
            readiness[target.target_id] = ready
        except (ValueError, KeyError, TypeError, StopIteration):
            readiness[target.target_id] = False

    def elapsed():
        return (datetime.now(UTC) - manifest.started_at).total_seconds()

    def decision(event):
        key = str(len(store.records(run_id, "decision")))
        store.append(run_id, "decision", key, {"index": int(key), "seed": seed, **event})

    def preflight(state):
        previous = store.records(run_id, "environment")
        saved = next((r for r in previous if r.get("kind") == "preflight"), None)
        if cancelled():
            return {"stop_reason": "Cancelled before execution"}
        if saved:
            return {} if saved["ready"] else {"stop_reason": "Preflight blocked"}
        remaining = profile.time_budget_seconds - elapsed()
        if remaining <= 0:
            return {"stop_reason": "Run time budget exhausted"}
        result = check(
            profile.model_copy(update={"timeout_seconds": min(profile.timeout_seconds, remaining)})
        ).model_dump(mode="json")
        store.append(run_id, "environment", "preflight", {"kind": "preflight", **result})
        return (
            {}
            if result["ready"]
            else {"stop_reason": "Preflight blocked: " + "; ".join(result["issues"])}
        )

    def planner(state):
        if state.get("stop_reason"):
            return {"selected": ""}
        if cancelled():
            return {"stop_reason": "Cancelled between cases", "selected": ""}
        cases = latest_cases(store, run_id)
        used = len({a["attempt_id"] for a in store.records(run_id, "attempt")})
        if (
            used >= profile.request_budget - 1
            or elapsed() >= profile.time_budget_seconds
            or len([c for c in cases if c["stage"] == "completed"])
            >= min(options.get("max_cases", profile.max_cases), profile.max_cases)
        ):
            return {"stop_reason": "request/time/case budget reached", "selected": ""}
        incomplete = next((c for c in cases if c["stage"] == "generated"), None)
        if incomplete:
            return {"selected": incomplete["target_id"]}
        choice = choose_next(
            targets,
            cases,
            seed=seed,
            remaining_requests=profile.request_budget
            - 1
            - len({a["attempt_id"] for a in store.records(run_id, "attempt")}),
            remaining_seconds=profile.time_budget_seconds - elapsed(),
            max_cases=min(options.get("max_cases", profile.max_cases), profile.max_cases),
            readiness=readiness,
        )
        decision({k: (v.target_id if k == "target" else v) for k, v in choice.items()})
        if choice["action"] != "stop" and assistance.client:
            candidates = [
                choice["target"],
                *[
                    t
                    for t in targets
                    if t.selectable
                    and t.target_id != choice["target"].target_id
                    and t.target_id not in {c["target_id"] for c in cases}
                ],
            ]
            try:
                proposal = assistance.select(
                    candidates, cases, definitions, profile.time_budget_seconds - elapsed()
                )
                if not proposal["target_id"]:
                    return {"selected": "", "stop_reason": proposal["reason"]}
                decision(
                    {
                        "action": "model_select",
                        "target": proposal["target_id"],
                        "reason": proposal["reason"],
                    }
                )
                return {
                    "selected": proposal["target_id"],
                    "proposal_template": proposal["request_template"],
                }
            except ValueError as exc:
                decision({"action": "llm_fallback", "reason": str(exc)})
                if assistance.mode == "one-shot-llm":
                    return {
                        "selected": "",
                        "stop_reason": "One-shot LLM failed; no hidden schema fallback",
                    }
        return (
            {"selected": choice["target"].target_id, "proposal_template": None}
            if choice["action"] != "stop"
            else {"selected": "", "stop_reason": choice["reason"]}
        )

    def execute_case(state):
        target = by_id[state["selected"]]
        case_id = "case-" + hashlib.sha256(f"{seed}:{target.target_id}".encode()).hexdigest()[:20]
        existing = next(
            (
                c
                for c in latest_cases(store, run_id)
                if c["target_id"] == target.target_id and c["stage"] == "generated"
            ),
            None,
        )
        if existing:
            case_id = existing["case_id"]
        plan, intent, reason = None, {"valid": False}, ""
        if existing:
            plan = ExecutionPlan.model_validate(existing["plan"]) if existing.get("plan") else None
            intent, reason = existing["intent_check"], existing.get("reason", "")
        else:
            try:
                if target.dimension == "sequence":
                    plan = scenario_map[target.selector["scenario_id"]].model_copy(
                        update={"case_id": case_id}
                    )
                    intent = {
                        "valid": True,
                        "reason": "Configured scenario; step guards and binding checked at execution",
                    }
                else:
                    generated = generate_case(
                        target, definitions[target.operation_id], profile, seed=seed
                    )
                    plan = generated["plan"]
                    if state.get("proposal_template"):
                        try:
                            plan, patch_reason = assistance.apply(
                                plan,
                                target,
                                definitions[target.operation_id],
                                state["proposal_template"],
                            )
                            decision(
                                {
                                    "action": "model_data",
                                    "target": target.target_id,
                                    "reason": patch_reason,
                                }
                            )
                        except ValueError as exc:
                            decision(
                                {
                                    "action": "model_data_rejected",
                                    "target": target.target_id,
                                    "reason": str(exc),
                                }
                            )
                    primary = next(
                        s
                        for s in plan.steps
                        if s.role == "action" and s.operation_id == target.operation_id
                    )
                    intent = validate_intent(
                        target,
                        definitions[target.operation_id],
                        primary.request_template,
                        reference=baseline(definitions[target.operation_id], profile),
                    )
            except (ValueError, KeyError, TypeError, StopIteration) as exc:
                reason = str(exc)
            if not intent["valid"]:
                reason = reason or intent["reason"]
            existing = {
                "case_id": case_id,
                "target_id": target.target_id,
                "operation_id": target.operation_id,
                "intent": target.intent,
                "description": target.description,
                "stage": "generated",
                "intent_check": intent,
                "intent_valid": intent["valid"],
                "reason": reason,
                "plan": plan.model_dump(mode="json") if plan else None,
            }
            store.append(run_id, "case", case_id + ".generated", existing)
        outcome = {
            "verdict": "BLOCKED",
            "traces": [],
            "assertions": [],
            "step_results": [],
            "reasons": [reason],
            "cancelled": False,
        }
        if plan and intent["valid"]:
            limited = profile.model_copy(
                update={"time_budget_seconds": max(0, profile.time_budget_seconds - elapsed())}
            )
            outcome = execute_scenario(
                plan,
                endpoints,
                limited,
                store,
                run_id,
                cancelled=cancelled,
                scope_steps=True,
                observer=observer,
            )
        case = {
            **existing,
            **outcome,
            "stage": "completed",
            "attempt_ids": [t["attempt_id"] for t in outcome["traces"]],
        }
        store.append(run_id, "case", case_id + ".completed", case)
        repairs = existing.get("repair_count", 0)
        alternatives = profile.repair_templates.get(target.operation_id, [])
        safe = all(t["request"]["method"] in ("GET", "HEAD", "OPTIONS") for t in outcome["traces"])
        route = feedback_route(
            target.intent,
            case["verdict"],
            repairs,
            repair_available=safe
            and assistance.mode != "one-shot-llm"
            and repairs < min(len(alternatives), profile.max_repairs)
            and len(latest_cases(store, run_id))
            < min(options.get("max_cases", profile.max_cases), profile.max_cases),
            data_problem=not intent["valid"],
        )
        decision(
            {
                "action": route,
                "case_id": case_id,
                "reason": "Original result preserved; only explicit safe alternatives may repair a BLOCKED valid case",
            }
        )
        if route in ("repair_data", "repair_setup"):
            try:
                repaired_profile = profile.model_copy(
                    update={
                        "request_templates": {
                            **profile.request_templates,
                            target.operation_id: alternatives[repairs],
                        }
                    }
                )
                repaired = generate_case(
                    target, definitions[target.operation_id], repaired_profile, seed=seed
                )
                repaired_plan = repaired["plan"]
                repaired_id = repaired_plan.case_id + f"-repair{repairs + 1}"
                repaired_plan.case_id = repaired_id
                primary = next(
                    s
                    for s in repaired_plan.steps
                    if s.role == "action" and s.operation_id == target.operation_id
                )
                checked = validate_intent(
                    target,
                    definitions[target.operation_id],
                    primary.request_template,
                    reference=baseline(definitions[target.operation_id], repaired_profile),
                )
                store.append(
                    run_id,
                    "case",
                    repaired_id + ".generated",
                    {
                        **existing,
                        "case_id": repaired_id,
                        "stage": "generated",
                        "parent_case_id": case_id,
                        "repair_count": repairs + 1,
                        "intent_check": checked,
                        "intent_valid": checked["valid"],
                        "plan": repaired_plan.model_dump(mode="json"),
                        "reason": checked.get("reason", ""),
                    },
                )
            except (ValueError, KeyError, TypeError, StopIteration):
                decision(
                    {
                        "action": "new_case",
                        "reason": "Configured repair could not be materialized",
                        "case_id": case_id,
                    }
                )
        tracker = CoverageTracker(targets)
        for previous in latest_cases(store, run_id):
            if previous["stage"] != "completed":
                continue
            previous_plan = (
                ExecutionPlan.model_validate(previous["plan"]) if previous.get("plan") else None
            )
            match_case(tracker, previous, previous_plan, endpoints)
        store.append(run_id, "coverage", case_id, tracker.snapshot())
        return (
            {"stop_reason": "Cancelled between requests"}
            if outcome.get("cancelled")
            else (
                {"stop_reason": "Uncertain HTTP delivery; inspect trace before continuing"}
                if any(t["delivery"] == "delivery_unknown" for t in outcome["traces"])
                else {}
            )
        )

    def report(state):
        cases = latest_cases(store, run_id)
        for case in cases:
            if case["stage"] == "generated":
                store.append(
                    run_id,
                    "case",
                    case["case_id"] + ".completed",
                    {
                        **case,
                        "stage": "completed",
                        "verdict": "SKIPPED",
                        "attempt_ids": [],
                        "traces": [],
                        "assertions": [],
                        "reasons": [state.get("stop_reason", "Run stopped")],
                    },
                )
        cases = latest_cases(store, run_id)
        tracker = CoverageTracker(targets)
        for case in cases:
            match_case(
                tracker,
                case,
                ExecutionPlan.model_validate(case["plan"]) if case.get("plan") else None,
                endpoints,
            )
        coverage = tracker.snapshot()
        final_snapshots = [r for r in store.records(run_id, "coverage") if r.get("final")]
        if not final_snapshots:
            store.append(run_id, "coverage", "final", {**coverage, "final": True})
        coverage = {**coverage, "final": True}
        trace_map = {}
        for trace in store.records(run_id, "attempt"):
            trace_map[trace["attempt_id"]] = trace
        traces = list(trace_map.values())
        assertions = store.records(run_id, "assertion")
        verdicts = {c.get("verdict") for c in cases}
        verdict = next(
            (
                v
                for v in ("FAIL", "ERROR", "BLOCKED", "UNKNOWN", "PASS", "SKIPPED")
                if v in verdicts
            ),
            "BLOCKED",
        )
        if cancelled() and not cases:
            verdict = "SKIPPED"
        elif (
            not cases
            and assistance.mode == "one-shot-llm"
            and any(d.get("action") == "llm_fallback" for d in store.records(run_id, "decision"))
        ):
            verdict = "ERROR"
        current = store.finish_run(
            run_id, "cancelled" if cancelled() else "failed" if verdict == "ERROR" else "completed"
        )
        defects = analyze_defects(cases, spec_digest=manifest.spec_digest, seed=seed)
        if replay:
            observed_defects = defects
            defects = [
                {
                    **confirm_replay(
                        d,
                        observed_defects,
                        initial_snapshot=replay["initial_snapshot"],
                        replay_snapshot=replay["replay_snapshot"],
                        target_executed=oracle_executed(d, cases),
                    ),
                    "source_run_id": replay.get("source_run_id"),
                    "replay_run_id": run_id,
                    "replay_evidence": [
                        e
                        for observed in observed_defects
                        if observed["signature"] == d["signature"]
                        for e in observed["evidence"]
                    ],
                }
                for d in replay["defects"]
            ]
            original_signatures = {d["signature"] for d in defects}
            defects.extend(d for d in observed_defects if d["signature"] not in original_signatures)
        for defect in defects:
            existing_defect = next(
                (
                    r
                    for r in store.records(run_id, "defect")
                    if r["defect_id"] == defect["defect_id"]
                ),
                None,
            )
            if not existing_defect:
                store.append(run_id, "defect", defect["defect_id"], defect)
        result = RunReport(
            run=current,
            verdict=verdict,
            operation_id="generated-suite",
            preflight=next(
                (r for r in store.records(run_id, "environment") if r.get("kind") == "preflight"),
                {},
            ),
            assertions=assertions,
            traces=traces,
            cases=cases,
            coverage=coverage,
            defects=defects,
            step_results=[r for r in store.records(run_id, "step") if r.get("completed")],
            decisions=store.records(run_id, "decision"),
            reasons=[state.get("stop_reason", "Completed")],
            duration_seconds=elapsed(),
            report_file=f"artifacts/{run_id}/report.json",
            metrics={**runtime_metrics(cases, traces, coverage, elapsed()), **assistance.metrics()},
        )
        return {"report": write_report(store, result)}

    graph = StateGraph(SuiteState)
    for name, function in (
        ("preflight", preflight),
        ("planner", planner),
        ("execute_case", execute_case),
        ("report", report),
    ):
        graph.add_node(name, function)
    graph.add_edge(START, "preflight")
    graph.add_edge("preflight", "planner")
    graph.add_conditional_edges(
        "planner", lambda s: "execute_case" if s.get("selected") else "report"
    )
    graph.add_edge("execute_case", "planner")
    graph.add_edge("report", END)
    with SqliteSaver.from_conn_string(str(directory / "checkpoints.sqlite")) as saver:
        result = graph.compile(checkpointer=saver).invoke(
            {"run_id": run_id, "stop_reason": ""},
            {"configurable": {"thread_id": run_id}, "recursion_limit": 2 * profile.max_cases + 10},
        )
    return result["report"]
