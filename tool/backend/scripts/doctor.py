"""Local installation diagnostics without contacting any model or target API."""

import importlib.metadata
import json
import platform
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path


def main():
    from app.adapters.llm import LLMConfig

    packages = {}
    for name in ("fastapi", "httpx", "langgraph", "pydantic", "openapi-spec-validator"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    with tempfile.TemporaryDirectory(prefix="apitest-doctor-") as temporary:
        db = sqlite3.connect(Path(temporary) / "probe.sqlite")
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE probe (value INTEGER)")
        db.execute("INSERT INTO probe VALUES (1)")
        sqlite_ok = db.execute("SELECT value FROM probe").fetchone() == (1,)
        db.close()
    try:
        config = LLMConfig.from_env()
        llm = {"configured": True, "model": config.model, "network_verified": False}
    except ValueError as exc:
        llm = {"configured": False, "reason": str(exc)}
    ready = sys.version_info[:2] == (3, 12) and all(packages.values()) and sqlite_ok
    print(
        json.dumps(
            {
                "ready": bool(ready),
                "platform": platform.platform(),
                "python": platform.python_version(),
                "packages": packages,
                "sqlite_wal": sqlite_ok,
                "node": bool(shutil.which("node")),
                "docker_cli": bool(shutil.which("docker")),
                "llm": llm,
                "note": "This diagnoses the current host; it is not evidence of a Windows fresh install",
            },
            indent=2,
        )
    )
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
