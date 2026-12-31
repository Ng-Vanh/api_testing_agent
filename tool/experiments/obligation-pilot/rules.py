"""Milestone A: run the rule-derived multi-step obligations on QAirline and on seeded faults.

No model is involved. Usage (from tool/backend):
  PYTHONPATH=. python ../experiments/obligation-pilot/rules.py
"""

import collections
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from engine import WORKERS, run, run_faults, shard  # noqa: E402
from harness import EXTRA, ORIG, REPO, SCR  # noqa: E402

from app.engine.spec import analyze  # noqa: E402
from app.obligations.templates import derive  # noqa: E402


def explain(result):
    if not result["runs"]:
        return result["reason"]
    shown = result["runs"][0]
    found = "; ".join(
        filter(
            None,
            [
                shown["reason"],
                *(
                    f"{c['kind']}: expected {c['expected']}, actual {c['actual']}"[:220]
                    for c in shown["checks"]
                    if c["outcome"] == "violated"
                ),
            ],
        )
    )
    return found or result["reason"]


def main():
    started = time.monotonic()
    obligations, skipped = derive(analyze(REPO / "QAirline/specs/qairline_openapi.json"))
    items = {o.id: json.loads(o.canonical()) for o in obligations}
    results = run([("control", shard(items, i, WORKERS), 2) for i in range(WORKERS)])["control"]
    control = {key: results[key]["outcome"] for key in items}
    found = run_faults(items, control)
    detected = {
        variant: sorted(k for k, r in found[variant].items() if r["outcome"] == "conflict")
        for variant in [*ORIG, *EXTRA]
    }
    summary = {
        "note": "Development data only. Conflicts are not independently reviewed.",
        "derived": len(items),
        "skipped": [s.model_dump() for s in skipped],
        "outcomes": dict(collections.Counter(control.values())),
        "repeat": dict(collections.Counter(r["repeat"] for r in results.values())),
        "server_errors": sorted(k for k, r in results.items() if r["server_errors"]),
        "not_consistent": {
            k: {"outcome": r["outcome"], "why": explain(r)}
            for k, r in sorted(results.items())
            if r["outcome"] != "consistent"
        },
        "faults_detected": sum(map(bool, detected.values())),
        "faults": detected,
        "control": control,
    }
    (HERE / "rules-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1) + "\n"
    )
    (SCR / "rules-control.json").write_text(json.dumps(results, ensure_ascii=False))
    print(
        json.dumps(
            {k: v for k, v in summary.items() if k != "control"}, ensure_ascii=False, indent=1
        )
    )
    print(f"{time.monotonic() - started:.0f}s")


if __name__ == "__main__":
    main()
