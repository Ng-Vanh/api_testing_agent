"""Browser acceptance with a private library and a target-free, loopback-only stack."""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path

import httpx


def main():
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    with tempfile.TemporaryDirectory() as directory, ExitStack() as cleanup:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            target_port = sock.getsockname()[1]
        target = f"http://127.0.0.1:{target_port}"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            faulty_port = sock.getsockname()[1]
        faulty = f"http://127.0.0.1:{faulty_port}"
        profiles = Path(directory) / "generation/environments"
        profiles.mkdir(parents=True)
        for name, origin in (("catalog-fixture", target), ("faulty-catalog", faulty)):
            (profiles / f"{name}.json").write_text(
                json.dumps(
                    {
                        "base_url": origin,
                        "allowed_origins": [origin],
                        "allowed_ips": ["127.0.0.1"],
                        "probe_path": "/health",
                        "allow_writes": True,
                    }
                )
            )
        env = {
            **os.environ,
            "APITEST_DATA_DIR": directory,
            "APITEST_SERVE_UI": "true",
            "APITEST_UI_ORIGIN": url,
            "APITEST_E2E_URL": url,
            "APITEST_E2E_CATALOG": target,
            "APITEST_RUNTIME_PROFILES_DIR": str(profiles),
        }
        if shutil.which("google-chrome"):
            env.setdefault("CHROME_BIN", shutil.which("google-chrome"))
        for cmd in (
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
            [sys.executable, "-m", "app.worker"],
            [
                sys.executable,
                "-m",
                "uvicorn",
                "fixtures.catalog_api:app",
                "--port",
                str(target_port),
            ],
            [
                sys.executable,
                "-m",
                "uvicorn",
                "fixtures.catalog_api:faulty",
                "--port",
                str(faulty_port),
            ],
        ):
            proc = subprocess.Popen(cmd, env=env)
            cleanup.callback(proc.wait)
            cleanup.callback(proc.terminate)
        for _ in range(100):
            try:
                if (
                    httpx.get(url + "/health").json()["worker"]["active"]
                    and httpx.get(target + "/health").is_success
                    and httpx.get(faulty + "/health").is_success
                ):
                    break
            except httpx.ConnectError:
                pass
            time.sleep(0.1)
        subprocess.run(
            ["npm", "run", "test:e2e", "--", "generation.spec.js", "obligations.spec.js"],
            cwd=frontend,
            env=env,
            check=True,
        )


if __name__ == "__main__":
    main()
