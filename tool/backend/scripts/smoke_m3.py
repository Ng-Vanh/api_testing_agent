"""QAirline acceptance: generated intents, stateful negative, bounded execution and replay."""

import json
from uuid import uuid4

from app.adapters.qairline.environment import IsolatedQAirline, reset
from app.config import DATA_DIR, TargetProfile
from app.engine.reporting import read_report
from app.runs.manager import Manager


def main():
    directory = DATA_DIR / ("m3-smoke-" + uuid4().hex[:8])
    clock = "2026-11-27T00:00:00Z"
    results = {}
    with IsolatedQAirline(directory, clock) as env:
        profile_path = directory / "profiles" / f"{env.identifier}.json"
        profile = TargetProfile.load(profile_path)
        profile.request_budget = 250
        profile.time_budget_seconds = 120
        profile.max_cases = 40
        profile_path.write_text(profile.model_dump_json())
        manager = Manager(directory)
        generated = manager.enqueue(
            "qairline",
            env.identifier,
            suite={
                "operations": ["createBooking"],
                "max_cases": 30,
                "seed": 13,
                "reset_before_run": True,
            },
        )
        assert manager.work_once()
        report = read_report(directory, generated)
        assert {c["intent"] for c in report["cases"]} == {"valid", "invalid", "boundary"}
        assert all(c["verdict"] != "ERROR" for c in report["cases"]), report["reasons"]
        assert any(
            c["intent"] == "invalid" and c["verdict"] == "UNKNOWN" and c["attempt_ids"]
            for c in report["cases"]
        )
        missing = next(
            c
            for c in report["cases"]
            if c.get("plan", {}).get("intent_target", {}).get("selector")
            == {"location": "body", "field": "userID", "mutation": "missing"}
        )
        trace = next(
            t
            for t in missing["traces"]
            if t["request"]["url"].endswith("/api/bookings") and t["request"]["method"] == "POST"
        )
        assert "userID" not in trace["request"]["body"]
        assert trace["request"]["body"]["flightID"] == profile.fixtures["flight_id"]
        assert len(report["traces"]) == report["metrics"]["unique_attempts"]
        results["generated"] = {
            "run_id": generated,
            "cases": len(report["cases"]),
            "verdict": report["verdict"],
            "verdicts": report["metrics"]["verdict_counts"],
            "attempts": len(report["traces"]),
        }
        reset(directory, env.identifier, clock)
        negative = manager.enqueue(
            "qairline", env.identifier, scenario_id="booking-insufficient-seats"
        )
        assert manager.work_once()
        negative_report = read_report(directory, negative)
        action = next(t for t in negative_report["traces"] if t["request"]["method"] == "POST")
        assert action["response"]["status"] == 400
        assert negative_report["verdict"] == "UNKNOWN"
        assert len(negative_report["traces"]) == 5
        results["insufficient_seats"] = {
            "run_id": negative,
            "status": 400,
            "verdict": negative_report["verdict"],
        }
        # Controlled incompatible contract tests defect plumbing, not benchmark ground truth.
        doc = {
            "openapi": "3.0.0",
            "info": {"title": "Controlled contract fault", "version": "1"},
            "paths": {
                "/api/airports": {
                    "get": {
                        "operationId": "controlledAirportFault",
                        "responses": {
                            "200": {
                                "description": "fixture",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "required": ["airports"],
                                            "properties": {"airports": {"type": "integer"}},
                                        }
                                    }
                                },
                            }
                        },
                    }
                }
            },
        }
        saved = manager.upload_spec("controlled-fault.json", json.dumps(doc))
        original = manager.enqueue(
            saved["id"], env.identifier, suite={"reset_before_run": True, "seed": 9}
        )
        assert manager.work_once()
        assert read_report(directory, original)["defects"][0]["status"] == "candidate"
        replay_id = manager.replay(original)
        assert manager.work_once()
        replay = read_report(directory, replay_id)
        assert replay["defects"][0]["status"] == "confirmed"
        results["controlled_replay"] = {
            "original_run_id": original,
            "replay_run_id": replay_id,
            "status": "confirmed",
        }
    print(json.dumps({"directory": str(directory), **results}, indent=2))


if __name__ == "__main__":
    main()
