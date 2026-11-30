"""Cross-system acceptance without importing the QAirline adapter or connecting to MongoDB."""

import json
import socket
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

import httpx

from app.config import DATA_DIR, TargetProfile
from app.engine.reporting import read_report
from app.runs.manager import TOOL, Manager


def main():
    directory = DATA_DIR / ("m4-catalog-" + uuid4().hex[:8])
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    process = None
    with tempfile.TemporaryFile() as log:
        try:
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "fixtures.catalog_api:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                ],
                stdout=log,
                stderr=log,
            )
            for _ in range(100):
                try:
                    if httpx.get(url + "/health", timeout=1).status_code == 200:
                        break
                except httpx.HTTPError:
                    time.sleep(0.1)
            manager = Manager(directory)
            saved = manager.upload_spec(
                "independent-catalog.json", httpx.get(url + "/openapi.json").text
            )
            profiles = directory / "profiles"
            profiles.mkdir(parents=True, exist_ok=True)
            profile = TargetProfile(
                base_url=url,
                allowed_origins=[url],
                allowed_ips=["127.0.0.1"],
                probe_path="/health",
                allow_writes=True,
                max_cases=40,
                case_plans={
                    "addProduct": json.loads(
                        (TOOL / "examples/catalog/create-read-delete.json").read_text()
                    )
                },
            )
            (profiles / "catalog.json").write_text(profile.model_dump_json())
            run_id = manager.enqueue(
                saved["id"],
                "catalog",
                suite={"operations": ["addProduct"], "max_cases": 40, "seed": 17},
            )
            assert manager.work_once()
            report = read_report(directory, run_id)
            assert report["metrics"]["verdict_counts"]["ERROR"] == 0
            assert {c["intent"] for c in report["cases"]} == {"valid", "invalid", "boundary"}
            assert any(t["response"]["status"] == 422 for t in report["traces"])
            assert any(t["request"]["method"] == "DELETE" for t in report["traces"])
            assert httpx.get(url + "/products").json() == []
            assert not any(name.startswith("app.adapters.qairline") for name in sys.modules)
            result = {
                "directory": str(directory),
                "run_id": run_id,
                "case_count": report["metrics"]["case_count"],
                "verdict_counts": report["metrics"]["verdict_counts"],
                "qairline_adapter_imported": False,
                "mongodb_used": False,
                "integer_binding_and_cleanup": True,
            }
            (directory / "acceptance.json").write_text(json.dumps(result, indent=2))
            print(json.dumps(result, indent=2))
        finally:
            if process:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    main()
