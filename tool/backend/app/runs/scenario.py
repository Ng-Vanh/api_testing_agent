from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from app.contracts import ExecutionPlan, RunReport
from app.engine.execution.scenario_executor import execute_scenario
from app.engine.preflight import check
from app.engine.reporting import write_report
from app.engine.spec import analyze
from app.storage import Store


class State(TypedDict, total=False):
    run_id: str
    outcome: dict
    preflight: dict
    report: dict


def run_scenario(
    spec_path: Path,
    profile,
    plan: ExecutionPlan,
    directory: Path,
    run_id: str,
    cancelled=lambda: False,
):
    store = Store(directory)
    manifest = store.finish_run(run_id, "running")
    endpoints = analyze(spec_path)

    def previous(verdict, reason, cancelled=False):
        steps = [s for s in store.records(run_id, "step") if s.get("completed")]
        traces = {}
        for attempt in store.records(run_id, "attempt"):
            traces[attempt["attempt_id"]] = attempt
        resources = {f"fixture.{k}": v for k, v in profile.fixtures.items()}
        for step in steps:
            resources.update(step["captured"])
        return {
            "verdict": verdict,
            "cancelled": cancelled,
            "reasons": [reason],
            "traces": list(traces.values()),
            "assertions": store.records(run_id, "assertion"),
            "step_results": steps,
            "resources": resources,
        }

    def preflight(state):
        if cancelled():
            return {"outcome": previous("SKIPPED", "Cancelled before execution", cancelled=True)}
        completed = {r["step_id"] for r in store.records(run_id, "step") if r.get("completed")}
        uncertain = any(t["step_id"] not in completed for t in store.records(run_id, "attempt"))
        if uncertain:
            return {
                "preflight": {
                    "ready": True,
                    "issues": ["Recovering incomplete step without new HTTP"],
                }
            }
        remaining = (
            profile.time_budget_seconds - (datetime.now(UTC) - manifest.started_at).total_seconds()
        )
        if remaining <= 0:
            return {"outcome": previous("SKIPPED", "Run time budget exhausted")}
        result = check(
            profile.model_copy(update={"timeout_seconds": min(profile.timeout_seconds, remaining)})
        )
        outcome = (
            {}
            if result.ready
            else {
                "outcome": {
                    "verdict": "BLOCKED",
                    "reasons": result.issues,
                    "traces": [],
                    "assertions": [],
                }
            }
        )
        return {"preflight": result.model_dump(mode="json"), **outcome}

    def scenario(state):
        if state.get("outcome"):
            return {}
        remaining = (
            profile.time_budget_seconds - (datetime.now(UTC) - manifest.started_at).total_seconds()
        )
        limited = profile.model_copy(update={"time_budget_seconds": max(0, remaining)})
        return {
            "outcome": execute_scenario(
                plan, endpoints, limited, store, run_id, cancelled=cancelled
            )
        }

    def report(state):
        outcome = state["outcome"]
        status = (
            "cancelled"
            if outcome.get("cancelled")
            else ("failed" if outcome["verdict"] in ("ERROR", "BLOCKED") else "completed")
        )
        current = store.finish_run(run_id, status)
        result = RunReport(
            run=current,
            verdict=outcome["verdict"],
            operation_id=plan.case_id,
            preflight=state.get("preflight", {}),
            assertions=outcome["assertions"],
            traces=outcome["traces"],
            step_results=outcome.get("step_results", []),
            resources=outcome.get("resources", {}),
            reasons=outcome["reasons"],
            duration_seconds=(datetime.now(UTC) - manifest.started_at).total_seconds(),
            report_file=f"artifacts/{run_id}/report.json",
        )
        return {"report": write_report(store, result)}

    graph = StateGraph(State)
    for name, function in [("preflight", preflight), ("scenario", scenario), ("report", report)]:
        graph.add_node(name, function)
    for source, target in [
        (START, "preflight"),
        ("preflight", "scenario"),
        ("scenario", "report"),
        ("report", END),
    ]:
        graph.add_edge(source, target)
    with SqliteSaver.from_conn_string(str(Path(directory) / "checkpoints.sqlite")) as saver:
        result = graph.compile(checkpointer=saver).invoke(
            {"run_id": run_id, "outcome": {}}, {"configurable": {"thread_id": run_id}}
        )
    return result["report"]
