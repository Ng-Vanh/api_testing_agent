import ast
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_m3_suite import state_spec

from app.benchmark.catalog import load_catalog
from app.benchmark.experiments import summarize
from app.benchmark.review import approve
from app.benchmark.service import evaluate_run
from app.main import create_app
from app.runs.manager import Manager


def catalog_at(root):
    folder = root / "datasets/state"
    folder.mkdir(parents=True)
    item = {
        "id": "state.valid",
        "operation_id": "state",
        "category": "valid",
        "readiness": "ready",
        "coverage_target": {
            "preconditions": [],
            "request_predicates": [{"kind": "valid_request", "scope": "operation_schema"}],
            "evidence_required": ["request", "response"],
        },
        "expected": {"status": [200], "assertions": []},
        "oracle": {"review": "draft"},
    }
    (folder / "state.json").write_text(
        json.dumps(
            {
                "operation": {
                    "operationId": "state",
                    "method": "GET",
                    "path": "/state",
                    "scope": "core",
                },
                "obligations": [item],
            }
        )
    )
    return root


def test_review_rejects_self_approval_stale_evidence_and_preserves_failed_oracle(tmp_path):
    root = catalog_at(tmp_path / "catalog")
    item = load_catalog(root)[0]
    evidence = tmp_path / "evidence.json"
    evidence.write_text(
        json.dumps(
            {
                "id": item["id"],
                "sample_sha256": item["_digest"],
                "observation": "FAIL",
                "trace": {"response": {"status": 500}},
            }
        )
    )
    with pytest.raises(ValueError, match="author"):
        approve(
            root,
            item["id"],
            reviewer="Codex",
            evidence_path=evidence,
            authority="fixture contract",
            rationale="review",
        )
    assert load_catalog(root)[0]["oracle"]["review"] == "draft"
    result = approve(
        root,
        item["id"],
        reviewer="Independent fixture reviewer",
        evidence_path=evidence,
        authority="fixture contract",
        rationale="expected is authoritative despite failing implementation",
    )
    assert result["review"] == "approved"
    with pytest.raises(ValueError, match="current benchmark"):
        approve(
            root,
            item["id"],
            reviewer="Independent fixture reviewer",
            evidence_path=evidence,
            authority="fixture contract",
            rationale="review",
        )


def test_evaluation_api_is_post_run_integrity_checked_and_missing_llm_is_explicit(
    inventory, tmp_path, monkeypatch
):
    monkeypatch.delenv("APITEST_LLM_MODEL", raising=False)
    root = catalog_at(tmp_path / "catalog")
    monkeypatch.setenv("APITEST_BENCHMARK_DIR", str(root))
    profile, _, _ = inventory
    directory = tmp_path / "data"
    profiles = directory / "profiles"
    profiles.mkdir(parents=True)
    (profiles / "local.json").write_text(profile.model_dump_json())
    manager = Manager(directory)
    saved = manager.upload_spec("state.json", state_spec(tmp_path).read_text())
    with TestClient(create_app(manager), base_url="http://127.0.0.1") as client:
        assert not client.get("/api/capabilities").json()["llm"]["configured"]
        denied = client.post(
            "/api/runs",
            json={
                "spec_id": saved["id"],
                "profile_id": "local",
                "suite": {"mode": "agent-assisted"},
            },
        )
        assert denied.status_code == 422
        run_id = manager.enqueue(saved["id"], "local", suite={"max_cases": 1})
        assert client.post(f"/api/runs/{run_id}/evaluate").status_code == 409
        manager.work_once()
        result = client.post(f"/api/runs/{run_id}/evaluate").json()
        assert result["catalog"]["approved_ready"] == 0
        assert result["metrics"]["Response Validation Accuracy"]["value"] is None
        assert client.get(f"/api/runs/{run_id}/evaluation").json() == result
        changed_spec = tmp_path / "different-spec.json"
        changed_spec.write_text("{}")
        with pytest.raises(ValueError, match="immutable run specification"):
            evaluate_run(directory, run_id, spec_path=changed_spec, catalog_root=root)
        marker = json.loads((directory / "evaluations" / run_id / "latest.json").read_text())
        (directory / "evaluations" / run_id / marker["artifact"]).write_text("{}")
        assert client.get(f"/api/runs/{run_id}/evaluation").status_code == 409


def test_experiment_summary_does_not_fabricate_unavailable_model_results():
    rows = [
        {
            "target": "api",
            "mode": "schema-only",
            "seed": seed,
            "status": "executed",
            "evaluation": {"metrics": {"Testing Time": {"value": seed}}},
        }
        for seed in (1, 2, 3)
    ]
    rows.append(
        {
            "target": "api",
            "mode": "agent-assisted",
            "seed": 1,
            "status": "unavailable",
            "reason": "no model",
        }
    )
    summary = summarize(rows)
    assert not summary["comparison_complete"]
    baseline = next(g for g in summary["groups"] if g["mode"] == "schema-only")
    assert baseline["metrics"]["Testing Time"]["median"] == 2
    assert baseline["three_repetitions_available"]


def test_one_baseline_or_unlabelled_runs_cannot_complete_comparison():
    rows = [
        {
            "target": "api",
            "mode": mode,
            "seed": seed,
            "status": "executed",
            "evaluation": {"metrics": {"Testing Time": {"value": 1.0}}},
        }
        for mode in ("schema-only", "one-shot-llm", "agent-assisted")
        for seed in (7, 13, 29)
    ]
    assert not summarize(rows[:3])["comparison_complete"]
    assert not summarize(rows)["comparison_complete"]
    for row in rows:
        row["evaluation"]["metrics"].update(
            {
                name: {"value": 1.0}
                for name in (
                    "API Endpoint Coverage",
                    "Test Case Validity",
                    "Response Validation Accuracy",
                    "Defect Detection Rate",
                )
            }
        )
    assert summarize(rows)["comparison_complete"]


def test_approved_definition_cannot_change_silently(tmp_path):
    root = catalog_at(tmp_path / "catalog")
    item = load_catalog(root)[0]
    evidence = tmp_path / "evidence.json"
    evidence.write_text(
        json.dumps(
            {
                "id": item["id"],
                "sample_sha256": item["_digest"],
                "observation": "PASS",
                "trace": {"response": {"status": 200}},
            }
        )
    )
    approve(
        root,
        item["id"],
        reviewer="Independent fixture reviewer",
        evidence_path=evidence,
        authority="fixture specification",
        rationale="verified independent policy",
    )
    path = root / item["_file"]
    document = json.loads(path.read_text())
    document["obligations"][0]["expected"]["status"] = [201]
    path.write_text(json.dumps(document))
    with pytest.raises(ValueError, match="definition changed"):
        load_catalog(root)


def test_engine_cannot_import_benchmark_grading_labels():
    root = Path(__file__).resolve().parents[1] / "app"
    for folder in ("engine", "orchestration", "runs", "adapters"):
        for path in (root / folder).rglob("*.py"):
            tree = ast.parse(path.read_text())
            imports = [
                node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
            ]
            imports.extend(
                alias.name
                for node in ast.walk(tree)
                if isinstance(node, ast.Import)
                for alias in node.names
            )
            assert not any(name.startswith("app.benchmark") for name in imports), path
