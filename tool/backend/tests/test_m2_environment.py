import json

import pytest
from test_foundation import SPEC

from app.adapters.qairline.environment import verified_uri
from app.engine.dependency import dependency_edges
from app.engine.spec import analyze


def test_reset_refuses_ordinary_or_mismatched_mongo(monkeypatch):
    identifier = "qairline-0123456789ab"
    manifest = {"id": identifier, "container": "apitesting-" + identifier}
    details = {
        "Config": {"Labels": {"apitesting.owner": "someone-else"}},
        "NetworkSettings": {"Ports": {"27017/tcp": [{"HostIp": "127.0.0.1", "HostPort": "35001"}]}},
    }
    monkeypatch.setattr("subprocess.check_output", lambda *a, **k: json.dumps([details]))
    with pytest.raises(ValueError, match="ownership"):
        verified_uri(manifest)
    details["Config"]["Labels"] = {
        "apitesting.owner": "api-testing-tool",
        "apitesting.environment": identifier,
    }
    assert verified_uri(manifest) == "mongodb://127.0.0.1:35001/qairline"
    with pytest.raises(ValueError, match="differs"):
        verified_uri({**manifest, "mongo_uri": "mongodb://127.0.0.1:27017/qairline"})
    details["NetworkSettings"]["Ports"]["27017/tcp"][0]["HostPort"] = "27017"
    with pytest.raises(ValueError, match="default"):
        verified_uri(manifest)


def test_dependency_candidates_have_provenance_and_do_not_force_guards():
    endpoints = analyze(SPEC)
    edges = dependency_edges(endpoints)
    assert any(e["producer"] == "createFlight" and e["consumer"] == "createBooking" for e in edges)
    assert all(e["source"] == "heuristic" and e["provenance"] for e in edges)
