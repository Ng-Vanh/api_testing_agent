"""Offline baseline of what the current method can reach and what its oracles can judge.

Sends no HTTP and calls no model. Benchmark expectations are still draft, so the output
describes capability limits; it is not an official score.

  python -m scripts.measure_method
  python -m scripts.measure_method --reference ../data/m4-reference-<id>/reference-review \
      --faults ../data/m4-faults-<id>/verification.json
"""

import argparse
import json
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

from app.benchmark.catalog import load_catalog
from app.benchmark.matcher import match_obligation
from app.engine.spec import analyze
from app.engine.validation import validate_response
from app.generation.core import Options, build_base, build_case, generate_request, plan
from app.generation.review import portable_schema
from app.runtime.assertions import evaluate_assertions

REPO = Path(__file__).resolve().parents[3]
FIXTURES = [
    "seeded",
    "unlinked_user",
    "unlinked_airport",
    "unlinked_aircraft",
    "one_seat_flight",
    "full_destination_flight",
    "benchmark_content",
    "benchmark_image",
]


def ordered_targets(endpoints, seed, allocation):
    options = Options(spec_id="0" * 64, seed=seed, max_cases=500, allocation=allocation)
    return plan(endpoints, options)


def concrete_requests(targets):
    """Keep only requests that pass the generator's own intent check."""
    result = {}
    for endpoint, target in targets:
        if build_case(endpoint, target)["feasibility"]["status"] == "SAT":
            base, _ = build_base(endpoint, target)
            result[target.target_id] = generate_request(endpoint, target, base)
    return result


def as_trace(endpoint, request):
    path = endpoint.path
    for name, value in request.get("path", {}).items():
        path = path.replace("{" + name + "}", str(value))
    return {
        "attempt_id": "offline",
        "delivery": "response_received",
        "request": {
            "method": endpoint.method,
            "url": "http://offline.test" + path,
            "query": request.get("query", {}),
            "body": request.get("body"),
            "headers": request.get("headers", {}),
        },
        "response": {"status": 200, "headers": {}, "body": "{}"},
    }


def seeded_records():
    """Every record QAirline's own seed builder produces, IDs included. Needs Node.js."""
    script = (
        "const {buildSeedData} = require('./backend/seed/build-seed');"
        "console.log(JSON.stringify(buildSeedData(require('./seed/data.json'))));"
    )
    return subprocess.run(
        ["node", "-e", script],
        cwd=REPO / "QAirline",
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout


def absent_resources(case, seed_text):
    """Fields holding a literal ID that the seeded records do not contain.

    Decided from the seed builder, not from the generator's label. A `{{variable}}` is bound to
    an existing fixture, so it never counts as absent.
    """
    if case["selector"].get("mutation") != "unknown_resource":
        return {}
    location, field = case["selector"]["location"], case["selector"]["field"]
    value = str(case["request"][location][field])
    return {f"{location}.{field}": not value.startswith("{{") and value not in seed_text}


def reached(targets, requests, obligations, definitions, absent):
    """Upper bound: every fixture exists, references are valid and snapshots are recorded."""
    found = defaultdict(list)
    for endpoint, target in targets:
        if target.target_id not in requests:
            continue
        trace = as_trace(endpoint, requests[target.target_id])
        for item in obligations:
            if item["operation_id"] != endpoint.operation_id:
                continue
            state = {
                resource: 1
                for predicate in item["coverage_target"]["request_predicates"]
                if predicate["kind"] == "state_snapshot"
                for resource in predicate["resources"]
            } or {"any": 1}
            facts = {
                "fixtures": FIXTURES,
                "references_valid": not absent[target.target_id],
                "resource_absent": absent[target.target_id],
                "state_before": state,
                "state_after": dict(state),
            }
            case = {"case_id": "offline", "traces": [trace]}
            if match_obligation(case, item, definitions, facts)[0]:
                found[item["id"]].append(f"{target.intent}:{target.selector.get('mutation', '-')}")
    return found


def json_schemas(endpoint, status):
    content = endpoint.responses.get(str(status), {}).get("content") or {}
    return [
        (media, value["schema"])
        for media, value in content.items()
        if "json" in media and value.get("schema") is not None
    ]


def approvable(schema):
    try:
        portable_schema(schema)
        return True
    except ValueError:
        return False


def endpoint_for(endpoints, request):
    path = urlsplit(request["url"]).path
    matches = [
        e
        for e in endpoints
        if e.method == request["method"]
        and re.fullmatch(re.sub(r"\\\{[^{}]+\\\}", "[^/]+", re.escape(e.path)), path)
    ]
    return min(matches, key=lambda e: e.path.count("{"))


def product_oracle(endpoint, trace, status):
    """Strongest review the product accepts: exact status, content type, schema if supported."""
    assertions = [{"kind": "status", "expected": int(status), "source": "review"}]
    for media, schema in json_schemas(endpoint, status)[:1]:
        assertions.append({"kind": "content_type", "expected": media, "source": "review"})
        assertions.append(
            {"kind": "schema", "expected": portable_schema(schema), "source": "review"}
            if approvable(schema)
            else {"kind": "schema_not_approvable", "expected": "", "source": "review"}
        )
    version = {"assertions": assertions, "case": {"operation_id": endpoint.operation_id}}
    return {r.assertion_id: r.verdict for r in evaluate_assertions(version, trace)}


def contract_oracle(endpoint, trace, _status):
    return {r.assertion_id.partition(".")[2]: r.verdict for r in validate_response(endpoint, trace)}


ORACLES = {"product_v2": product_oracle, "contract_m4": contract_oracle}


def wrap(trace):
    return SimpleNamespace(
        error=trace.get("error"), response=trace["response"], attempt_id=trace["attempt_id"]
    )


def verdict(checks):
    values = checks.values()
    return "FAIL" if "FAIL" in values else "UNKNOWN" if "UNKNOWN" in values else "PASS"


def oracle_confusion(directory, obligations, endpoints):
    expected = {o["id"]: o["expected"]["status"] for o in obligations}
    tables = {name: Counter() for name in ORACLES}
    labels = Counter()
    for row in json.loads((directory / "summary.json").read_text())["records"]:
        trace = json.loads((directory / f"{row['id']}.json").read_text()).get("trace")
        if not trace or row["observation"] not in ("PASS", "FAIL"):
            continue
        labels[row["observation"]] += 1
        endpoint = endpoint_for(endpoints, trace["request"])
        actual, wanted = trace["response"]["status"], expected[row["id"]]
        status = actual if actual in wanted else wanted[0]
        for name, oracle in ORACLES.items():
            result = verdict(oracle(endpoint, wrap(trace), status))
            tables[name][f"reference_{row['observation']}->{result}"] += 1
    total = sum(labels.values())
    return {
        "reference_labels": dict(labels),
        "always_pass_accuracy": labels["PASS"] / total,
        "oracles": {
            name: {
                "confusion": dict(table),
                "accuracy_abstention_is_wrong": (
                    table["reference_PASS->PASS"] + table["reference_FAIL->FAIL"]
                )
                / total,
            }
            for name, table in tables.items()
        },
    }


def fault_kills(path, endpoints):
    """A kill needs a check failing on the mutant that did not fail at that step on control."""
    failing = defaultdict(dict)
    for deployment in json.loads(path.read_text())["deployments"]:
        for name, oracle in ORACLES.items():
            failures = set()
            for step, trace in enumerate(deployment["traces"]):
                endpoint = endpoint_for(endpoints, trace["request"])
                success = next(s for s in endpoint.responses if s.startswith("2"))
                for check, value in oracle(endpoint, wrap(trace), success).items():
                    if value == "FAIL":
                        failures.add((step, endpoint.operation_id, check))
            failing[name][deployment["variant"]] = failures
    return {
        name: {
            "false_alarms_on_control": sorted(map(list, variants["control"])),
            "killed": {
                variant: bool(failures - variants["control"])
                for variant, failures in variants.items()
                if variant != "control"
            },
        }
        for name, variants in failing.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", type=Path, default=REPO / "QAirline/specs/qairline_openapi.json")
    parser.add_argument("--benchmark", type=Path, default=REPO / "benchmark/qairline")
    parser.add_argument("--seeds", type=int, nargs="+", default=[7, 13, 29])
    parser.add_argument("--budgets", type=int, nargs="+", default=[10, 25, 50, 100, 200])
    parser.add_argument("--reference", type=Path, help="reference-review directory from M4")
    parser.add_argument("--faults", type=Path, help="verification.json from verify_m4_faults")
    args = parser.parse_args()

    endpoints = analyze(args.spec)
    definitions = {e.operation_id: e for e in endpoints}
    obligations = load_catalog(args.benchmark, "core")
    targets = ordered_targets(endpoints, args.seeds[0], "breadth")
    cases = [build_case(e, t) for e, t in targets]
    requests = concrete_requests(targets)
    seed_text = seeded_records()
    absent = {case["case_id"]: absent_resources(case, seed_text) for case in cases}
    found = reached(targets, requests, obligations, definitions, absent)

    groups = defaultdict(lambda: {"total": 0, "reached": 0, "judgeable": 0})
    for item in obligations:
        group = groups[f"{item['category']}/{item['subcategory']}"]
        group["total"] += 1
        group["reached"] += item["id"] in found
        kinds = {a["kind"] for a in item["expected"].get("assertions", [])}
        schemas = [
            schema
            for status in item["expected"]["status"]
            for _, schema in json_schemas(definitions[item["operation_id"]], status)
        ]
        group["judgeable"] += (
            item["id"] in found
            and kinds <= {"response_matches_openapi"}
            and all(map(approvable, schemas))
        )
    success = [
        approvable(schema)
        for e in endpoints
        for status in e.responses
        if status.startswith("2")
        for _, schema in json_schemas(e, status)
    ]
    result = {
        "note": "Benchmark oracles are draft; capability limits only, not an official score",
        "targets": {
            "total": len(targets),
            "by_intent": dict(Counter(t.intent for _, t in targets)),
            "readiness": dict(Counter(c["readiness"] for c in cases)),
            "llm_may_change_request": sum(
                t.intent != "invalid"
                and (
                    e.request_body is not None
                    or any(p["in"] in ("query", "header") for p in e.parameters)
                )
                for e, t in targets
            ),
        },
        "obligations": {
            "total": len(obligations),
            "reached_upper_bound": len(found),
            "reached_and_judgeable": sum(g["judgeable"] for g in groups.values()),
            "by_group": dict(sorted(groups.items())),
            "not_reached": sorted(o["id"] for o in obligations if o["id"] not in found),
            "business_order_violated_by_valid_case": found.get(
                "createFlight.arrival_before_departure", []
            ),
        },
        "reached_by_budget": {
            allocation: {
                str(budget): [
                    len(
                        reached(
                            ordered_targets(endpoints, seed, allocation)[:budget],
                            requests,
                            obligations,
                            definitions,
                            absent,
                        )
                    )
                    for seed in args.seeds
                ]
                for budget in args.budgets
            }
            for allocation in ("breadth", "depth")
        },
        "success_json_schemas": {"total": len(success), "approvable_in_product": sum(success)},
    }
    if args.reference:
        result["oracle_on_reference_traces"] = oracle_confusion(
            args.reference, obligations, endpoints
        )
    if args.faults:
        result["fault_kills_on_stored_traces"] = fault_kills(args.faults, endpoints)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
