"""Run the generated unknown-resource cases on an isolated, disposable QAirline.

Uses the product path: generate, approve, execute. Expected is the documented 404 (or 400 when
the operation documents no 404). It is entered here only to observe the API, not as a reviewed
answer key.

  python -m scripts.verify_unknown_resources
"""

import json
import tempfile
from collections import Counter
from pathlib import Path

from app.adapters.qairline.environment import REPO, IsolatedQAirline, reset
from app.config import TargetProfile
from app.engine.spec import analyze
from app.generation.core import Options
from app.generation.review import ReviewInput
from app.generation.store import Library
from app.runtime.service import RunInput, Runner

SPEC = REPO / "QAirline/specs/qairline_openapi.json"


def seeded(kind, index=1):
    """ID that QAirline's build-seed.js assigns to a record."""
    prefix = {"airport": "a1", "aircraft": "a2", "user": "a3"}
    prefix |= {"passenger": "a4", "flight": "a5", "booking": "a6"}
    return prefix[kind] + str(index).zfill(22)


REFERENCES = {
    "userID": seeded("user"),
    "flightID": seeded("flight"),
    "passengerIDsItem": seeded("passenger"),
    "departureAirport": seeded("airport", 1),
    "arrivalAirport": seeded("airport", 2),
    "aircraft": seeded("aircraft"),
}


def inputs_for(case):
    """Existing records for every reference except the one under test."""
    owner = {"updateBooking": "booking", "updateFlight": "flight"}.get(case["operation_id"])
    known = REFERENCES | ({"id": seeded(owner)} if owner else {})
    return {name: known[name] for name in case["variables"]}


def message(trace):
    try:
        body = json.loads(trace["response"]["body"])
        return body.get("message") or body.get("error")
    except (TypeError, KeyError, ValueError, AttributeError):
        return None


def main():
    endpoints = {e.operation_id: e for e in analyze(SPEC)}
    with tempfile.TemporaryDirectory() as tmp, IsolatedQAirline(Path(tmp)) as api:
        reset(api.directory, api.identifier, api.clock)
        saved = TargetProfile.load(api.directory / "profiles" / f"{api.identifier}.json")
        library = Library(tmp)
        spec = library.upload(SPEC.name, SPEC.read_text())
        job = library.enqueue(Options(spec_id=spec["id"], kinds=["invalid"], max_cases=500))["id"]
        library.work_once()
        cases = [
            c
            for c in library.detail(job)["cases"]
            if c["selector"].get("mutation") == "unknown_resource"
        ]
        for case in cases:
            responses = endpoints[case["operation_id"]].responses
            status = "404" if "404" in responses else "400"
            media = next(iter(responses[status].get("content", {})), None)
            library.approve_case(
                job,
                case["case_id"],
                ReviewInput(
                    based_on=1,
                    reviewer="observation script",
                    evidence="Documented status, observation only",
                    status_code=int(status),
                    media_type=media,
                    response_schema=media == "application/json",
                ),
            )
        profile = {
            "base_url": saved.base_url,
            "allowed_origins": saved.allowed_origins,
            "allowed_ips": saved.allowed_ips,
            "probe_path": saved.probe_path,
            "allow_writes": True,
            "max_cases": len(cases),
            "request_budget": len(cases) + 1,
            "time_budget_seconds": 60,
        }
        profiles = Path(tmp) / "runtime"
        profiles.mkdir()
        (profiles / "isolated.json").write_text(json.dumps(profile))
        runner = Runner(library, directory=profiles)
        run = runner.enqueue(
            RunInput(
                generation_id=job,
                environment="isolated",
                case_ids=[c["case_id"] for c in cases],
                inputs={c["case_id"]: inputs_for(c) for c in cases if c["variables"]},
            )
        )
        runner.work_once()
        detail = runner.detail(run["id"])
        if detail["error"]:
            raise SystemExit(detail["error"])
        selectors = {c["case_id"]: c["selector"] for c in cases}
        rows = [
            {
                "operation_id": r["operation_id"],
                "field": "{location}.{field}".format(**selectors[r["case_id"]]),
                "verdict": r["verdict"],
                "status": (r["trace"] or {}).get("response", {}).get("status"),
                "message": message(r["trace"]),
                "failed": [a["assertion_id"] for a in r["assertions"] if a["verdict"] != "PASS"],
                "reason": r["reason"],
            }
            for r in detail["results"]
        ]
    print(
        json.dumps(
            {"verdicts": dict(Counter(r["verdict"] for r in rows)), "cases": rows},
            ensure_ascii=False,
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
