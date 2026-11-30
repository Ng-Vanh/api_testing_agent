import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.runs.manager import Manager
from app.storage.locking import ProcessLock


def manager_for(tmp_path, profile):
    directory = tmp_path / "profiles"
    directory.mkdir()
    (directory / "local.json").write_text(profile.model_dump_json())
    return Manager(tmp_path / "data", profiles_dir=directory)


def test_worker_lock_cannot_be_taken_twice(tmp_path):
    with ProcessLock(tmp_path / "worker.lock"):
        with pytest.raises(ValueError):
            with ProcessLock(tmp_path / "worker.lock"):
                pass
    with ProcessLock(tmp_path / "worker.lock"):
        pass


def test_api_enqueue_worker_report_restart_and_cancel(inventory, tmp_path):
    profile, endpoints, _ = inventory
    manager = manager_for(tmp_path, profile)
    app = create_app(manager)
    spec = {
        "openapi": "3.0.0",
        "info": {"title": "Local", "version": "1"},
        "paths": {
            "/state": {
                "get": {
                    "operationId": "state",
                    "responses": next(e for e in endpoints if e.operation_id == "state").responses,
                }
            }
        },
    }
    with TestClient(app, base_url="http://127.0.0.1") as client:
        saved = client.post(
            "/api/specs", json={"name": "test.json", "content": __import__("json").dumps(spec)}
        )
        assert saved.status_code == 201
        spec_id = saved.json()["id"]
        created = client.post(
            "/api/runs", json={"spec_id": spec_id, "profile_id": "local", "operation_id": "state"}
        )
        assert created.status_code == 202
        run_id = created.json()["run_id"]
        assert client.get(f"/api/runs/{run_id}").json()["run"]["status"] == "queued"
        assert manager.work_once()
        report = client.get(f"/api/runs/{run_id}/report")
        assert report.status_code == 200 and report.json()["verdict"] == "PASS"
        new = Manager(manager.directory, profiles_dir=manager.profiles_dir)
        assert new.detail(run_id)["run"]["status"] == "completed"
        pending = client.post(
            "/api/runs", json={"spec_id": spec_id, "profile_id": "local", "operation_id": "state"}
        ).json()
        assert client.post(f"/api/runs/{pending['run_id']}/cancel").status_code == 200
        assert manager.detail(pending["run_id"])["run"]["status"] == "cancelled"
        assert not manager.work_once()


def test_web_cannot_override_target_profile_or_read_paths(inventory, tmp_path):
    profile, _, _ = inventory
    app = create_app(manager_for(tmp_path, profile))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post(
            "/api/runs",
            json={
                "spec_id": "qairline",
                "profile_id": "local",
                "operation_id": "listAirports",
                "base_url": "http://evil.test",
            },
        )
        assert response.status_code == 422
        assert client.get("/api/runs/not-found").status_code == 404
        assert client.post("/api/specs", json={"name": "x", "content": "{}"}).status_code == 422
        assert (
            client.post(
                "/api/runs",
                json={
                    "spec_id": "qairline",
                    "profile_id": "../escape",
                    "operation_id": "listAirports",
                },
            ).status_code
            == 422
        )
        assert (
            client.post("/api/runs", headers={"Origin": "https://evil.test"}, json={}).status_code
            == 403
        )


def test_host_and_upload_size_boundaries(inventory, tmp_path):
    profile, _, _ = inventory
    with TestClient(
        create_app(manager_for(tmp_path, profile)), base_url="http://127.0.0.1"
    ) as client:
        assert client.get("/api/runs", headers={"Host": "evil.test"}).status_code == 400
        response = client.post(
            "/api/specs",
            content=b"x" * (6 * 1024 * 1024 + 1),
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 413


def test_running_job_is_recovered_after_worker_restart(inventory, tmp_path):
    import json

    from test_m2_scenario import plan

    profile, endpoints, state = inventory
    manager = manager_for(tmp_path, profile)
    # Reuse the fixture source specification by reconstructing its normalized operations.
    paths = {}
    for operation in endpoints:
        item = paths.setdefault(operation.path, {})
        item[operation.method.lower()] = {
            "operationId": operation.operation_id,
            "responses": operation.responses,
        }
        if "{id}" in operation.path:
            item["parameters"] = [
                {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}
            ]
    saved = manager.upload_spec(
        "inventory.json",
        json.dumps(
            {"openapi": "3.0.0", "info": {"title": "Inventory", "version": "1"}, "paths": paths}
        ),
    )
    run_id = manager.enqueue(saved["id"], "local", plan=plan())
    with manager.store.connect() as db:
        db.execute("UPDATE jobs SET status='running' WHERE run_id=?", (run_id,))
    manager.store.finish_run(run_id, "running")
    assert Manager(manager.directory, profiles_dir=manager.profiles_dir).work_once()
    assert manager.detail(run_id)["run"]["status"] == "completed"
    assert state["posts"] == 1
