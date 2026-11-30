"""Real QAirline reset/sequence/recovery acceptance smoke in a disposable environment."""

import json
from unittest.mock import patch
from urllib.request import urlopen
from uuid import uuid4

from app.adapters.qairline.environment import IsolatedQAirline, reset
from app.config import DATA_DIR
from app.engine.reporting import read_report
from app.runs.manager import Manager
from app.storage import Store


class Crash(BaseException):
    pass


def main():
    directory = DATA_DIR / ("m2-smoke-" + uuid4().hex[:8])
    results = {}
    with IsolatedQAirline(directory, "2026-11-27T00:00:00+00:00") as env:
        first = json.loads((directory / "environments" / f"{env.identifier}.json").read_text())[
            "seed"
        ]
        second = reset(directory, env.identifier, env.clock)
        assert first["snapshot_digest"] == second["snapshot_digest"]
        results["reset_reproducible"] = True
        manager = Manager(directory)
        run_id = manager.enqueue("qairline", env.identifier, scenario_id="booking-create-cancel")
        manager.work_once()
        report = read_report(directory, run_id)
        if report["verdict"] not in ("PASS", "UNKNOWN"):
            print(json.dumps(report, indent=2))
        assert report["verdict"] in ("PASS", "UNKNOWN"), report["verdict"]
        assert len(report["step_results"]) == 7 and len(report["traces"]) == 7
        assert (
            report["resources"]["flight_before.seats"] == report["resources"]["flight_after.seats"]
        )
        results["booking"] = {"run_id": run_id, "verdict": report["verdict"], "steps": 7}

        def count_bookings():
            with urlopen(env.manifest["base_url"] + "/api/bookings", timeout=5) as response:
                return len(json.load(response))

        baseline = count_bookings()
        original = Store.append

        # Crash exactly after the POST has committed but before its response event is saved.
        def lost_ack(store, rid, kind, identifier, payload):
            if (
                kind == "attempt"
                and identifier.endswith(".result")
                and payload["request"]["method"] == "POST"
            ):
                raise Crash()
            return original(store, rid, kind, identifier, payload)

        ambiguous = manager.enqueue("qairline", env.identifier, scenario_id="booking-create-cancel")
        try:
            with patch.object(Store, "append", lost_ack):
                manager.work_once()
        except Crash:
            pass
        assert count_bookings() == baseline + 1
        Manager(directory).work_once()
        recovered = read_report(directory, ambiguous)
        assert recovered["verdict"] == "ERROR" and count_bookings() == baseline + 1
        results["lost_ack"] = {"run_id": ambiguous, "verdict": "ERROR", "duplicate_post": False}
        reset(directory, env.identifier, env.clock)

        # A fully persisted POST step can be skipped while later read/cancel steps resume.
        def after_step(store, rid, kind, identifier, payload):
            result = original(store, rid, kind, identifier, payload)
            if kind == "step" and identifier == "create.outcome":
                raise Crash()
            return result

        resumed = manager.enqueue("qairline", env.identifier, scenario_id="booking-create-cancel")
        try:
            with patch.object(Store, "append", after_step):
                manager.work_once()
        except Crash:
            pass
        Manager(directory).work_once()
        restored = read_report(directory, resumed)
        assert restored["verdict"] in ("PASS", "UNKNOWN") and count_bookings() == baseline
        assert sum(t["request"]["method"] == "POST" for t in restored["traces"]) == 1
        results["resume"] = {"run_id": resumed, "duplicate_post": False}

        def cancel_after_create(store, rid, kind, identifier, payload):
            result = original(store, rid, kind, identifier, payload)
            if kind == "step" and identifier == "create.outcome":
                manager.cancel(rid)
            return result

        stopped = manager.enqueue("qairline", env.identifier, scenario_id="booking-create-cancel")
        with patch.object(Store, "append", cancel_after_create):
            manager.work_once()
        cancelled = read_report(directory, stopped)
        assert cancelled["run"]["status"] == "cancelled" and len(cancelled["traces"]) == 3
        assert count_bookings() == baseline + 1
        results["cancel"] = {"run_id": stopped, "preserved_traces": 3}
        final = reset(directory, env.identifier, env.clock)
        assert final["snapshot_digest"] == first["snapshot_digest"]
        results["report_directory"] = str(directory)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
