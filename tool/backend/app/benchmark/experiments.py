"""Aggregate measured artifacts only. Missing model/review evidence stays unavailable."""

import statistics

METRICS = {
    "API Endpoint Coverage",
    "Test Case Validity",
    "Response Validation Accuracy",
    "Defect Detection Rate",
    "Testing Time",
}
MODES = {"schema-only", "one-shot-llm", "agent-assisted"}


def summarize(records):
    groups = {}
    for record in records:
        key = (record["target"], record["mode"])
        groups.setdefault(key, []).append(record)
    result = []
    for (target, mode), rows in sorted(groups.items()):
        executed = [r for r in rows if r["status"] == "executed"]
        metrics = {}
        names = {name for row in executed for name in row.get("evaluation", {}).get("metrics", {})}
        for name in sorted(names):
            values = [
                r["evaluation"]["metrics"][name]["value"]
                for r in executed
                if r["evaluation"]["metrics"][name]["value"] is not None
            ]
            metrics[name] = {
                "n": len(values),
                "median": statistics.median(values) if values else None,
                "min": min(values) if values else None,
                "max": max(values) if values else None,
                "population_stddev": statistics.pstdev(values) if values else None,
            }
        result.append(
            {
                "target": target,
                "mode": mode,
                "requested": len(rows),
                "executed": len(executed),
                "three_repetitions_available": len({r["seed"] for r in executed}) >= 3,
                "unavailable": [
                    {"seed": r["seed"], "reason": r.get("reason")}
                    for r in rows
                    if r["status"] != "executed"
                ],
                "metrics": metrics,
            }
        )
    return {
        "version": "1",
        "groups": result,
        "comparison_complete": bool(result)
        and all(
            MODES <= {g["mode"] for g in result if g["target"] == target}
            for target in {g["target"] for g in result}
        )
        and all(
            r["three_repetitions_available"]
            and not r["unavailable"]
            and all(r["metrics"].get(name, {}).get("n", 0) >= 3 for name in METRICS)
            for r in result
        ),
        "note": "No numerical superiority claim is supported when a baseline/model or approved labels are unavailable",
    }
