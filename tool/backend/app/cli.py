import argparse
import json
from pathlib import Path

from app.config import DATA_DIR, TargetProfile
from app.engine.preflight import check
from app.engine.reporting.markdown import render_markdown
from app.engine.spec import analyze
from app.runs import load_report, run
from app.runs.manager import Manager


def main():
    parser = argparse.ArgumentParser(description="API Testing Tool — OpenAPI to report")
    commands = parser.add_subparsers(dest="command", required=True)
    spec = commands.add_parser("spec", help="Validate and normalize OpenAPI offline")
    spec.add_argument("path", type=Path)
    preflight = commands.add_parser("preflight", help="Check a trusted local target profile")
    preflight.add_argument("profile", type=Path)
    preflight.add_argument("--spec", type=Path, required=True)
    run_cmd = commands.add_parser("run", help="Run one read-only operation and export its report")
    run_cmd.add_argument("--spec", type=Path, required=True)
    run_cmd.add_argument("--profile", type=Path, required=True)
    run_cmd.add_argument("--operation", required=True)
    run_cmd.add_argument("--output", type=Path, default=DATA_DIR)
    show = commands.add_parser("show", help="Read an existing report without sending requests")
    show.add_argument("run_id")
    show.add_argument("--output", type=Path, default=DATA_DIR)
    show.add_argument("--format", choices=["json", "markdown"], default="json")
    enqueue = commands.add_parser(
        "enqueue", help="Queue an operation or configured scenario for the worker"
    )
    enqueue.add_argument("--spec-id", default="qairline")
    enqueue.add_argument("--profile-id", required=True)
    mode = enqueue.add_mutually_exclusive_group(required=True)
    mode.add_argument("--operation")
    mode.add_argument("--scenario")
    mode.add_argument("--suite", action="store_true", help="Generate cases adaptively from OpenAPI")
    enqueue.add_argument("--operations", nargs="*", default=[])
    enqueue.add_argument("--scenarios", nargs="*", default=[])
    enqueue.add_argument("--max-cases", type=int, default=30)
    enqueue.add_argument("--seed", type=int, default=0)
    enqueue.add_argument("--reset-before-run", action="store_true")
    enqueue.add_argument(
        "--mode", choices=["schema-only", "agent-assisted", "one-shot-llm"], default="schema-only"
    )
    enqueue.add_argument("--llm-max-calls", type=int, default=10)
    enqueue.add_argument("--llm-token-budget", type=int, default=16000)
    enqueue.add_argument("--output", type=Path, default=DATA_DIR)
    cancel = commands.add_parser("cancel", help="Request cancellation of a queued/worker run")
    cancel.add_argument("run_id")
    cancel.add_argument("--output", type=Path, default=DATA_DIR)
    listing = commands.add_parser("list", help="List durable runs")
    listing.add_argument("--output", type=Path, default=DATA_DIR)
    replay = commands.add_parser(
        "replay", help="Queue replay with reset of the original owned isolated environment"
    )
    replay.add_argument("run_id")
    replay.add_argument("--output", type=Path, default=DATA_DIR)
    evaluation = commands.add_parser(
        "evaluate", help="Evaluate against approved independent benchmark labels"
    )
    evaluation.add_argument("run_id")
    evaluation.add_argument("--benchmark", type=Path, required=True)
    evaluation.add_argument("--spec", type=Path, required=True)
    evaluation.add_argument("--observations", type=Path)
    evaluation.add_argument("--faults", type=Path)
    evaluation.add_argument("--scope", choices=["core", "all"], default="core")
    evaluation.add_argument("--output", type=Path, default=DATA_DIR)
    args = parser.parse_args()
    try:
        if args.command == "spec":
            endpoints = analyze(args.path)
            print(
                json.dumps(
                    {
                        "operation_count": len(endpoints),
                        "operations": [e.model_dump() for e in endpoints],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        elif args.command == "run":
            report = run(args.spec, TargetProfile.load(args.profile), args.operation, args.output)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return {"PASS": 0, "FAIL": 2, "UNKNOWN": 3, "BLOCKED": 4, "ERROR": 5, "SKIPPED": 6}[
                report["verdict"]
            ]
        elif args.command == "show":
            report = load_report(args.output, args.run_id)
            print(
                render_markdown(report)
                if args.format == "markdown"
                else json.dumps(report, ensure_ascii=False, indent=2)
            )
        elif args.command == "enqueue":
            manager = Manager(args.output)
            identifier = manager.enqueue(
                args.spec_id,
                args.profile_id,
                operation_id=args.operation,
                scenario_id=args.scenario,
                suite={
                    "operations": args.operations,
                    "scenario_ids": args.scenarios,
                    "max_cases": args.max_cases,
                    "seed": args.seed,
                    "reset_before_run": args.reset_before_run,
                    "mode": args.mode,
                    "llm_max_calls": args.llm_max_calls,
                    "llm_token_budget": args.llm_token_budget,
                }
                if args.suite
                else None,
            )
            print(json.dumps({"run_id": identifier, "status": "queued"}))
        elif args.command == "replay":
            print(
                json.dumps({"run_id": Manager(args.output).replay(args.run_id), "status": "queued"})
            )
        elif args.command == "evaluate":
            from app.benchmark.service import evaluate_run

            result = evaluate_run(
                args.output,
                args.run_id,
                spec_path=args.spec,
                catalog_root=args.benchmark,
                observations=json.loads(args.observations.read_text()) if args.observations else {},
                faults=json.loads(args.faults.read_text()) if args.faults else [],
                scope=args.scope,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.command == "cancel":
            print(
                json.dumps(Manager(args.output).cancel(args.run_id), ensure_ascii=False, indent=2)
            )
        elif args.command == "list":
            print(json.dumps(Manager(args.output).list_runs(), ensure_ascii=False, indent=2))
        else:
            analyze(args.spec)
            result = check(TargetProfile.load(args.profile))
            print(result.model_dump_json(indent=2))
            return 0 if result.ready else 1
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, f"{exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
