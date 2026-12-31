"""The whole workflow over HTTP: propose, try, review, run, fix the API, run again."""

import json
import threading
import time

import pytest
import uvicorn
from fastapi.testclient import TestClient
from test_obligation_propose import Provider, obligation, spec
from test_obligation_templates import shop

from app.generation.store import Library
from app.main import create_app
from app.obligations.service import ObligationService
from app.runtime.service import Runner


class Target:
    """The shop from the template tests, replaceable while its address stays the same."""

    def __init__(self, app):
        self.app = app
        self.server = uvicorn.Server(uvicorn.Config(self, port=0, log_level="error"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    async def __call__(self, scope, receive, send):
        await self.app(scope, receive, send)

    def __enter__(self):
        self.thread.start()
        while not self.server.started:
            time.sleep(0.01)
        port = self.server.servers[0].sockets[0].getsockname()[1]
        self.origin = f"http://127.0.0.1:{port}"
        return self

    def __exit__(self, *_args):
        self.server.should_exit = True
        self.thread.join()


class Studio:
    def __init__(self, directory, target):
        self.directory = directory
        profiles = directory / "generation/environments"
        profiles.mkdir(parents=True)
        profile = {
            "base_url": target.origin,
            "allowed_origins": [target.origin],
            "allowed_ips": ["127.0.0.1"],
            "probe_path": "/openapi.json",
            "allow_writes": True,
        }
        (profiles / "shop.json").write_text(json.dumps(profile))
        self.http = TestClient(create_app(directory=directory), base_url="http://localhost")
        library = Library(directory)
        self.worker = ObligationService(library, Runner(library))
        document = json.dumps(target.app.openapi())
        self.spec = self.post("/api/specs", name="shop.json", content=document)["id"]

    def get(self, path, status=200):
        response = self.http.get(path)
        assert response.status_code == status, response.text
        return response.json()

    def post(self, path, *, expect=None, **body):
        response = self.http.post(path, json=body)
        assert response.status_code == (expect or response.status_code), response.text
        if not expect:
            assert response.is_success, response.text
        return response.json()

    def tried(self, **execution):
        key = self.post("/api/obligations/sets", spec_id=self.spec)["id"]
        assert self.worker.work_once()
        settings = {"environment": "shop", "fixtures": {"warehouse.id": "w1"}} | execution
        self.post(f"/api/obligations/sets/{key}/trial", **settings)
        assert self.worker.work_once()
        return key

    def decide(self, key, members, decision="accepted", expect=None, **extra):
        items = [{"obligation_id": m["id"], "based_on": m["revision"]} for m in members]
        answer = {"items": items, "decision": decision, "reviewer": "QA", "reason": "Quy tắc 1"}
        return self.post(f"/api/obligations/sets/{key}/decisions", expect=expect, **answer | extra)


@pytest.fixture
def target():
    with Target(shop("lost-update")) as running:
        yield running


@pytest.fixture
def studio(tmp_path, target):
    return Studio(tmp_path, target)


def members(queue, outcome):
    return [m for g in queue["groups"] if g["outcome"] == outcome for m in g["members"]]


def test_from_proposal_to_regression(studio, target):
    key = studio.post("/api/obligations/sets", spec_id=studio.spec)["id"]
    base = f"/api/obligations/sets/{key}"
    studio.post(base + "/trial", expect=422, environment="shop")  # Not proposed yet.
    assert studio.worker.work_once()
    proposed = studio.get(base)
    assert (proposed["stage"], proposed["status"]) == ("propose", "done")
    assert proposed["fixtures"] == ["warehouse.id"]
    assert proposed["sources"] == {"rule": proposed["total"]}

    execution = {"environment": "shop", "fixtures": {"warehouse.id": "w1"}}
    studio.post(base + "/trial", **execution)
    studio.post(base + "/trial", expect=422, **execution)  # Already queued.
    assert studio.worker.work_once()
    ready = studio.get(base)
    assert (ready["stage"], ready["status"], ready["tried"]) == ("trial", "done", ready["total"])

    queue = studio.get(base + "/queue")
    assert queue["groups"][0]["outcome"] == "conflict"
    (conflict,) = members(queue, "conflict")
    assert conflict["id"].endswith("read-back")
    violated = [c for c in conflict["checks"] if c["outcome"] == "violated"]
    assert violated[0]["expected"] and violated[0]["actual"]
    assert "PASS" not in json.dumps(queue) and "FAIL" not in json.dumps(queue)

    studio.post(base + "/runs", expect=422, **execution)  # Nothing accepted yet.
    studio.decide(key, [conflict], seconds=12.5)
    kept = members(queue, "consistent")
    studio.decide(key, kept[:2], seconds=4)
    studio.decide(key, kept[2:3], "rejected")
    review = studio.get(base + "/queue")["review"]
    assert review == {
        "answers": 3,
        "seconds": 16.5,
        "decisions": {"accepted": 3, "rejected": 1},
    }

    run = studio.post(base + "/runs", **execution)["id"]
    assert studio.worker.work_once()
    first = studio.get(f"/api/obligations/runs/{run}")
    assert (first["status"], first["summary"]) == ("done", {"PASS": 2, "FAIL": 1})
    failed = next(r for r in first["results"] if r["verdict"] == "FAIL")
    assert failed["obligation_id"] == conflict["id"]
    broken = [a["assertion_id"] for a in failed["assertions"] if a["verdict"] == "FAIL"]
    assert broken == ["3.compare"]
    assert "người duyệt=QA" in failed["assertions"][0]["oracle"]["source"]

    # A later change of mind does not alter what the replay compares.
    again = members(studio.get(base + "/queue"), "conflict")
    studio.decide(key, again, "spec_gap")
    target.app = shop()
    replay = studio.post(f"/api/obligations/runs/{run}/replay", environment="shop")["id"]
    assert studio.worker.work_once()
    second = studio.get(f"/api/obligations/runs/{replay}")
    assert second["summary"] == {"PASS": 3}
    assert second["changes"] == [
        {
            "obligation_id": conflict["id"],
            "before": "FAIL",
            "after": "PASS",
            "assertions": ["3.compare"],
        }
    ]
    assert len(studio.get(base + "/runs")) == 2


def test_the_second_reviewer_must_reload(studio):
    key = studio.tried()
    queue = studio.get(f"/api/obligations/sets/{key}/queue")
    group = members(queue, "consistent")[:2]
    studio.decide(key, group[:1])
    # The whole answer is refused, including the member nobody had touched.
    studio.decide(key, group, "rejected", expect=409)
    queue = studio.get(f"/api/obligations/sets/{key}/queue")
    current = {m["id"]: m for m in members(queue, "consistent")}
    assert current[group[0]["id"]]["decision"]["decision"] == "accepted"
    assert current[group[1]["id"]]["decision"] is None

    studio.decide(key, [current[group[0]["id"]]], "deferred")
    detail = studio.get(f"/api/obligations/sets/{key}/obligations/{group[0]['id']}")
    assert [d["decision"] for d in detail["decisions"]] == ["accepted", "deferred"]
    assert detail["trial"]["runs"][0]["traces"]


@pytest.mark.parametrize("decision", ["rejected", "spec_gap", "bad_data", "deferred"])
def test_only_accepted_obligations_are_run(studio, decision):
    key = studio.tried()
    queue = studio.get(f"/api/obligations/sets/{key}/queue")
    studio.decide(key, members(queue, "consistent"), decision)
    studio.post(f"/api/obligations/sets/{key}/runs", expect=422, environment="shop")


def test_what_did_not_run_waits_and_cannot_be_accepted(studio):
    key = studio.tried(fixtures={})
    queue = studio.get(f"/api/obligations/sets/{key}/queue")
    blocked = [m for m in queue["waiting"] if "warehouse.id" in m["reason"]]
    assert blocked
    studio.decide(key, blocked[:1], expect=422)
    studio.decide(key, blocked[:1], "bad_data")


def test_input_limits(studio):
    key = studio.tried()
    base = f"/api/obligations/sets/{key}"
    studio.post(base + "/trial", expect=404, environment="nowhere")
    studio.post(base + "/trial", expect=422, environment="shop", fixtures={"user.password": "x"})
    studio.post(base + "/trial", expect=422, environment="shop", max_requests=5001)
    studio.get("/api/obligations/sets/unknown", status=404)
    queue = studio.get(base + "/queue")
    member = members(queue, "consistent")[0]
    studio.decide(key, [member], reason=" ", expect=422)
    studio.decide(key, [member, member], expect=422)
    studio.decide(key, [member], seconds=-1, expect=422)
    studio.decide(key, [{"id": "stranger", "revision": 0}], expect=422)


def test_request_limit_leaves_the_rest_untried_but_visible(studio):
    key = studio.tried(max_requests=8)
    detail = studio.get(f"/api/obligations/sets/{key}")
    assert detail["status"] == "done"
    assert detail["outcomes"]["not_run"] > 0
    queue = studio.get(f"/api/obligations/sets/{key}/queue")
    assert any("ngân sách" in m["reason"] for m in queue["waiting"])


def test_interrupted_work_is_reported_and_can_be_retried(studio):
    key = studio.tried()
    execution = {"environment": "shop", "fixtures": {"warehouse.id": "w1"}}
    studio.post(f"/api/obligations/sets/{key}/trial", **execution)
    studio.worker.store.claim()  # The worker stops here.
    assert not studio.worker.work_once()
    detail = studio.get(f"/api/obligations/sets/{key}")
    assert (detail["status"], detail["error"]) == ("error", "Worker interrupted")
    studio.post(f"/api/obligations/sets/{key}/trial", **execution)
    assert studio.worker.work_once()
    assert studio.get(f"/api/obligations/sets/{key}")["status"] == "done"


def test_model_proposals_join_the_rules_without_exposing_replies(tmp_path, monkeypatch):
    library = Library(tmp_path)
    refused = obligation("refused", steps=[])
    provider = Provider(monkeypatch, {"first": [obligation(), refused]})
    service = ObligationService(library, Runner(library), model=lambda options: provider.client)
    monkeypatch.setenv("APITEST_LLM_MODEL", "scripted")
    monkeypatch.setenv("APITEST_LLM_API_KEY", "private-key")
    identifier = library.upload("library.json", json.dumps(spec()))["id"]
    http = TestClient(create_app(directory=tmp_path), base_url="http://localhost")
    created = http.post("/api/obligations/sets", json={"spec_id": identifier, "use_model": True})
    key = created.json()["id"]
    assert service.work_once()
    detail = http.get(f"/api/obligations/sets/{key}").json()
    assert detail["sources"]["model"] == 1 and detail["sources"]["rule"] >= 1
    assert "book.id" in detail["fixtures"]
    assert [r["id"] for r in detail["report"]["model"]["rejected"]] == ["refused"]
    assert "raw" not in detail["report"]
    assert service.store.set(key)["report"]["raw"]["loans"]["first"]
    assert "private-key" not in json.dumps(service.store.set(key))


def test_model_mode_needs_configuration(tmp_path, monkeypatch):
    monkeypatch.delenv("APITEST_LLM_MODEL", raising=False)
    http = TestClient(create_app(directory=tmp_path), base_url="http://localhost")
    library = Library(tmp_path)
    identifier = library.upload("library.json", json.dumps(spec()))["id"]
    body = {"spec_id": identifier, "use_model": True}
    assert http.post("/api/obligations/sets", json=body).status_code == 422
