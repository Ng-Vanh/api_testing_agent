"""Execute only saved case revisions on operator-configured environments."""

import hashlib
import json
import os
import re
import time
from collections import Counter
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.config import TargetProfile
from app.contracts import ConcreteRequest, case_verdict
from app.engine.execution.http_executor import execute, public_trace
from app.engine.preflight import check, origin
from app.generation.core import Options, bind_inputs, build_base, plan, quality
from app.generation.export import scalar
from app.runtime.assertions import evaluate_assertions
from app.storage import redact
from app.storage.locking import ProcessLock

IDENTIFIER = r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$"
READ_METHODS = {"GET", "HEAD", "OPTIONS"}


class RunInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generation_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    environment: str = Field(pattern=IDENTIFIER)
    case_ids: list[str] = Field(default_factory=list, max_length=500)


class ReplayInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    environment: str = Field(pattern=IDENTIFIER)


class Runner:
    def __init__(self, library, *, directory=None):
        self.library = library
        self.directory = Path(
            directory or os.getenv("APITEST_RUNTIME_PROFILES_DIR", library.root / "environments")
        )
        with library.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS test_runs(
                    id TEXT PRIMARY KEY, generation TEXT NOT NULL, environment TEXT NOT NULL,
                    profile TEXT NOT NULL, versions TEXT NOT NULL, status TEXT NOT NULL,
                    baseline TEXT, error TEXT
                );
                CREATE TABLE IF NOT EXISTS test_attempts(
                    run TEXT NOT NULL, case_id TEXT NOT NULL, document TEXT NOT NULL,
                    PRIMARY KEY(run,case_id)
                );
            """)

    def environments(self):
        return [
            name
            for path in sorted(self.directory.glob("*.json"))
            if re.fullmatch(IDENTIFIER, name := path.stem)
        ]

    def profile(self, name):
        if not re.fullmatch(IDENTIFIER, name):
            raise ValueError("Tên môi trường không hợp lệ")
        path = self.directory / f"{name}.json"
        if not path.is_file():
            raise KeyError(name)
        profile = TargetProfile.load(path)
        if origin(profile.base_url) not in {origin(url) for url in profile.allowed_origins}:
            raise ValueError("URL của môi trường nằm ngoài allowlist")
        snapshot = profile.model_dump(mode="json")
        if redact(profile.fixtures) != profile.fixtures:
            raise ValueError(
                "Dùng tham chiếu môi trường cho credential thay vì đặt trực tiếp trong fixture"
            )
        return snapshot

    def _queue(self, generation, environment, versions, baseline=None):
        profile = self.profile(environment)
        if not versions or len(versions) > profile["max_cases"]:
            raise ValueError("Số ca phải nằm trong giới hạn cấu hình môi trường")
        if len(versions) + 1 > profile["request_budget"]:
            raise ValueError("Ngân sách thiếu cho preflight và lượt chạy")
        key = uuid4().hex
        with self.library.db() as db:
            db.execute(
                "INSERT INTO test_runs VALUES(?,?,?,?,?,'queued',?,NULL)",
                (key, generation, environment, json.dumps(profile), json.dumps(versions), baseline),
            )
        return {"id": key, "status": "queued"}

    def enqueue(self, options):
        suite = self.library.detail(options.generation_id)
        if suite["status"] != "completed":
            raise ValueError("Bộ testcase chưa sinh xong")
        selected = set(options.case_ids)
        cases = [case for case in suite["cases"] if not selected or case["case_id"] in selected]
        if selected - {case["case_id"] for case in cases}:
            raise ValueError("Bộ testcase không chứa ca đã chọn")
        versions = [
            self.library.case_versions(options.generation_id, case["case_id"])[-1] for case in cases
        ]
        return self._queue(options.generation_id, options.environment, versions)

    def _snapshot(self, key):
        with self.library.db() as db:
            row = db.execute("SELECT * FROM test_runs WHERE id=?", (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        return dict(row)

    def replay(self, key, *, environment):
        old = self._snapshot(key)
        if old["status"] != "completed":
            raise ValueError("Chỉ chạy lại run đã hoàn tất")
        return self._queue(
            old["generation"], environment, json.loads(old["versions"]), baseline=key
        )

    def list_runs(self, generation):
        with self.library.db() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT id,status,environment,baseline FROM test_runs WHERE generation=? ORDER BY rowid DESC",
                    (generation,),
                )
            ]

    def _results(self, key):
        with self.library.db() as db:
            return [
                json.loads(row[0])
                for row in db.execute(
                    "SELECT document FROM test_attempts WHERE run=? ORDER BY rowid", (key,)
                )
            ]

    def detail(self, key):
        run = self._snapshot(key)
        versions = json.loads(run.pop("versions"))
        profile = run.pop("profile")
        results = self._results(key)
        changes = []
        if run["baseline"]:
            previous = {r["case_id"]: r for r in self._results(run["baseline"])}
            for result in results:
                before = previous.get(result["case_id"])
                if not before:
                    continue
                old = {a["assertion_id"]: a["verdict"] for a in before["assertions"]}
                new = {a["assertion_id"]: a["verdict"] for a in result["assertions"]}
                changed = sorted(
                    name for name in old.keys() | new.keys() if old.get(name) != new.get(name)
                )
                if changed or before["verdict"] != result["verdict"]:
                    changes.append(
                        dict(
                            case_id=result["case_id"],
                            before=before["verdict"],
                            after=result["verdict"],
                            assertions=changed,
                        )
                    )
        return {
            **run,
            "base_url": json.loads(profile)["base_url"],
            "environment_sha256": hashlib.sha256(profile.encode()).hexdigest(),
            "results": results,
            "changes": changes,
            "total": len(versions),
            "summary": dict(Counter(r["verdict"] for r in results)),
            "coverage": {
                "operations_selected": len({v["case"]["operation_id"] for v in versions}),
                "operations_executed": len(
                    {
                        r["operation_id"]
                        for r in results
                        if r["trace"] and r["trace"]["delivery"] == "response_received"
                    }
                ),
                "objectives_verified": len(
                    {r["case_id"] for r in results if r["verdict"] in {"PASS", "FAIL"}}
                ),
            },
        }

    def work_once(self):
        with ProcessLock(self.library.root / "runtime.lock"):
            with self.library.db() as db:
                db.execute(
                    "UPDATE test_runs SET status='error',error='Worker interrupted' WHERE status='running'"
                )
                row = db.execute(
                    "SELECT * FROM test_runs WHERE status='queued' ORDER BY rowid LIMIT 1"
                ).fetchone()
                if not row:
                    return False
                db.execute("UPDATE test_runs SET status='running' WHERE id=?", (row["id"],))
            self._execute(dict(row))
        return True

    def _execute(self, run):
        key = run["id"]
        try:
            profile = TargetProfile.model_validate_json(run["profile"])
            started = time.monotonic()
            preflight = check(profile)
            versions = json.loads(run["versions"])
            suite = self.library.detail(run["generation"], include_reviews=False)
            options = Options.model_validate(suite["options"])
            targets = {
                target.target_id: (endpoint, target)
                for endpoint, target in plan(self.library.endpoints(options.spec_id), options)
            }
            for version in versions:
                remaining = profile.time_budget_seconds - (time.monotonic() - started)
                result = self._attempt(key, version, targets, profile, preflight.ready, remaining)
                with self.library.db() as db:
                    db.execute(
                        "INSERT INTO test_attempts VALUES(?,?,?)",
                        (
                            key,
                            version["case_id"],
                            json.dumps(result),
                        ),
                    )
                self.library.touch()
            with self.library.db() as db:
                db.execute("UPDATE test_runs SET status='completed' WHERE id=?", (key,))
        except Exception as exc:
            with self.library.db() as db:
                db.execute(
                    "UPDATE test_runs SET status='error',error=? WHERE id=?",
                    (type(exc).__name__, key),
                )

    def _attempt(self, key, version, targets, profile, environment_ready, remaining):
        case = version["case"]
        result = dict(
            case_id=version["case_id"],
            revision=version["revision"],
            spec_id=version["spec_id"],
            operation_id=case["operation_id"],
            verdict="BLOCKED",
            reason="",
            trace=None,
            assertions=[],
        )
        if not environment_ready or remaining <= 0:
            result["reason"] = (
                "Preflight failed" if not environment_ready else "Time budget exhausted"
            )
            return result
        if version["review_status"] != "approved":
            return {**result, "verdict": "UNKNOWN", "reason": "Expected is not approved"}
        if case["method"] not in READ_METHODS and not profile.allow_writes:
            result["reason"] = "Environment does not allow writes"
            return result
        try:
            endpoint, target = targets[version["case_id"]]
            values = {
                key: profile.fixtures[key] for key in case["variables"] if key in profile.fixtures
            }
            request = bind_inputs(case, values)
            original, _ = build_base(endpoint, target)
            if not quality(endpoint, target, request, original)["valid"]:
                raise ValueError("Bound request fails intent check")
            concrete = self._request(case, request, profile)
        except (ValueError, KeyError, TypeError):
            result["reason"] = "Required input, auth, URL or intent could not be verified"
            return result
        trace = execute(
            concrete,
            profile.model_copy(update={"timeout_seconds": min(remaining, profile.timeout_seconds)}),
            run_id=key,
            case_id=version["case_id"],
            step_id="request",
        )
        checks = evaluate_assertions(version, trace)
        return {
            **result,
            "trace": public_trace(trace),
            "verdict": case_verdict(setup_ok=True, assertions=checks),
            "assertions": [a.model_dump(mode="json") for a in checks],
        }

    @staticmethod
    def _request(case, request, profile):
        path = case["path"]
        if not path.startswith("/") or path.startswith("//") or any(c in path for c in "\r\n?#"):
            raise ValueError("Invalid operation path")
        for name, value in request.get("path", {}).items():
            rendered = scalar(value)
            if rendered in ("", ".", ".."):
                raise ValueError("Path parameter must be a resource segment")
            path = path.replace("{" + name + "}", quote(rendered, safe=""))
        if "{" in path or "}" in path:
            raise ValueError("Unresolved path parameter")
        if "body" in request and request["body"] is None:
            raise ValueError("Explicit null request body is outside the executor's scope")
        headers = {key: scalar(value) for key, value in request.get("headers", {}).items()}
        if case["security"] and {} not in case["security"]:
            bearer = any(
                len(group) == 1
                and all(
                    case["security_schemes"].get(name, {}).get("scheme", "").lower() == "bearer"
                    for name in group
                )
                for group in case["security"]
            )
            secret = os.getenv(profile.auth_env, "") if profile.auth_env else ""
            if not bearer or not secret.lower().startswith("bearer "):
                raise ValueError("Configured bearer authentication is required")
            headers = {
                key: value for key, value in headers.items() if key.lower() != "authorization"
            }
            headers["Authorization"] = secret
        return ConcreteRequest(
            method=case["method"],
            url=profile.base_url.rstrip("/") + path,
            headers=headers,
            query={key: scalar(value) for key, value in request.get("query", {}).items()},
            body=request.get("body"),
        )
