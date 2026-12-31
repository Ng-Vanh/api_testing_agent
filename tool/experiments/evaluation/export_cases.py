"""Export the single-request cases of whichever version of the tool is on PYTHONPATH.

  PYTHONPATH=<checkout>/tool/backend python export_cases.py SPEC > cases.json

The same rule decides what each arm expects, so arms differ in what they send and can judge:
valid and boundary cases expect the documented success, an unknown resource expects 404, and
other invalid cases expect any documented 4xx. A schema is used only if that version accepts it.
"""

import json
import sys


def accepted(endpoint, codes):
    """([status], {status: [media type, schema]}) for the given documented codes."""
    from app.generation.review import portable_schema

    schemas = {}
    for code in codes:
        for media, value in (endpoint.responses[code].get("content") or {}).items():
            if media == "application/json" and value.get("schema") is not None:
                try:
                    schemas[code] = [media, portable_schema(value["schema"])]
                except ValueError:
                    schemas[code] = [media, None]
    return [int(c) for c in codes], schemas


def expected(endpoint, target):
    codes = [c for c in endpoint.responses if c.isdigit()]
    if target.intent != "invalid":
        return accepted(endpoint, [c for c in codes if c.startswith("2")][:1])
    refused = [c for c in codes if c.startswith("4") and c != "401"]
    if target.selector.get("mutation") == "unknown_resource" and "404" in refused:
        refused = ["404"]
    return accepted(endpoint, refused) if refused else ([400, 404, 422], {})


def main():
    from app.engine.spec import analyze
    from app.generation.core import Options, build_case, plan

    endpoints = analyze(sys.argv[1])
    exported = []
    for endpoint, target in plan(endpoints, Options(spec_id="0" * 64, max_cases=500)):
        case = build_case(endpoint, target)
        if case["feasibility"]["status"] != "SAT":
            continue
        statuses, schemas = expected(endpoint, target)
        exported.append(
            {
                "case_id": case["case_id"],
                "operation_id": case["operation_id"],
                "intent": case["intent"],
                "mutation": target.selector.get("mutation"),
                "request": case["request"],
                "statuses": statuses,
                "schemas": schemas,
            }
        )
    print(json.dumps(exported, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
