"""Durable local queue. Profiles/scenarios are operator-owned; web clients select IDs only."""

import hashlib
import json
import os
import platform
import re
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from app.adapters.environment_reset import prepare_reset
from app.config import DATA_DIR, TargetProfile
from app.contracts import ExecutionPlan, RunManifest, RunReport, SuiteOptions
from app.engine.coverage.targets import targets_for
from app.engine.coverage.tracker import CoverageTracker
from app.engine.dependency import dependency_edges
from app.engine.generation.case_generator import baseline, generate_case
from app.engine.generation.intent_validator import validate_intent
from app.engine.reporting import read_report, write_report
from app.engine.spec import MAX_SPEC_BYTES, analyze
from app.storage import Store, redact
from app.storage.locking import ProcessLock

from .scenario import run_scenario
from .service import run
from .suite import latest_cases, run_suite

TOOL = Path(__file__).resolve().parents[3]
REPO = TOOL.parent
SAFE_ID = re.compile(r"^[a-zA-Z0-9_-]{1,100}$")


class Manager:
    def __init__(self, directory=DATA_DIR, *, profiles_dir=None, case_observer=None):
        self.case_observer = case_observer
        self.directory = Path(directory).resolve()
        self.profiles_dir = Path(
            profiles_dir or os.getenv("APITEST_PROFILES_DIR", self.directory / "profiles")
        )
        self.store = Store(self.directory)
        with self.store.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs (
                  run_id TEXT PRIMARY KEY REFERENCES runs(id), payload TEXT NOT NULL,
                  status TEXT NOT NULL, cancel_requested INTEGER NOT NULL DEFAULT 0, error TEXT);
                CREATE TABLE IF NOT EXISTS runtime (id TEXT PRIMARY KEY, payload TEXT NOT NULL);
                INSERT OR IGNORE INTO schema_version VALUES (2);
            """)

    @staticmethod
    def identifier(value):
        if not SAFE_ID.fullmatch(value):
            raise ValueError("Invalid identifier")
        return value

    def profiles(self):
        builtin = TOOL / "examples/qairline/profile.json"
        result = {"qairline-local": builtin} if builtin.is_file() else {}
        if self.profiles_dir.exists():
            result.update(
                {p.stem: p for p in self.profiles_dir.glob("*.json") if SAFE_ID.fullmatch(p.stem)}
            )
        return result

    def profile(self, identifier):
        path = self.profiles().get(self.identifier(identifier))
        if path is None:
            raise KeyError("Unknown target profile")
        return TargetProfile.load(path)

    def list_profiles(self):
        result = []
        for key in sorted(self.profiles()):
            try:
                profile = self.profile(key)
                result.append(
                    {
                        "id": key,
                        "base_url": profile.base_url,
                        "allow_writes": profile.allow_writes,
                        "fixtures": sorted(profile.fixtures),
                        "environment_id": profile.environment_id,
                        "reset_available": profile.reset_available,
                    }
                )
            except (ValueError, OSError):
                continue
        return result

    def spec_path(self, identifier):
        self.identifier(identifier)
        path = (
            REPO / "QAirline/specs/qairline_openapi.json"
            if identifier == "qairline"
            else (self.directory / "specs" / f"{identifier}.json")
        )
        if not path.is_file():
            raise KeyError("Unknown specification")
        return path

    def snapshot_spec(self, path):
        if path.stat().st_size > MAX_SPEC_BYTES:
            raise ValueError("Spec exceeds limit")
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        target = self.directory / "specs" / f"{digest}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            try:
                with target.open("xb") as stream:
                    stream.write(data)
            except FileExistsError:
                pass
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise ValueError("Spec snapshot is corrupt")
        return target, digest

    def upload_spec(self, name, content):
        raw = content.encode("utf-8")
        if len(raw) > MAX_SPEC_BYTES:
            raise ValueError("Spec exceeds 5 MiB")
        # Validate before exposing a new spec ID to the rest of the application.
        import tempfile

        with tempfile.TemporaryDirectory() as temp:
            candidate = Path(temp) / "upload.json"
            candidate.write_bytes(raw)
            endpoints = analyze(candidate)
            snapshot, digest = self.snapshot_spec(candidate)
        result = {"id": digest, "name": name, "operation_count": len(endpoints)}
        with self.store.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO runtime VALUES (?,?)",
                ("spec:" + digest, json.dumps(result)),
            )
        return result

    def list_specs(self):
        with self.store.connect() as db:
            rows = db.execute(
                "SELECT payload FROM runtime WHERE id LIKE 'spec:%' ORDER BY rowid DESC"
            ).fetchall()
        builtins = (
            [{"id": "qairline", "name": "QAirline OpenAPI"}]
            if (REPO / "QAirline/specs/qairline_openapi.json").is_file()
            else []
        )
        return [*builtins, *[json.loads(r[0]) for r in rows]]

    def describe_spec(self, identifier):
        endpoints = analyze(self.spec_path(identifier))
        return {
            "id": identifier,
            "operations": [
                {"operation_id": e.operation_id, "method": e.method, "path": e.path, "tags": e.tags}
                for e in endpoints
            ],
            "dependencies": dependency_edges(endpoints),
        }

    def scenarios(self, spec_id=None):
        result = {}
        if spec_id in (None, "qairline"):
            folder = TOOL / "examples/scenarios"
            result.update({p.stem: p for p in sorted(folder.glob("*.json"))})
        if spec_id:
            self.identifier(spec_id)
            folder = self.directory / "scenarios" / spec_id
            result.update({p.stem: p for p in sorted(folder.glob("*.json"))})
        return result

    def suite_catalog(self, spec_id, profile, options):
        endpoints = analyze(self.spec_path(spec_id))
        unknown = set(options.operations) - {e.operation_id for e in endpoints}
        if unknown:
            raise ValueError("Unknown suite operation")
        scenarios = []
        for key in options.scenario_ids:
            path = self.scenarios(spec_id).get(self.identifier(key))
            if not path:
                raise ValueError("Unknown suite scenario")
            plan = ExecutionPlan.model_validate_json(path.read_text(encoding="utf-8"))
            if {s.operation_id for s in plan.steps} - {e.operation_id for e in endpoints}:
                raise ValueError("Scenario uses operations absent from spec")
            scenarios.append((key, plan))
        selected = set(options.operations or [e.operation_id for e in endpoints])
        selected.update(s.operation_id for _, plan in scenarios for s in plan.steps)
        endpoints = [e for e in endpoints if e.operation_id in selected]
        return endpoints, scenarios, targets_for(endpoints, scenarios)

    def preview(self, spec_id, profile_id, suite):
        profile = self.profile(profile_id)
        options = SuiteOptions.model_validate(suite)
        endpoints, scenarios, targets = self.suite_catalog(spec_id, profile, options)
        initial = []
        for target in [t for t in targets if t.selectable and t.intent == "valid"][:3]:
            endpoint = next(e for e in endpoints if e.operation_id == target.operation_id)
            try:
                generated = generate_case(target, endpoint, profile, seed=options.seed)
                primary = next(
                    s
                    for s in generated["plan"].steps
                    if s.role == "action" and s.operation_id == endpoint.operation_id
                )
                intent = validate_intent(
                    target,
                    endpoint,
                    primary.request_template,
                    reference=baseline(endpoint, profile),
                )
                initial.append(
                    {
                        "target_id": target.target_id,
                        "operation_id": target.operation_id,
                        "ready": intent["valid"],
                        "reason": intent.get("reason", ""),
                    }
                )
            except (ValueError, KeyError, TypeError, StopIteration) as exc:
                initial.append(
                    {
                        "target_id": target.target_id,
                        "operation_id": target.operation_id,
                        "ready": False,
                        "reason": str(exc),
                    }
                )
        return {
            "targets": [t.model_dump() for t in targets],
            "initial_cases": initial,
            "max_cases": min(options.max_cases, profile.max_cases),
            "note": "Initial preview only. Cases are generated during the run from feedback and budgets.",
        }

    def enqueue(
        self,
        spec_id,
        profile_id,
        *,
        operation_id=None,
        scenario_id=None,
        plan=None,
        suite=None,
        replay_of=None,
    ):
        profile = self.profile(profile_id)
        spec, digest = self.snapshot_spec(self.spec_path(spec_id))
        endpoints = analyze(spec)
        options = SuiteOptions.model_validate(suite) if suite is not None else None
        llm_config = None
        if options:
            if options.mode != "schema-only":
                from app.adapters.llm import LLMConfig

                llm_config = LLMConfig.from_env().model_dump()
            if operation_id or scenario_id or plan:
                raise ValueError("Choose suite, operation or scenario")
            if options.reset_before_run and not (
                profile.reset_available and profile.environment_id
            ):
                raise PermissionError("Reset requires an owned isolated profile")
            _, suite_scenarios, _ = self.suite_catalog(spec_id, profile, options)
        if scenario_id:
            path = self.scenarios(spec_id).get(self.identifier(scenario_id))
            if path is None:
                raise KeyError("Unknown scenario")
            plan = ExecutionPlan.model_validate_json(path.read_text(encoding="utf-8"))
        if plan:
            if not profile.allow_writes and any(
                e.method not in ("GET", "HEAD", "OPTIONS")
                for e in endpoints
                if e.operation_id in {s.operation_id for s in plan.steps}
            ):
                raise PermissionError("Target profile does not permit scenario writes")
            if set(s.operation_id for s in plan.steps) - {e.operation_id for e in endpoints}:
                raise ValueError("Scenario references operations absent from this specification")
        elif not options and operation_id not in {e.operation_id for e in endpoints}:
            raise ValueError("Operation is not present in specification")
        payload = {
            "spec": str(spec),
            "profile": profile.model_dump(mode="json"),
            "operation_id": operation_id,
            "plan": plan.model_dump(mode="json") if plan else None,
            "suite": options.model_dump(mode="json") if options else None,
            "suite_scenarios": [(key, p.model_dump(mode="json")) for key, p in suite_scenarios]
            if options
            else [],
            "spec_id": spec_id,
            "profile_id": profile_id,
            "replay_of": replay_of,
            "llm_config": llm_config,
        }
        if redact(payload) != payload:
            raise ValueError(
                "Inline secret values are not supported; use profile auth environment references"
            )
        manifest = RunManifest(
            run_id=uuid4().hex,
            spec_digest=digest,
            base_url=profile.base_url,
            versions={
                "python": platform.python_version(),
                "tool": "M4",
                "target": profile.target_version or "unknown",
            },
            config_snapshot=payload["profile"],
            seed=options.seed if options else 0,
            mode=options.mode if options else "schema-only",
        )
        with self.store.connect() as db:
            db.execute(
                "INSERT INTO runs VALUES (?,?)", (manifest.run_id, manifest.model_dump_json())
            )
            db.execute(
                "INSERT INTO jobs(run_id,payload,status) VALUES (?,?,?)",
                (manifest.run_id, json.dumps(payload), "queued"),
            )
        return manifest.run_id

    def replay(self, run_id):
        original = self._job(run_id)
        report = read_report(self.directory, run_id)
        payload = original["payload"]
        if original["status"] not in ("completed", "failed") or not report.get("defects"):
            raise ValueError("Replay requires a terminal run with defect candidates")
        if not payload.get("suite") or not payload["suite"].get("reset_before_run"):
            raise ValueError("Original run must start with a verified isolated reset")
        initial = next(
            (r for r in self.store.records(run_id, "environment") if r.get("kind") == "reset"), None
        )
        if not initial:
            raise ValueError("Original reset snapshot is missing")
        current_profile = self.profile(payload["profile_id"])
        if current_profile.environment_id != payload["profile"]["environment_id"]:
            raise ValueError("Original isolated environment is no longer available")
        path = self.spec_path(payload["spec_id"])
        if hashlib.sha256(path.read_bytes()).hexdigest() != report["run"]["spec_digest"]:
            raise ValueError("Original specification changed")
        if current_profile.model_dump(mode="json") != payload["profile"]:
            raise ValueError("Target profile/rules changed; original run is not replayable")
        return self.enqueue(
            payload["spec_id"], payload["profile_id"], suite=payload["suite"], replay_of=run_id
        )

    def _job(self, run_id):
        self.identifier(run_id)
        with self.store.connect() as db:
            row = db.execute(
                "SELECT payload,status,cancel_requested,error FROM jobs WHERE run_id=?", (run_id,)
            ).fetchone()
        if not row:
            raise KeyError("Unknown run")
        return {
            "payload": json.loads(row[0]),
            "status": row[1],
            "cancel_requested": bool(row[2]),
            "error": row[3],
        }

    def list_runs(self, limit=50):
        with self.store.connect() as db:
            rows = db.execute(
                "SELECT runs.payload,jobs.status FROM runs LEFT JOIN jobs ON jobs.run_id=runs.id "
                "ORDER BY runs.rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [{**json.loads(row[0]), **({"status": row[1]} if row[1] else {})} for row in rows]

    def detail(self, run_id):
        self.identifier(run_id)
        manifest = self.store.get_run(run_id)
        if not manifest:
            raise KeyError("Unknown run")
        try:
            job = {**self._job(run_id), "managed": True}
        except KeyError:
            job = {
                "status": manifest["status"],
                "cancel_requested": False,
                "error": None,
                "managed": False,
            }
        if job["managed"]:
            manifest["status"] = job["status"]
        traces = {}
        for entry in self.store.records(run_id, "attempt"):
            traces[entry["attempt_id"]] = entry
        steps = [s for s in self.store.records(run_id, "step") if s.get("completed")]
        coverage = (self.store.records(run_id, "coverage") or [{}])[-1]
        if not coverage and job.get("payload", {}).get("suite"):
            payload = job["payload"]
            endpoints = analyze(Path(payload["spec"]))
            operations = payload["suite"].get("operations") or [e.operation_id for e in endpoints]
            scenarios = [
                (key, ExecutionPlan.model_validate(p))
                for key, p in payload.get("suite_scenarios", [])
            ]
            operations = set(operations) | {s.operation_id for _, p in scenarios for s in p.steps}
            coverage = CoverageTracker(
                targets_for([e for e in endpoints if e.operation_id in operations], scenarios)
            ).snapshot()
        return {
            "run": manifest,
            "job": {k: v for k, v in job.items() if k != "payload"},
            "steps": steps,
            "traces": list(traces.values()),
            "cases": latest_cases(self.store, run_id),
            "coverage": coverage,
            "defects": self.store.records(run_id, "defect"),
            "benchmark_available": job.get("payload", {}).get("spec_id") == "qairline"
            or bool(os.getenv("APITEST_BENCHMARK_DIR")),
            "decisions": self.store.records(run_id, "decision"),
            "replay_available": bool(
                job.get("payload", {}).get("suite", {})
                and (job.get("payload", {}).get("suite") or {}).get("reset_before_run")
                and self.store.records(run_id, "defect")
            ),
            "report_available": bool(self.store.records(run_id, "report"))
            and job["status"] not in ("queued", "running"),
        }

    def _finish_without_execution(self, run_id, verdict, reason, *, cancelled=False):
        existing = self.store.records(run_id, "report")
        manifest = self.store.finish_run(run_id, "cancelled" if cancelled else "failed")
        if not existing:
            report = RunReport(
                run=manifest,
                verdict=verdict,
                operation_id=self._job(run_id)["payload"]["operation_id"] or "scenario",
                preflight={},
                traces=self.detail(run_id)["traces"],
                reasons=[reason],
                duration_seconds=0,
                report_file=f"artifacts/{run_id}/report.json",
            )
            write_report(self.store, report)
        with self.store.connect() as db:
            db.execute(
                "UPDATE jobs SET status=?,error=? WHERE run_id=?",
                ("cancelled" if cancelled else "failed", reason, run_id),
            )

    def cancel(self, run_id):
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status FROM jobs WHERE run_id=?", (run_id,)).fetchone()
            if not row:
                raise KeyError("Unknown run")
            if row[0] in ("completed", "failed", "cancelled"):
                return self.detail(run_id)
            db.execute("UPDATE jobs SET cancel_requested=1 WHERE run_id=?", (run_id,))
            queued = row[0] == "queued"
            if queued:
                db.execute("UPDATE jobs SET status=? WHERE run_id=?", ("cancelled", run_id))
        if queued:
            self._finish_without_execution(
                run_id, "SKIPPED", "Cancelled while queued", cancelled=True
            )
        return self.detail(run_id)

    def recover(self):
        # Caller holds worker.lock: no other live worker can be executing these jobs.
        with self.store.connect() as db:
            ids = [r[0] for r in db.execute("SELECT run_id FROM jobs WHERE status='running'")]
        for run_id in ids:
            if self.store.records(run_id, "report"):
                try:
                    report = read_report(self.directory, run_id)
                    with self.store.connect() as db:
                        db.execute(
                            "UPDATE jobs SET status=? WHERE run_id=?",
                            (report["run"]["status"], run_id),
                        )
                    continue
                except ValueError:
                    self._finish_without_execution(
                        run_id, "ERROR", "Report/artifact integrity failure"
                    )
                    continue
            with self.store.connect() as db:
                db.execute("UPDATE jobs SET status='queued' WHERE run_id=?", (run_id,))
            self.store.finish_run(run_id, "queued")

    @contextmanager
    def heartbeat(self):
        stopped = threading.Event()

        def touch(active=True):
            with self.store.connect() as db:
                db.execute(
                    "INSERT OR REPLACE INTO runtime VALUES (?,?)",
                    ("worker", json.dumps({"active": active, "updated_at": time.time()})),
                )

        def loop():
            while not stopped.wait(1):
                touch()

        touch()
        thread = threading.Thread(target=loop, daemon=True)
        thread.start()
        try:
            yield
        finally:
            stopped.set()
            thread.join(timeout=5)
            touch(False)

    def worker_status(self):
        with self.store.connect() as db:
            row = db.execute("SELECT payload FROM runtime WHERE id='worker'").fetchone()
        value = json.loads(row[0]) if row else {"active": False, "updated_at": 0}
        value["active"] = value["active"] and time.time() - value["updated_at"] < 10
        return value

    def _next(self):
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT run_id FROM jobs WHERE status='queued' ORDER BY rowid LIMIT 1"
            ).fetchone()
            if not row:
                return False
            run_id = row[0]
            db.execute("UPDATE jobs SET status='running' WHERE run_id=?", (run_id,))
        self.store.finish_run(run_id, "running")
        try:
            job = self._job(run_id)
            payload = job["payload"]
            if job["cancel_requested"]:
                self._finish_without_execution(
                    run_id, "SKIPPED", "Cancelled before execution", cancelled=True
                )
                return True
            if self.store.reconcile(run_id):
                raise ValueError("Artifact integrity check failed")
            spec = Path(payload["spec"])
            manifest = self.store.get_run(run_id)
            if hashlib.sha256(spec.read_bytes()).hexdigest() != manifest["spec_digest"]:
                raise ValueError("Specification snapshot changed")
            profile = TargetProfile.model_validate(payload["profile"])

            def cancelled():
                return self._job(run_id)["cancel_requested"]

            def execute_job():
                if payload.get("suite"):
                    replay_context = prepare_reset(self, run_id, profile, payload)
                    return run_suite(
                        spec,
                        profile,
                        payload["suite"],
                        self.directory,
                        run_id,
                        scenarios=[
                            (key, ExecutionPlan.model_validate(p))
                            for key, p in payload.get("suite_scenarios", [])
                        ],
                        cancelled=cancelled,
                        replay=replay_context,
                        model_config=payload.get("llm_config"),
                        observer=self.case_observer,
                    )
                if payload["plan"]:
                    return run_scenario(
                        spec,
                        profile,
                        ExecutionPlan.model_validate(payload["plan"]),
                        self.directory,
                        run_id,
                        cancelled=cancelled,
                    )
                if self.store.records(run_id, "attempt") or self.store.records(run_id, "case"):
                    raise ValueError("Interrupted single request; refusing automatic replay")
                return run(
                    spec,
                    profile,
                    payload["operation_id"],
                    self.directory,
                    run_id=run_id,
                    cancelled=cancelled,
                )

            if profile.environment_id:
                self.identifier(profile.environment_id)
                with ProcessLock(self.directory / "locks" / f"{profile.environment_id}.lock"):
                    report = execute_job()
            else:
                report = execute_job()
            with self.store.connect() as db:
                db.execute(
                    "UPDATE jobs SET status=? WHERE run_id=?", (report["run"]["status"], run_id)
                )
        except Exception as exc:
            self._finish_without_execution(
                run_id, "ERROR", f"Worker failed safely: {type(exc).__name__}"
            )
        return True

    def work_once(self):
        with ProcessLock(self.directory / "worker.lock"), self.heartbeat():
            self.recover()
            return self._next()

    def work_forever(self):
        with ProcessLock(self.directory / "worker.lock"), self.heartbeat():
            self.recover()
            while True:
                if not self._next():
                    time.sleep(0.5)
