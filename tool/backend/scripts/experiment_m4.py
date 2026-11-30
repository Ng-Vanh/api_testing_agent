"""Three matched seeds per baseline, preserving every run and unavailable condition."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.adapters.llm import LLMConfig
from app.adapters.qairline.environment import IsolatedQAirline
from app.benchmark.experiments import summarize
from app.benchmark.observation import QAirlineObserver
from app.benchmark.service import evaluate_run
from app.config import DATA_DIR, TargetProfile
from app.engine.reporting import read_report
from app.runs.manager import REPO, Manager


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path)
    parser.add_argument(
        "--summarize",
        type=Path,
        help="Rebuild summary from saved experiments.json, without executing HTTP/LLM",
    )
    parser.add_argument("--seeds", type=int, nargs="+", default=[7, 13, 29])
    parser.add_argument("--max-cases", type=int, default=10)
    args = parser.parse_args()
    if args.summarize:
        path = args.summarize
        summary = summarize(json.loads(path.read_text())["records"])
        (path.parent / "summary.json").write_text(json.dumps(summary, indent=2))
        print(json.dumps(summary, indent=2))
        return
    directory = args.directory or DATA_DIR / ("m4-experiments-" + uuid4().hex[:8])
    directory.mkdir(parents=True, exist_ok=True)
    records = []
    clock = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    for mode in ("schema-only", "one-shot-llm", "agent-assisted"):
        for seed in args.seeds:
            row = {
                "target": "qairline",
                "mode": mode,
                "seed": seed,
                "clock": clock,
                "information_track": "OpenAPI plus identical public fixtures, rules and configured scenario templates; not OpenAPI-only",
            }
            try:
                if mode != "schema-only":
                    LLMConfig.from_env()
                data = directory / f"{mode}-{seed}"
                with IsolatedQAirline(data, clock) as environment:
                    observer = QAirlineObserver(data, environment.identifier)
                    manager = Manager(data, case_observer=observer)
                    profile_path = data / "profiles" / f"{environment.identifier}.json"
                    profile = TargetProfile.load(profile_path)
                    profile.time_budget_seconds = 180
                    profile.request_budget = 100
                    profile_path.write_text(profile.model_dump_json())
                    run_id = manager.enqueue(
                        "qairline",
                        environment.identifier,
                        suite={
                            "mode": mode,
                            "operations": ["listAirports", "createBooking", "createPassenger"],
                            "seed": seed,
                            "max_cases": args.max_cases,
                            "reset_before_run": True,
                            "llm_max_calls": 10,
                            "llm_token_budget": 16000,
                        },
                    )
                    manager.work_once()
                    report = read_report(data, run_id)
                    evaluation = evaluate_run(
                        data,
                        run_id,
                        spec_path=REPO / "QAirline/specs/qairline_openapi.json",
                        catalog_root=REPO / "benchmark/qairline",
                        observations=observer.facts,
                    )
                    row.update(
                        status="executed",
                        run_id=run_id,
                        directory=str(data),
                        evaluation=evaluation,
                        runtime_metrics=report["metrics"],
                        config=report["run"]["config_snapshot"],
                        versions=report["run"]["versions"],
                    )
            except (ValueError, OSError) as exc:
                row.update(status="unavailable", reason=str(exc))
            records.append(row)
            (directory / "experiments.json").write_text(
                json.dumps({"version": "1", "records": records}, indent=2)
            )
            print(
                json.dumps({k: row.get(k) for k in ("mode", "seed", "status", "reason", "run_id")}),
                flush=True,
            )
    summary = summarize(records)
    (directory / "summary.json").write_text(json.dumps(summary, indent=2))
    print(
        json.dumps(
            {"directory": str(directory), "comparison_complete": summary["comparison_complete"]}
        )
    )


if __name__ == "__main__":
    main()
