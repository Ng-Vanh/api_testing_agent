import csv
import io
import json
import socket
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.generation.store import Library
from app.main import create_app
from fixtures.catalog_api import app as catalog


@pytest.mark.parametrize("source", ["airline", "catalog", "inventory"])
def test_generate_without_target(tmp_path, monkeypatch, source):
    def forbid(*args, **kwargs):
        pytest.fail("Generation attempted an outbound connection")

    monkeypatch.setattr(socket.socket, "connect", forbid)
    api = TestClient(create_app(directory=tmp_path), base_url="http://localhost")
    if source == "airline":
        content = (
            Path(__file__).resolve().parents[3] / "QAirline/specs/qairline_openapi.json"
        ).read_text()
    elif source == "catalog":
        content = json.dumps(catalog.openapi())
    else:
        content = json.dumps(
            {
                "openapi": "3.0.3",
                "info": {"title": "Inventory", "version": "1"},
                "paths": {
                    "/widgets/{key}": {
                        "get": {
                            "operationId": "readWidget",
                            "parameters": [
                                {
                                    "in": "path",
                                    "name": "key",
                                    "required": True,
                                    "schema": {"type": "integer"},
                                }
                            ],
                            "responses": {"200": {"description": "documented"}},
                        }
                    }
                },
            }
        )
    assert api.get("/api/specs").json() == []
    spec = api.post("/api/specs", json={"name": "upload", "content": content}).json()["id"]
    options = {"spec_id": spec, "max_cases": 100}
    preview = api.post("/api/generation-plan", json=options).json()["targets"]
    job = api.post("/api/generations", json=options).json()["id"]
    assert Library(tmp_path).work_once()
    suite = api.get(f"/api/generations/{job}").json()
    assert suite["status"] == "completed", suite
    cases = suite["cases"]
    assert [c["case_id"] for c in cases] == [t["target_id"] for t in preview]
    assert any(c["readiness"] != "unsupported" for c in cases)
    for fmt in ("json", "csv", "postman"):
        res = api.get(f"/api/generations/{job}/export", params={"format": fmt})
        assert res.status_code == 200
        if fmt == "csv":
            assert len(list(csv.DictReader(io.StringIO(res.text)))) == len(cases)
        if fmt == "postman":
            assert res.json()["item"]
    if source == "inventory":
        assert cases[0]["variables"] == {"key": "integer"}
