from collections import Counter


def runtime_metrics(cases, traces, coverage, duration_seconds):
    completed = [c for c in cases if c.get("stage") == "completed"]
    attempts = {t["attempt_id"]: t for t in traces}
    dimensions = {}
    for dimension in ("operation", "parameter", "boundary", "intent", "status", "sequence"):
        ids = {t["target_id"] for t in coverage.get("targets", []) if t["dimension"] == dimension}
        dimensions[dimension] = {
            "denominator": len(ids),
            **{
                level: len(ids & set(coverage.get(level, [])))
                for level in ("generated", "executed", "verified")
            },
        }
    return {
        "scope": "runtime; benchmark labels are not used",
        "case_count": len(completed),
        "verdict_counts": {
            v: Counter(c["verdict"] for c in completed)[v]
            for v in ("PASS", "FAIL", "UNKNOWN", "BLOCKED", "ERROR", "SKIPPED")
        },
        "unique_attempts": len(attempts),
        "http_responses": sum(t["delivery"] == "response_received" for t in attempts.values()),
        "preflight_requests_reserved": 1,
        "duration_seconds": duration_seconds,
        "coverage_by_dimension": dimensions,
        "llm_calls": 0,
        "llm_tokens": 0,
        "llm_cost": 0,
        "benchmark_metrics": None,
    }
