import json
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager

import httpx

from app.config import TargetProfile
from app.runs.manager import TOOL, Manager
from scripts.smoke_m2_ui import free_port, main, stop


@contextmanager
def catalog_service(directory):
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryFile() as log:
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
        try:
            for _ in range(100):
                try:
                    if httpx.get(url + "/health", timeout=1).status_code == 200:
                        break
                except httpx.HTTPError:
                    time.sleep(0.1)
            manager = Manager(directory)
            spec = manager.upload_spec("Independent Catalog", httpx.get(url + "/openapi.json").text)
            profile = TargetProfile(
                base_url=url,
                allowed_origins=[url],
                allowed_ips=["127.0.0.1"],
                probe_path="/health",
                allow_writes=True,
                case_plans={
                    "addProduct": json.loads(
                        (TOOL / "examples/catalog/create-read-delete.json").read_text()
                    )
                },
            )
            (directory / "profiles/catalog-local.json").write_text(profile.model_dump_json())
            yield {
                "APITEST_E2E_CATALOG_SPEC": spec["id"],
                "APITEST_E2E_CATALOG_PROFILE": "catalog-local",
            }
        finally:
            stop(process)


if __name__ == "__main__":
    main("m4", catalog_service)
