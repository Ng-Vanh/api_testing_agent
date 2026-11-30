"""Verify three controlled QAirline faults against an unchanged control deployment."""

import json
from datetime import UTC, datetime
from uuid import uuid4

from app.adapters.qairline.environment import IsolatedQAirline
from app.config import DATA_DIR, TargetProfile
from app.contracts import ConcreteRequest
from app.engine.execution.http_executor import execute, public_trace


def exercise(directory, variant, clock):
    with IsolatedQAirline(directory, clock, mutant=variant) as environment:
        profile = TargetProfile.load(directory / "profiles" / f"{environment.identifier}.json")
        traces = []

        def call(method, path, body=None):
            trace = execute(
                ConcreteRequest(method=method, url=profile.base_url + path, body=body),
                profile,
                run_id="fault-verification",
                case_id=variant or "control",
                step_id=str(len(traces)),
            )
            traces.append(public_trace(trace))
            if trace.error or not trace.response:
                raise ValueError("Fault verification HTTP failed")
            return trace.response["status"], json.loads(trace.response["body"])

        flight_id = profile.fixtures["flight_id"]
        _, before = call("GET", "/api/flights/" + flight_id)
        status, booking = call(
            "POST",
            "/api/bookings",
            {
                "userID": profile.fixtures["user_id"],
                "flightID": flight_id,
                "flightClass": "economy",
                "passengerCount": 1,
                "passengerIDs": profile.fixtures["passenger_ids"],
            },
        )
        assert status == 201
        total_correct = (
            booking["booking"]["totalPrice"] == before["flightClass"]["economy"]["price"]
        )
        status, _ = call("DELETE", "/api/bookings/" + booking["booking"]["_id"])
        assert status == 200
        _, after = call("GET", "/api/flights/" + flight_id)
        seats_correct = (
            before["flightClass"]["economy"]["seatsAvailable"]
            == after["flightClass"]["economy"]["seatsAvailable"]
        )
        status, passengers = call("GET", "/api/passengers")
        assert status == 200
        return {
            "variant": variant or "control",
            "source_version": profile.target_version,
            "checks": {
                "booking-price": total_correct,
                "cancel-seats": seats_correct,
                "passenger-shape": isinstance(passengers, list),
            },
            "traces": traces,
            "oracle_review": "draft",
            "reason": "Controlled fault presence is verified; independent benchmark approval remains required",
        }


def main():
    directory = DATA_DIR / ("m4-faults-" + uuid4().hex[:8])
    clock = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    rows = []
    for variant in (None, "booking-price", "cancel-seats", "passenger-shape"):
        row = exercise(directory / (variant or "control"), variant, clock)
        expected = {
            key: key != variant for key in ("booking-price", "cancel-seats", "passenger-shape")
        }
        assert row["checks"] == expected, row["checks"]
        rows.append(row)
        print(json.dumps({"variant": row["variant"], "checks": row["checks"]}), flush=True)
    result = {
        "version": "1",
        "clock": clock,
        "control_and_three_faults_verified": True,
        "approved": False,
        "deployments": rows,
    }
    (directory / "verification.json").write_text(json.dumps(result, indent=2))
    print(json.dumps({"directory": str(directory), "verified_fault_count": 3, "approved": False}))


if __name__ == "__main__":
    main()
