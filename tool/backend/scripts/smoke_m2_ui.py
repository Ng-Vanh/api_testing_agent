"""Launch isolated QAirline, API, worker and Vite; run real-browser acceptance checks."""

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
from urllib.request import urlopen
from uuid import uuid4

from app.adapters.qairline.environment import IsolatedQAirline
from app.config import DATA_DIR

TOOL = Path(__file__).resolve().parents[2]


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def stop(process):
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main(milestone="m2", extra_setup=None):
    directory = DATA_DIR / (milestone + "-browser-" + uuid4().hex[:8])
    api_port, ui_port = free_port(), free_port()
    children = []
    with (
        IsolatedQAirline(directory) as environment,
        tempfile.TemporaryFile() as log,
        ExitStack() as extras,
    ):
        env = {
            **os.environ,
            "APITEST_DATA_DIR": str(directory),
            "APITEST_BACKEND_URL": f"http://127.0.0.1:{api_port}",
            "APITEST_E2E_URL": f"http://127.0.0.1:{ui_port}",
            "APITEST_E2E_PROFILE": environment.identifier,
            "APITEST_UI_ORIGIN": f"http://127.0.0.1:{ui_port}",
            "CHROME_BIN": os.getenv("CHROME_BIN") or shutil.which("google-chrome") or "",
        }
        if extra_setup:
            env.update(extras.enter_context(extra_setup(directory)))
        node, npm = shutil.which("node"), shutil.which("npm")
        vite = TOOL / "frontend/node_modules/vite/bin/vite.js"
        try:
            api = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(api_port),
                ],
                cwd=TOOL / "backend",
                env=env,
                stdout=log,
                stderr=log,
            )
            children.append(api)
            ui = subprocess.Popen(
                [node, str(vite), "--host", "127.0.0.1", "--port", str(ui_port), "--strictPort"],
                cwd=TOOL / "frontend",
                env=env,
                stdout=log,
                stderr=log,
            )
            children.append(ui)
            for _ in range(80):
                try:
                    with urlopen(env["APITEST_E2E_URL"] + "/api/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.2)
            else:
                raise RuntimeError("API/UI did not become ready")
            subprocess.run(
                [npm, "run", "test:e2e", "--", "--grep", "queued"],
                cwd=TOOL / "frontend",
                env=env,
                check=True,
            )
            worker = subprocess.Popen(
                [sys.executable, "-m", "app.worker"],
                cwd=TOOL / "backend",
                env=env,
                stdout=log,
                stderr=log,
            )
            children.append(worker)
            for _ in range(40):
                with urlopen(env["APITEST_E2E_URL"] + "/api/health", timeout=2) as response:
                    if json.load(response)["worker"]["active"]:
                        break
                time.sleep(0.2)
            subprocess.run(
                [npm, "run", "test:e2e", "--", "--grep-invert", "queued"],
                cwd=TOOL / "frontend",
                env=env,
                check=True,
            )
            print(
                json.dumps(
                    {
                        "data_directory": str(directory),
                        "browser": env["CHROME_BIN"] or "Playwright Chromium",
                        "screenshots": str(TOOL / "frontend/test-results"),
                    },
                    indent=2,
                )
            )
        finally:
            for process in reversed(children):
                stop(process)


if __name__ == "__main__":
    main()
