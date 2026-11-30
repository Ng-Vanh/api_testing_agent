import json

from fastapi.testclient import TestClient

from app.contracts import RunManifest
from app.main import create_app
from app.runs.manager import Manager
from app.runs.suite import run_suite
from app.storage import Store


def state_spec(tmp_path):
    document = {
        "openapi": "3.0.0",
        "info": {"title": "state", "version": "1"},
        "paths": {
            "/state": {
                "get": {
                    "operationId": "state",
                    "responses": {
                        "200": {
                            "description": "ok",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "required": ["remaining"],
                                        "properties": {"remaining": {"type": "integer"}},
                                    }
                                }
                            },
                        }
                    },
                }
            }
        },
    }
    path = tmp_path / "state.json"
    path.write_text(json.dumps(document))
    return path


def test_suite_real_http_generates_records_metrics_and_contract_defect(inventory, tmp_path):
    profile, _, state = inventory
    directory = tmp_path / "data"
    store = Store(directory)
    store.save_run(RunManifest(run_id="suite", spec_digest="x", base_url=profile.base_url, seed=4))
    state["remaining"] = "injected schema defect"
    report = run_suite(state_spec(tmp_path), profile, {}, directory, "suite")
    assert report["verdict"] == "FAIL"
    assert report["metrics"]["case_count"] == 1
    assert report["metrics"]["unique_attempts"] == len(report["traces"]) == 1
    assert report["coverage"]["executed"]
    assert len(report["defects"]) == 1
    assert report["defects"][0]["status"] == "candidate"
    assert report["metrics"]["benchmark_metrics"] is None


def test_suite_no_preflight_means_no_http_coverage(inventory, tmp_path):
    profile, _, _ = inventory
    profile.required_fixtures = ["missing"]
    directory = tmp_path / "data"
    Store(directory).save_run(
        RunManifest(run_id="blocked", spec_digest="x", base_url=profile.base_url)
    )
    result = run_suite(state_spec(tmp_path), profile, {}, directory, "blocked")
    assert result["verdict"] == "BLOCKED"
    assert not result["coverage"]["executed"] and not result["traces"]


def test_replay_marks_disappearing_defect_unreproduced_after_target_executes(inventory, tmp_path):
    profile, _, state = inventory
    directory = tmp_path / "data"
    store = Store(directory)
    spec = state_spec(tmp_path)
    for run_id in ("original", "replay"):
        store.save_run(
            RunManifest(run_id=run_id, spec_digest="same-spec", base_url=profile.base_url)
        )
    state["remaining"] = "controlled faulty response"
    original = run_suite(spec, profile, {}, directory, "original")
    assert original["defects"][0]["status"] == "candidate"
    # The controlled HTTP fixture is restored; production replay receives snapshot
    # evidence from the separately guarded environment-reset adapter.
    state["remaining"] = 10
    replay = run_suite(
        spec,
        profile,
        {},
        directory,
        "replay",
        replay={
            "source_run_id": "original",
            "defects": original["defects"],
            "initial_snapshot": "controlled-snapshot",
            "replay_snapshot": "controlled-snapshot",
        },
    )
    assert replay["verdict"] == "PASS"
    assert replay["defects"][0]["status"] == "unreproduced"
    assert replay["metrics"]["unique_attempts"] == 1


def test_replay_keeps_candidate_when_original_oracle_did_not_run(inventory, tmp_path):
    profile, _, state = inventory
    directory = tmp_path / "data"
    store = Store(directory)
    spec = state_spec(tmp_path)
    for run_id in ("original", "replay"):
        store.save_run(
            RunManifest(run_id=run_id, spec_digest="same-spec", base_url=profile.base_url)
        )
    state["remaining"] = "controlled schema violation"
    original = run_suite(spec, profile, {}, directory, "original")
    assert original["defects"][0]["check"] == "schema"
    # HTTP completed, but incompatible media type prevents the original JSON
    # schema oracle from executing. Absence of its signature is inconclusive.
    state["content_type"] = "text/plain"
    replay = run_suite(
        spec,
        profile,
        {},
        directory,
        "replay",
        replay={
            "source_run_id": "original",
            "defects": original["defects"],
            "initial_snapshot": "controlled-snapshot",
            "replay_snapshot": "controlled-snapshot",
        },
    )
    old = next(
        d for d in replay["defects"] if d["defect_id"] == original["defects"][0]["defect_id"]
    )
    assert old["status"] == "candidate"
    assert any(d["check"] == "content_type" for d in replay["defects"])


def test_suite_api_preview_queue_filter_data_and_export(inventory, tmp_path):
    profile, _, _ = inventory
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    (profiles / "local.json").write_text(profile.model_dump_json())
    manager = Manager(tmp_path / "data", profiles_dir=profiles)
    saved = manager.upload_spec("state.json", state_spec(tmp_path).read_text())
    body = {
        "spec_id": saved["id"],
        "profile_id": "local",
        "suite": {"operations": ["state"], "seed": 7},
    }
    with TestClient(create_app(manager), base_url="http://127.0.0.1") as client:
        preview = client.post("/api/preview", json=body)
        assert preview.status_code == 200 and preview.json()["initial_cases"][0]["ready"]
        run_id = client.post("/api/runs", json=body).json()["run_id"]
        assert manager.work_once()
        detail = client.get(f"/api/runs/{run_id}").json()
        report = client.get(f"/api/runs/{run_id}/report").json()
        assert detail["cases"][0]["verdict"] == "PASS"
        assert detail["coverage"] == report["coverage"]
        assert report["metrics"]["coverage_by_dimension"]["operation"]["executed"] == 1
        assert client.post(f"/api/runs/{run_id}/replay").status_code == 422
        assert client.get(f"/api/runs/{run_id}/report.md").text.startswith("# API Testing Report")
        body["suite"]["operations"] = ["missing"]
        assert client.post("/api/runs", json=body).status_code == 422


def test_valid_repair_preserves_original_and_is_bounded(inventory, tmp_path):
    profile, _, _ = inventory
    # Initial request violates the contract; only explicit alternatives can repair it.
    profile.request_templates = {"state": {"query": {"required": "bad-type"}}}
    profile.repair_templates = {"state": [{"query": {"required": 2}}]}
    path = state_spec(tmp_path)
    doc = json.loads(path.read_text())
    doc["paths"]["/state"]["get"]["parameters"] = [
        {"name": "required", "in": "query", "required": True, "schema": {"type": "integer"}}
    ]
    path.write_text(json.dumps(doc))
    directory = tmp_path / "data"
    Store(directory).save_run(
        RunManifest(run_id="repair", spec_digest="x", base_url=profile.base_url)
    )
    result = run_suite(path, profile, {"max_cases": 2}, directory, "repair")
    assert result["cases"][0]["verdict"] == "BLOCKED"
    assert result["cases"][1]["repair_count"] == 1
    assert result["cases"][1]["parent_case_id"] == result["cases"][0]["case_id"]
    assert any(d["action"] == "repair_data" for d in result["decisions"])
    assert result["metrics"]["case_count"] == 2


def test_legacy_single_case_is_not_reported_as_generated_suite(tmp_path):
    from app.runs.suite import latest_cases

    store = Store(tmp_path)
    store.save_run(RunManifest(run_id="legacy", spec_digest="x", base_url="http://localhost"))
    store.append("legacy", "case", "c", {"case_id": "c", "objective": {"target_id": "old"}})
    assert latest_cases(store, "legacy") == []


def test_crash_after_case_completion_rebuilds_coverage_without_another_request(
    inventory, tmp_path, monkeypatch
):
    import pytest

    profile, _, _ = inventory
    directory = tmp_path / "data"
    store = Store(directory)
    store.save_run(RunManifest(run_id="resume", spec_digest="x", base_url=profile.base_url))
    original = Store.append

    class WorkerCrash(BaseException):
        pass

    def crash(self, run_id, kind, key, payload):
        if kind == "coverage":
            raise WorkerCrash()
        return original(self, run_id, kind, key, payload)

    monkeypatch.setattr(Store, "append", crash)
    spec = state_spec(tmp_path)
    with pytest.raises(WorkerCrash):
        run_suite(spec, profile, {}, directory, "resume")
    monkeypatch.setattr(Store, "append", original)
    report = run_suite(spec, profile, {}, directory, "resume")
    assert report["coverage"]["executed"]
    assert report["metrics"]["unique_attempts"] == 1


def test_unrelated_approved_rule_cannot_approve_negative_intent(inventory, tmp_path):
    from app.contracts import BusinessRule
    from app.engine.coverage.targets import targets_for
    from app.engine.execution.scenario_executor import execute_scenario
    from app.engine.generation.case_generator import generate_case

    profile, endpoints, _ = inventory
    endpoint = next(e for e in endpoints if e.operation_id == "createItem")
    endpoint.request_body = {
        "required": True,
        "content": {
            "application/json": {
                "schema": {
                    "type": "object",
                    "required": ["count"],
                    "properties": {"count": {"type": "integer", "enum": [1, 2]}},
                }
            }
        },
    }
    profile.business_rules = [
        BusinessRule(
            rule_id="echo-count",
            operation_id="createItem",
            kind="compare",
            source="controlled fixture echo rule",
            review="approved",
            reviewer="fixture author",
            evidence="HTTP fixture",
            parameters={"left": {"response": "/count"}, "right": {"request": "/body/count"}},
        )
    ]
    target = next(t for t in targets_for([endpoint]) if t.selector.get("mutation") == "enum")
    plan = generate_case(target, endpoint, profile)["plan"]
    store = Store(tmp_path / "data")
    store.save_run(RunManifest(run_id="negative", spec_digest="x", base_url=profile.base_url))
    outcome = execute_scenario(plan, [endpoint], profile, store, "negative")
    assert outcome["verdict"] == "UNKNOWN"
    assert any(a["assertion_id"].endswith(".negative_oracle") for a in outcome["assertions"])


def test_status_oracle_cannot_report_defect_when_http_delivery_is_unknown(tmp_path, monkeypatch):
    from test_m3_generation import endpoint

    from app.config import TargetProfile
    from app.contracts import (
        AssertionSpec,
        ConcreteRequest,
        ExecutionPlan,
        ExecutionTrace,
        Oracle,
        PlanStep,
    )
    from app.engine.execution.scenario_executor import execute_scenario

    profile = TargetProfile(
        base_url="http://127.0.0.1:5000",
        allowed_origins=["http://127.0.0.1:5000"],
        allowed_ips=["127.0.0.1"],
        allow_writes=True,
    )
    plan = ExecutionPlan(
        case_id="c",
        steps=[
            PlanStep(
                step_id="action",
                role="action",
                operation_id="createWidget",
                assertions=[
                    AssertionSpec(
                        assertion_id="expected-status",
                        kind="status",
                        expected=[201],
                        oracle=Oracle(basis="contract", source="controlled contract"),
                    )
                ],
            )
        ],
    )
    trace = ExecutionTrace(
        run_id="r",
        case_id="c",
        step_id="action",
        attempt_id="a",
        request=ConcreteRequest(method="POST", url=profile.base_url),
        delivery="delivery_unknown",
        error="Timeout",
    )
    monkeypatch.setattr("app.engine.execution.scenario_executor.execute", lambda *a, **k: trace)
    store = Store(tmp_path)
    store.save_run(RunManifest(run_id="r", spec_digest="x", base_url=profile.base_url))
    outcome = execute_scenario(plan, [endpoint()], profile, store, "r")
    assert outcome["verdict"] == "ERROR"
    assert not any(a["verdict"] == "FAIL" for a in outcome["assertions"])
