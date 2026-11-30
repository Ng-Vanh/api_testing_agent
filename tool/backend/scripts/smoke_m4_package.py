"""Verify built product images with fresh metadata storage and an ephemeral host port."""

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from uuid import uuid4

import httpx

from app.config import DATA_DIR


def main():
    suffix = uuid4().hex[:8]
    names = ["apitesting-package-api-" + suffix, "apitesting-package-worker-" + suffix]
    created = []
    with tempfile.TemporaryDirectory(prefix="apitest-package-") as temporary:
        try:
            user = ["--user", f"{os.getuid()}:{os.getgid()}"] if hasattr(os, "getuid") else []
            for name, image in zip(names, ("tool-api", "tool-worker")):
                command = [
                    "docker",
                    "run",
                    "-d",
                    "--name",
                    name,
                    "--label",
                    "apitesting.owner=api-testing-tool",
                    *user,
                    "-v",
                    str(Path(temporary).resolve()) + ":/data",
                ]
                if image == "tool-api":
                    command += ["-p", "127.0.0.1::8111"]
                command.append(image)
                if image == "tool-worker":
                    command += ["python", "-m", "app.worker"]
                subprocess.run(command, check=True, capture_output=True)
                created.append(name)
            mapping = subprocess.check_output(
                ["docker", "port", names[0], "8111/tcp"], text=True
            ).strip()
            url = "http://127.0.0.1:" + mapping.rsplit(":", 1)[1]
            for _ in range(100):
                try:
                    health = httpx.get(url + "/api/health", timeout=1).json()
                    if health["worker"]["active"]:
                        break
                except (httpx.HTTPError, ValueError):
                    time.sleep(0.1)
                else:
                    time.sleep(0.1)
            else:
                for name in created:
                    logs = subprocess.run(["docker", "logs", name], capture_output=True, text=True)
                    print(name, logs.stdout[-4000:], logs.stderr[-4000:])
                raise ValueError("Packaged API/worker did not become ready")
            index = httpx.get(url + "/")
            assert index.status_code == 200 and 'id="root"' in index.text
            assert health["milestone"] == "M4"
            assert httpx.get(url + "/api/specs").status_code == 200
            version = subprocess.check_output(
                ["docker", "exec", names[0], "python", "--version"], text=True
            ).strip()
            result = {
                "python": version,
                "fresh_metadata": True,
                "embedded_ui": True,
                "api_and_worker": True,
                "linux_container_verified": True,
                "windows_host_verified": False,
                "base_images": ["python:3.12-slim", "node:22-slim"],
            }
            directory = DATA_DIR / ("m4-package-" + suffix)
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "acceptance.json").write_text(json.dumps(result, indent=2))
            print(json.dumps({"directory": str(directory), **result}, indent=2))
        finally:
            for name in reversed(created):
                subprocess.run(["docker", "rm", "-f", name], check=False, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
