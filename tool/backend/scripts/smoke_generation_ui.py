"""Browser acceptance with a private library and a target-free, loopback-only stack."""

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
        env = {
            **os.environ,
            "APITEST_DATA_DIR": directory,
            "APITEST_SERVE_UI": "true",
            "APITEST_UI_ORIGIN": url,
            "APITEST_E2E_URL": url,
        }
        if shutil.which("google-chrome"):
            env.setdefault("CHROME_BIN", shutil.which("google-chrome"))
        for cmd in (
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
            [sys.executable, "-m", "app.worker"],
        ):
            proc = subprocess.Popen(cmd, env=env)
            cleanup.callback(proc.wait)
            cleanup.callback(proc.terminate)
        for _ in range(100):
            try:
                if httpx.get(url + "/health").json()["worker"]["active"]:
                    break
            except httpx.ConnectError:
                pass
            time.sleep(0.1)
        subprocess.run(
            ["npm", "run", "test:e2e", "--", "generation.spec.js"],
            cwd=frontend,
            env=env,
            check=True,
        )


if __name__ == "__main__":
    main()
