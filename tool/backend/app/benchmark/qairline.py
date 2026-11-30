"""Reference verification of QAirline labels; never used by runtime generation."""

import hashlib
import json
import os
import re
import secrets
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.adapters.qairline.environment import REPO, IsolatedQAirline, reset, verified_uri
from app.config import TargetProfile
from app.contracts import ConcreteRequest
from app.engine.execution.http_executor import execute, public_trace
from app.engine.spec import analyze

from .catalog import load_catalog
from .matcher import reference_verdict


def inspect_environment(directory, identifier, *, prepare=False):
    manifest = json.loads((Path(directory) / "environments" / f"{identifier}.json").read_text())
    uri = verified_uri(manifest)
    result = subprocess.run(
        ["node", str(REPO / "tool/examples/qairline/inspect-fixture.cjs")],
        env={
            **os.environ,
            "QAIRLINE_SEED_MONGO_URI": uri,
            "APITEST_ENVIRONMENT_ID": identifier,
            "APITEST_ISOLATED_MONGO_VERIFIED": "true",
            "APITEST_PREPARE_FIXTURES": str(prepare).lower(),
        },
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return json.loads(result.stdout.strip().splitlines()[-1])


def fixture_index(snapshot):
    collections = snapshot["collections"]
    for flight in collections["flights"]:
        flight["departureDate"] = flight["departureTime"][:10]
    keys = {
        "airports": "code",
        "aircraft": "code",
        "users": "username",
        "passengers": "email",
        "flights": "flightCode",
    }
    result = {name: {str(row[key]): row for row in collections[name]} for name, key in keys.items()}
    users = {r["_id"]: r["username"] for r in collections["users"]}
    flights = {r["_id"]: r["flightCode"] for r in collections["flights"]}
    result["bookings"] = {
        f"{users.get(r['userID'])}|{flights.get(r['flightID'])}|{r['flightClass']}": r
        for r in collections["bookings"]
    }
    for collection, aliases in snapshot.get("aliases", {}).items():
        for alias, identifier in aliases.items():
            match = next((r for r in collections[collection] if r["_id"] == identifier), None)
            if match:
                result[collection][alias] = match
    return result


def resolve(value, fixtures, password, clock, memory=None):
    if isinstance(value, dict):
        return {k: resolve(v, fixtures, password, clock, memory) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v, fixtures, password, clock, memory) for v in value]
    if not isinstance(value, str) or not value.startswith("${") or not value.endswith("}"):
        return value
    parts = value[2:-1].split(":")
    if parts[0] == "fixture":
        return fixtures[parts[1]][parts[2]][parts[3]]
    if parts[0] == "secret" and parts[1] in ("seed_password", "benchmark_password"):
        return password
    if parts[0] == "memory":
        return (memory or {})[parts[1]]
    if parts[0] == "clock":
        match = re.fullmatch(r"future_day_(\d+)T(\d+)_(\d+)Z", parts[1])
        if not match:
            raise ValueError("Unsupported clock placeholder")
        return (
            (datetime.fromisoformat(clock.replace("Z", "+00:00")) + timedelta(days=int(match[1])))
            .replace(hour=int(match[2]), minute=int(match[3]), second=0)
            .isoformat()
            .replace("+00:00", "Z")
        )
    raise ValueError("Unsupported reference placeholder")


def concrete(operation, template, profile):
    from urllib.parse import quote

    path = operation.path
    for key, value in template.get("path", {}).items():
        path = path.replace("{" + key + "}", quote(str(value), safe=""))
    if "{" in path:
        raise ValueError("Unresolved reference path")
    return ConcreteRequest(
        method=operation.method,
        url=profile.base_url + path,
        body=template.get("body"),
        query=template.get("query", {}),
        headers=template.get("headers", {}),
    )


def domain_facts(before, after, request, response):
    facts = {
        "state_before": {"bookings": before["bookings"], "users": before["users"]},
        "state_after": {"bookings": after["bookings"], "users": after["users"]},
        "assertions": {},
    }
    body = request.get("body") or {}
    flight_id = body.get("flightID")
    booking = next(
        (b for b in before["bookings"] if b["_id"] == request.get("path", {}).get("id")), None
    )
    if not flight_id and booking:
        flight_id = booking["flightID"]
    flight = next((f for f in before["flights"] if f["_id"] == flight_id), None)
    later = next((f for f in after["flights"] if f["_id"] == flight_id), None)
    flight_class = body.get(
        "flightClass", booking.get("flightClass", "economy") if booking else "economy"
    )
    if not isinstance(flight_class, str):
        flight_class = "economy"
    if flight and later and flight_class in flight["flightClass"]:
        seats0, seats1 = (
            flight["flightClass"][flight_class]["seatsAvailable"],
            later["flightClass"][flight_class]["seatsAvailable"],
        )
        facts["state_before"]["flight.seatsAvailable"] = seats0
        facts["state_after"]["flight.seatsAvailable"] = seats1
        facts["flight.flightClass.economy.seatsAvailable"] = flight["flightClass"]["economy"][
            "seatsAvailable"
        ]
        count = body.get("passengerCount", 0)
        count = count if isinstance(count, (int, float)) and not isinstance(count, bool) else 0
        expected_delta = (
            booking["passengerCount"]
            if booking and not any(b["_id"] == booking["_id"] for b in after["bookings"])
            else -count
            if isinstance(response, dict) and response.get("booking")
            else 0
        )
        facts["assertions"]["seat_delta"] = "PASS" if seats1 - seats0 == expected_delta else "FAIL"
        if (
            isinstance(response, dict)
            and response.get("booking")
            and isinstance(body.get("passengerCount"), (int, float))
        ):
            facts["assertions"]["price_equals_count_times_fare"] = (
                "PASS"
                if response["booking"].get("totalPrice")
                == body["passengerCount"] * flight["flightClass"][flight_class]["price"]
                else "FAIL"
            )
    if booking:
        facts["assertions"]["booking_absent"] = (
            "PASS" if not any(b["_id"] == booking["_id"] for b in after["bookings"]) else "FAIL"
        )
        old_id, new_id = booking["flightID"], body.get("flightID", booking["flightID"])
        facts["state_before"]["booking"] = booking
        facts["state_after"]["booking"] = next(
            (b for b in after["bookings"] if b["_id"] == booking["_id"]), None
        )
        for label, identifier in (("oldFlight", old_id), ("newFlight", new_id)):
            for state_name, collections in (("state_before", before), ("state_after", after)):
                candidate = next(
                    (f for f in collections["flights"] if f["_id"] == identifier), None
                )
                if candidate:
                    facts[state_name][label + ".seatsAvailable"] = candidate["flightClass"][
                        booking["flightClass"]
                    ]["seatsAvailable"]
    if body.get("departureCity") and body.get("destinationCity") and isinstance(response, list):
        rows_match = all(
            row.get("departureAirportDetails", {}).get("city") == body["departureCity"]
            and row.get("arrivalAirportDetails", {}).get("city") == body["destinationCity"]
            and row.get("departureTime", "")[:10] == body["departureDate"]
            for row in response
        )
        facts["assertions"]["search_results_match_request"] = "PASS" if rows_match else "FAIL"
    return facts


def verify_catalog(directory, *, limit=None):
    directory = Path(directory)
    root = REPO / "benchmark/qairline"
    obligations = load_catalog(root)
    endpoints = {e.operation_id: e for e in analyze(REPO / "QAirline/specs/qairline_openapi.json")}
    clock = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    records = []
    with IsolatedQAirline(directory, clock) as environment:
        for item in obligations[:limit]:
            row = {
                "id": item["id"],
                "sample_sha256": item["_digest"],
                "review": "draft",
                "classification": "pending_independent_review",
            }
            try:
                password = secrets.token_urlsafe(24)
                seed = reset(directory, environment.identifier, clock, password=password)
                initial = inspect_environment(directory, environment.identifier, prepare=True)
                fixtures = fixture_index(initial)
                template = resolve(item["input"]["request"], fixtures, password, clock)
                profile = TargetProfile.load(
                    directory / "profiles" / f"{environment.identifier}.json"
                )
                request = concrete(endpoints[item["operation_id"]], template, profile)
                trace = execute(
                    request, profile, run_id="reference", case_id=item["id"], step_id="action"
                )
                final = inspect_environment(directory, environment.identifier)
                try:
                    response = json.loads(trace.response["body"]) if trace.response else {}
                except ValueError:
                    response = {}
                facts = domain_facts(
                    initial["collections"], final["collections"], template, response
                )
                view = public_trace(trace)
                if trace.error or not trace.response:
                    verdict, reason = "ERROR", trace.error or "No response"
                else:
                    verdict, reason = reference_verdict(
                        view, item, endpoints[item["operation_id"]], facts
                    )
                row.update(
                    observation=verdict,
                    reason=reason,
                    trace=view,
                    facts=facts,
                    seed_snapshot=seed["snapshot_digest"],
                    source_version=profile.target_version,
                )
                if verdict in ("UNKNOWN", "ERROR"):
                    row["classification"] = "excluded_with_reason"
            except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
                row.update(
                    classification="excluded_with_reason",
                    observation="BLOCKED",
                    reason=f"{type(exc).__name__}: {str(exc)[:180]}",
                )
            records.append(row)
            folder = directory / "reference-review"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / (item["id"] + ".json")).write_text(
                json.dumps(row, ensure_ascii=False, indent=2)
            )
            print(
                json.dumps({"reference": item["id"], "observation": row["observation"]}), flush=True
            )
        scenarios = verify_scenarios(directory, environment, endpoints, clock)
    summary = {
        "version": "1",
        "scope": "core",
        "total": len(obligations),
        "checked": len(records),
        "approved": 0,
        "pending_independent_review": sum(
            r["classification"] == "pending_independent_review" for r in records
        ),
        "excluded_with_reason": sum(r["classification"] == "excluded_with_reason" for r in records),
        "records": [{k: v for k, v in r.items() if k not in ("trace", "facts")} for r in records],
    }
    summary["scenarios"] = scenarios
    (directory / "reference-review/summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2)
    )
    return summary


def verify_scenarios(directory, environment, endpoints, clock):
    rows = []
    for path in sorted((REPO / "benchmark/qairline/scenarios").glob("*.json")):
        scenario = json.loads(path.read_text())
        row = {
            "id": scenario["scenario_id"],
            "review": "draft",
            "classification": "pending_independent_review",
            "traces": [],
            "checks": [],
            "author": "Codex",
            "sample_sha256": hashlib.sha256(
                json.dumps(scenario, sort_keys=True).encode()
            ).hexdigest(),
        }
        try:
            password = secrets.token_urlsafe(24)
            scenario_seed = reset(directory, environment.identifier, clock, password=password)
            snapshot = inspect_environment(directory, environment.identifier, prepare=True)
            fixtures, memory, statuses = fixture_index(snapshot), {}, {}
            profile = TargetProfile.load(directory / "profiles" / f"{environment.identifier}.json")
            row.update(
                seed_snapshot=scenario_seed["snapshot_digest"],
                source_version=profile.target_version,
            )
            for step in scenario["steps"]:
                template = resolve(step["request"], fixtures, password, clock, memory)
                trace = execute(
                    concrete(endpoints[step["operation_id"]], template, profile),
                    profile,
                    run_id="reference-scenario",
                    case_id=scenario["scenario_id"],
                    step_id=step["id"],
                )
                row["traces"].append(public_trace(trace))
                if trace.error or not trace.response:
                    raise ValueError("Scenario HTTP step failed")
                statuses[step["id"]] = trace.response["status"]
                row["checks"].append(
                    {
                        "step": step["id"],
                        "kind": "status",
                        "matched": trace.response["status"] in step["expected"]["status"],
                    }
                )
                body = json.loads(trace.response["body"])
                for name, pointer in step.get("capture", {}).items():
                    value = body
                    for part in pointer.removeprefix("$.").split("."):
                        value = value[part]
                    memory[name] = value
            for assertion in resolve(scenario["assertions"], fixtures, password, clock, memory):
                kind = assertion["kind"]
                matched = (
                    assertion["left"] == assertion["right"]
                    if kind == "equals"
                    else assertion["after"] - assertion["before"] == assertion["expected"]
                    if kind == "delta"
                    else statuses[assertion["step"]] == assertion["expected"]
                    if kind == "status"
                    else None
                )
                row["checks"].append({"kind": kind, "matched": matched})
            row["observation"] = (
                "PASS" if all(c["matched"] is True for c in row["checks"]) else "FAIL"
            )
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
            row.update(
                observation="BLOCKED",
                classification="excluded_with_reason",
                reason=f"{type(exc).__name__}: {str(exc)[:180]}",
            )
        folder = directory / "reference-review"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / (row["id"] + ".json")).write_text(json.dumps(row, ensure_ascii=False, indent=2))
        rows.append({k: v for k, v in row.items() if k != "traces"})
        print(json.dumps({"reference": row["id"], "observation": row["observation"]}), flush=True)
    return rows
