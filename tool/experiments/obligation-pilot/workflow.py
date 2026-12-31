"""Milestone B on QAirline, through the product service: propose, try, decide, run, replay.

Usage (from tool/backend):
  PYTHONPATH=. python ../experiments/obligation-pilot/workflow.py seats   # no model
  PYTHONPATH=. python ../experiments/obligation-pilot/workflow.py live    # calls the model

`seats` feeds three saved pilot proposals through a scripted provider, accepts the seat rule on
a correct QAirline, then replays it against the seeded `cancel-seats` fault.
`live` asks the configured model once and reports the review queue. Decisions made here are
scripted to exercise the workflow; they are not reviews.
"""

import collections
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from engine import REFERENCES, saved  # noqa: E402
from harness import REPO, fixtures  # noqa: E402

from app.adapters.qairline.environment import IsolatedQAirline  # noqa: E402
from app.generation.store import Library  # noqa: E402
from app.obligations.propose import read_items  # noqa: E402
from app.obligations.service import Execution, ObligationService, SetInput  # noqa: E402
from app.obligations.store import DecisionInput  # noqa: E402
from app.runtime.service import Runner  # noqa: E402

SPEC = REPO / "QAirline/specs/qairline_openapi.json"
SEATS = ["1:booking-cancel-restores-seats", "1:booking-decrements-seats", "1:booking-total-price"]


class Scripted:
    """Stands in for LLMClient with fixed proposals for the bookings group."""

    usage = {"calls": 1, "tokens": 0, "model": "scripted"}

    def complete(self, context, _parse, *, accept_truncated=False):
        named = {item["operation_id"] for item in context["focus"]}
        items = [saved()[key] for key in SEATS] if "createBooking" in named else []
        # The pilot let the model name fixtures freely; the product offers a fixed list.
        return read_items(
            json.dumps({"obligations": items}).replace("passenger1.id", "passenger.id")
        )


def expose(library, api, name):
    """Give the product a profile of an isolated environment, as an operator would."""
    folder = library.root / "environments"
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(api.directory / "profiles" / f"{api.identifier}.json", folder / f"{name}.json")


def prepare(directory, api, *, model=None):
    library = Library(directory)
    service = ObligationService(library, Runner(library), model=model)
    expose(library, api, "correct")
    spec = library.upload(SPEC.name, SPEC.read_text())["id"]
    use = {"llm_token_budget": 400_000} if model is None else {}
    request = SetInput(spec_id=spec, use_model=True, **use)
    key = service.store.create(spec, request.model_dump())["id"]
    work(service)
    needed = service.detail(key)["fixtures"]
    known = {**fixtures(api.manifest["base_url"]), **REFERENCES}
    execution = Execution(
        environment="correct",
        fixtures={name: known[name] for name in needed if name in known},
        max_requests=5000,
    )
    service.start_trial(key, execution)
    work(service)
    return service, key, execution


def work(service):
    assert service.work_once()


def seats():
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        with (
            IsolatedQAirline(directory) as correct,
            IsolatedQAirline(directory, mutant="cancel-seats") as broken,
        ):
            service, key, execution = prepare(directory, correct, model=lambda _: Scripted())
            expose(service.library, broken, "cancel-seats")
            rule = "booking-cancel-restores-seats"
            queue = service.queue(key)
            rejected = service.detail(key)["report"]["model"]["rejected"]
            assert not rejected, rejected
            member = next(m for g in queue["groups"] for m in g["members"] if m["id"] == rule)
            service.decide(
                key,
                DecisionInput(
                    items=[{"obligation_id": rule, "based_on": member["revision"]}],
                    decision="accepted",
                    reviewer="workflow script",
                    reason="Exercises the workflow; not a review",
                ),
            )
            first = service.start_run(key, execution)["id"]
            work(service)
            second = service.replay(first, "cancel-seats")["id"]
            work(service)
            runs = [service.run_detail(run) for run in (first, second)]
    result = {
        "trial": {"outcome": member["outcome"], "repeat": member["repeat"]},
        "correct": runs[0]["summary"],
        "cancel-seats": runs[1]["summary"],
        "changes": runs[1]["changes"],
        "checks_on_fault": [
            {k: a[k] for k in ("assertion_id", "verdict", "expected", "actual")}
            for a in runs[1]["results"][0]["assertions"]
        ],
    }
    print(json.dumps(result, ensure_ascii=False, indent=1))
    assert runs[0]["summary"] == {"PASS": 1} and runs[1]["summary"] == {"FAIL": 1}


def live():
    from dotenv import load_dotenv

    load_dotenv(REPO / "tool/backend/.env")
    started = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp, IsolatedQAirline(Path(tmp)) as correct:
        service, key, _ = prepare(Path(tmp), correct)
        detail, queue = service.detail(key), service.queue(key)
        raw = service.store.set(key)["report"]["raw"]
        obligations = service.store.obligations(key)
    groups = queue["groups"]
    summary = {
        "note": "One live round, development data only. Not independently reviewed.",
        "seconds": round(time.monotonic() - started),
        "sources": detail["sources"],
        "usage": detail["report"]["model"]["usage"],
        "rejected": [r["id"] for r in detail["report"]["model"]["rejected"]],
        "failed_groups": detail["report"]["model"]["failed_groups"],
        "fixtures": detail["fixtures"],
        "outcomes": detail["outcomes"],
        "obligations_with_result": sum(len(g["members"]) for g in groups),
        "groups": len(groups),
        "groups_by_rank": dict(collections.Counter(g["rank"] for g in groups)),
        "conflicts": [
            {
                "level": g["level"],
                "question": g["question"],
                "operation": g["operation_id"],
                "members": [f"{m['source']}: {m['title']}" for m in g["members"]],
            }
            for g in groups
            if g["outcome"] == "conflict"
        ],
        "mentions_seats": [
            d["obligation"]["id"]
            for d in obligations
            if d["source"] == "model" and "seatsAvailable" in json.dumps(d["obligation"]["checks"])
        ],
    }
    (HERE / "workflow-live.json").write_text(
        json.dumps({**summary, "raw": raw}, ensure_ascii=False, indent=1) + "\n"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    {"seats": seats, "live": live}[sys.argv[1]]()
