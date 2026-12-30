"""Exercise a reviewed case, execution verdict and regression on an isolated API."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.generation.core import Options
from app.generation.review import ReviewInput
from app.generation.store import Library
from app.runtime.service import RunInput, Runner


def test_reviewed_suite_runs_and_detects_a_regression(tmp_path):
    class Handler(BaseHTTPRequestHandler):
        broken = False
        disconnect = False

        def do_GET(self):
            if self.disconnect and self.path == "/scores":
                self.close_connection = True
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"score":"bad"}' if self.broken else b'{"score":1}')

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        library = Library(tmp_path)
        directory = tmp_path / "environments"
        directory.mkdir()
        origin = f"http://127.0.0.1:{server.server_port}"
        (directory / "local.json").write_text(
            json.dumps(
                {
                    "base_url": origin,
                    "allowed_origins": [origin],
                    "allowed_ips": ["127.0.0.1"],
                }
            )
        )
        runner = Runner(library, directory=directory)
        response = {
            "description": "Score",
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["score"],
                        "properties": {"score": {"type": "integer"}},
                    }
                }
            },
        }
        spec = {
            "openapi": "3.1.0",
            "info": {"title": "Scores", "version": "1"},
            "paths": {"/scores": {"get": {"responses": {"200": response}}}},
        }
        spec_id = library.upload("score.json", json.dumps(spec))["id"]
        generated = library.enqueue(Options(spec_id=spec_id))["id"]
        assert library.work_once()
        case_id = library.detail(generated)["cases"][0]["case_id"]
        draft = runner.enqueue(RunInput(generation_id=generated, environment="local"))
        assert runner.work_once()
        assert runner.detail(draft["id"])["results"][0]["verdict"] == "UNKNOWN"
        library.approve_case(
            generated,
            case_id,
            ReviewInput(
                based_on=1,
                reviewer="QA",
                evidence="SCORE-01",
                status_code=200,
                media_type="application/json",
                response_schema=True,
            ),
        )
        run = runner.enqueue(RunInput(generation_id=generated, environment="local"))
        assert runner.work_once()
        result = runner.detail(run["id"])
        assert result["results"][0]["verdict"] == "PASS"
        assert result["results"][0]["trace"]["response"]["status"] == 200
        assert result["results"][0]["revision"] == 2
        library.approve_case(
            generated,
            case_id,
            ReviewInput(
                based_on=2,
                reviewer="QA",
                evidence="SCORE-02",
                status_code=204,
            ),
        )
        Handler.broken = True
        replay = runner.replay(run["id"], environment="local")
        assert runner.work_once()
        outcome = runner.detail(replay["id"])
        assert outcome["results"][0]["revision"] == 2
        assert outcome["results"][0]["verdict"] == "FAIL"
        assert outcome["changes"] == [
            {
                "case_id": case_id,
                "before": "PASS",
                "after": "FAIL",
                "assertions": ["schema"],
            }
        ]
        Handler.disconnect = True
        retry = runner.replay(run["id"], environment="local")
        assert runner.work_once()
        failed = runner.detail(retry["id"])["results"][0]
        assert failed["verdict"] == "ERROR"
        assert failed["trace"]["delivery"] == "delivery_unknown"

        (directory / "unseeded.json").write_text(
            json.dumps(
                {
                    "base_url": origin,
                    "allowed_origins": [origin],
                    "allowed_ips": ["127.0.0.1"],
                    "required_fixtures": ["seed"],
                }
            )
        )
        retry = runner.replay(run["id"], environment="unseeded")
        assert runner.work_once()
        blocked = runner.detail(retry["id"])["results"][0]
        assert blocked["verdict"] == "BLOCKED"
        assert blocked["trace"] is None
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_trace_masks_a_bearer_token_echo_in_unrelated_json_fields():
    from app.contracts import ConcreteRequest, ExecutionTrace
    from app.engine.execution.http_executor import public_trace

    token = "sample-fixture-token"
    trace = ExecutionTrace(
        run_id="run",
        case_id="case",
        step_id="get",
        attempt_id="attempt",
        request=ConcreteRequest(
            method="GET", url="http://127.0.0.1:5000", headers={"Authorization": f"Bearer {token}"}
        ),
        delivery="response_received",
        response={
            "status": 200,
            "headers": {"content-type": "application/json"},
            "body": json.dumps({"echo": token}),
        },
    )
    assert token not in json.dumps(public_trace(trace))


def test_profile_token_and_case_inputs_remain_separate_from_the_run_snapshot(tmp_path):
    from fastapi.testclient import TestClient

    from app.main import create_app

    token = "fixture-bearer-token"
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            authorization = self.headers.get("Authorization")
            seen.append((self.path, authorization))
            status = 200 if self.path == "/health" or authorization == f"Bearer {token}" else 401
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"echo": token}).encode())

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        target = f"http://127.0.0.1:{server.server_port}"
        client = TestClient(create_app(directory=tmp_path), base_url="http://localhost")
        profile = {
            "base_url": target,
            "probe_path": "/health",
            "auth_probe_path": "/private-health",
            "bearer_token": token,
        }
        route = "/api/testing/environments"
        checked = client.post(route + "/test", json=profile)
        assert checked.status_code == 200
        assert checked.json()["status_code"] == 200
        assert checked.json()["auth"] == "verified"
        assert seen == [("/health", None), ("/private-health", f"Bearer {token}")]
        saved = client.post(route, json={"name": "local", **profile})
        assert saved.status_code == 201 and saved.json()["auth_mode"] == "bearer"
        assert token not in saved.text and token not in client.get(route + "/local").text
        invalid = client.post(route + "/test", json={**profile, "bearer_token": [token]})
        assert invalid.status_code == 422 and token not in invalid.text
        without_secret = {key: value for key, value in profile.items() if key != "bearer_token"}
        edited = client.put(route + "/local", json=without_secret)
        assert edited.status_code == 200 and edited.json()["auth_mode"] == "bearer"
        moved = client.put(
            route + "/local", json={**without_secret, "base_url": "http://127.0.0.1:1"}
        )
        assert moved.status_code == 422

        library = Library(tmp_path)
        runner = Runner(library)
        schema = {
            "openapi": "3.0.3",
            "info": {"title": "Read objects", "version": "1"},
            "components": {"securitySchemes": {"login": {"type": "http", "scheme": "bearer"}}},
            "paths": {
                "/objects/{id}": {
                    "get": {
                        "operationId": "readObject",
                        "security": [{"login": []}],
                        "parameters": [
                            {
                                "name": "id",
                                "in": "path",
                                "required": True,
                                "schema": {"type": "integer"},
                            }
                        ],
                        "responses": {"200": {"description": "OK"}},
                    }
                }
            },
        }
        spec_id = library.upload("objects.json", json.dumps(schema))["id"]
        job = library.enqueue(Options(spec_id=spec_id, kinds=["valid"]))["id"]
        assert library.work_once()
        case_id = library.detail(job)["cases"][0]["case_id"]
        library.approve_case(
            job,
            case_id,
            ReviewInput(based_on=1, reviewer="QA", evidence="Object read", status_code=200),
        )
        request = {"generation_id": job, "environment": "local", "case_ids": [case_id]}
        invalid = client.post(
            "/api/testing/runs", json={**request, "inputs": {case_id: {"id": "71"}}}
        )
        assert invalid.status_code == 422
        queued = client.post("/api/testing/runs", json={**request, "inputs": {case_id: {"id": 71}}})
        assert queued.status_code == 202
        run_id = queued.json()["id"]
        assert runner.work_once()
        report = runner.detail(run_id)
        assert report["summary"] == {"PASS": 1}
        assert seen[-1] == ("/objects/71", f"Bearer {token}")
        assert token not in json.dumps(report)
        assert token not in json.dumps(runner._snapshot(run_id))
        replay = runner.replay(run_id, environment="local")
        assert runner.work_once()
        assert runner.detail(replay["id"])["summary"] == {"PASS": 1}
        assert seen[-1][0] == "/objects/71"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
