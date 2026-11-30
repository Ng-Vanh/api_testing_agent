import threading
import time

import httpx
import uvicorn

from app.config import TargetProfile
from app.contracts import RunManifest
from app.runs.suite import run_suite
from app.storage import Store


def test_second_api_runs_valid_invalid_and_boundary_without_qairline(tmp_path):
    import socket

    from fixtures.catalog_api import create_app

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    app = create_app()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.02)
        profile = TargetProfile(
            base_url=url,
            allowed_origins=[url],
            allowed_ips=["127.0.0.1"],
            allow_writes=True,
            probe_path="/health",
            request_budget=100,
            max_cases=40,
        )
        spec = tmp_path / "catalog.json"
        spec.write_text(httpx.get(url + "/openapi.json").text)
        directory = tmp_path / "data"
        Store(directory).save_run(
            RunManifest(run_id="catalog", spec_digest="fixture", base_url=url)
        )
        report = run_suite(
            spec, profile, {"operations": ["addProduct"], "max_cases": 40}, directory, "catalog"
        )
        assert report["metrics"]["case_count"] > 5
        assert {c["intent"] for c in report["cases"]} == {"valid", "invalid", "boundary"}
        assert any(t["response"]["status"] == 201 for t in report["traces"])
        assert any(t["response"]["status"] == 422 for t in report["traces"])
        assert report["metrics"]["verdict_counts"]["ERROR"] == 0
        assert all("QAirline" not in t["request"]["url"] for t in report["traces"])
        assert not list((directory / "environments").glob("*.json"))
    finally:
        server.should_exit = True
        thread.join(timeout=10)
