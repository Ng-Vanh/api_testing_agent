"""Replay the pilot with the product modules (app.obligations) and compare with the harness.

harness.py stays as it was: it is the reference that reports 07 and results-summary.json used.

Usage (from tool/backend):
  PYTHONPATH=. python ../experiments/obligation-pilot/engine.py control
  PYTHONPATH=. python ../experiments/obligation-pilot/engine.py faults

Run `control` first: a fault only reruns obligations that were consistent there. WORKERS sets
the number of disposable QAirline environments (default 6).
"""

import collections
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from harness import EXTRA, ORIG, REPO, SCR, TOUCH, fixtures  # noqa: E402

SUMMARY = HERE / "engine-summary.json"
MATCH = {"PASS": "consistent", "FAIL": "conflict", "BLOCKED": "not_run"}
WORKERS = int(os.getenv("WORKERS", "6"))


def saved():
    return {
        f"{run}:{item['id']}": item
        for run in (1, 2, 3)
        for item in json.loads((HERE / f"run{run}.json").read_text())
    }


def worker(job):
    """Run some obligations on one environment. Returns (variant, {key: TrialResult dict})."""
    variant, keys, repeats = job
    os.environ.pop("PILOT_FAULT", None)
    os.environ.pop("NODE_OPTIONS", None)
    if variant in EXTRA:
        os.environ["PILOT_FAULT"] = variant
        os.environ["NODE_OPTIONS"] = f"--require {HERE}/extra-faults.cjs"
    from app.adapters.qairline.environment import IsolatedQAirline, reset
    from app.config import TargetProfile
    from app.engine.spec import analyze
    from app.obligations.model import Obligation
    from app.obligations.trial import TrialSession

    items = saved()
    endpoints = analyze(REPO / "QAirline/specs/qairline_openapi.json")
    mutant = variant if variant in ORIG else None
    with IsolatedQAirline(SCR / "environments", mutant=mutant) as api:
        base = api.manifest["base_url"]
        profile = TargetProfile(
            base_url=base,
            allowed_origins=[base],
            allowed_ips=["127.0.0.1"],
            probe_path="/api/airports",
            allow_writes=True,
            fixtures=fixtures(base),
            request_budget=5000,
            time_budget_seconds=600,
        )
        session = TrialSession(
            endpoints,
            profile,
            reset=lambda: reset(api.directory, api.identifier, api.clock),
            repeats=repeats,
        )
        return variant, {
            key: session.run(Obligation.model_validate(items[key])).model_dump(mode="json")
            for key in keys
        }


def run(jobs):
    found = collections.defaultdict(dict)
    with ProcessPoolExecutor(WORKERS, max_tasks_per_child=1) as pool:
        for variant, results in pool.map(worker, jobs):
            found[variant].update(results)
    return found


def control():
    keys = list(saved())
    results = run([("control", keys[i::WORKERS], 2) for i in range(WORKERS)])["control"]
    old = json.loads((HERE / "results-summary.json").read_text())["control"]
    differences = {
        key: {
            "harness": old[key]["verdict"],
            "engine": results[key]["outcome"],
            "reason": results[key]["reason"]
            or "; ".join(
                f"{c['kind']}: {c['reason']}"
                for c in results[key]["runs"][0]["checks"]
                if c["reason"]
            ),
        }
        for key in keys
        if MATCH[old[key]["verdict"]] != results[key]["outcome"]
    }
    return {
        "outcomes": dict(collections.Counter(r["outcome"] for r in results.values())),
        "repeat": dict(collections.Counter(r["repeat"] for r in results.values())),
        "server_errors": sorted(key for key, r in results.items() if r["server_errors"]),
        "differences_from_harness": differences,
        "control": {key: results[key]["outcome"] for key in keys},
    }, results


def faults():
    summary = json.loads(SUMMARY.read_text())
    items = saved()
    jobs = []
    for variant in [*ORIG, *EXTRA]:
        keys = [
            key
            for key, item in items.items()
            if summary["control"][key] == "consistent"
            and any(step["operation_id"] == TOUCH[variant] for step in item["steps"])
        ]
        jobs += [(variant, keys[i::2], 1) for i in range(2) if keys[i::2]]
    found = run(jobs)
    old = json.loads((HERE / "results-summary.json").read_text())["faults"]
    summary["faults"] = {}
    for variant in [*ORIG, *EXTRA]:
        detected = sorted(k for k, r in found[variant].items() if r["outcome"] == "conflict")
        summary["faults"][variant] = {
            "rerun": len(found[variant]),
            "detected_by": detected,
            "newly_detected_by": sorted(set(detected) - set(old[variant]["detected_by"])),
            "no_longer_detected_by": sorted(set(old[variant]["detected_by"]) - set(detected)),
        }
    summary["faults_detected"] = sum(bool(f["detected_by"]) for f in summary["faults"].values())
    return summary, found


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "control"
    started = time.monotonic()
    summary, details = {"control": control, "faults": faults}[mode]()
    summary["note"] = "Development data only. Proposals and faults are not independently reviewed."
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
    (SCR / f"engine-{mode}.json").write_text(json.dumps(details, ensure_ascii=False))
    shown = {k: v for k, v in summary.items() if k not in ("control", "note")}
    print(json.dumps(shown, ensure_ascii=False, indent=1))
    print(f"{time.monotonic() - started:.0f}s")
