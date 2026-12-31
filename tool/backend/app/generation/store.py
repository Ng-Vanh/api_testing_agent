import hashlib
import json
import sqlite3
import tempfile
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from app.adapters.llm import REQUEST_DATA_PROMPT_VERSION, REQUEST_DATA_SYSTEM, LLMClient, LLMConfig
from app.engine.spec import analyze
from app.generation.core import Options, bind_inputs, build_base, build_case, plan, quality
from app.generation.review import CaseVersion, approve
from app.storage.locking import ProcessLock


class Library:
    def __init__(self, directory):
        self.root = Path(directory) / "generation"
        self.root.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS specs(id TEXT PRIMARY KEY,name TEXT,content BLOB);
            CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,options TEXT,status TEXT,error TEXT,total INTEGER,usage TEXT);
            CREATE TABLE IF NOT EXISTS cases(job TEXT,id TEXT,doc TEXT,digest TEXT,PRIMARY KEY(job,id));
            CREATE TABLE IF NOT EXISTS heartbeat(id INTEGER PRIMARY KEY,stamp REAL);
            CREATE TABLE IF NOT EXISTS plans(job TEXT PRIMARY KEY,summary TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS case_versions(
                job TEXT,case_id TEXT,revision INTEGER,doc TEXT,PRIMARY KEY(job,case_id,revision)
            );
            """)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.root / "library.sqlite", timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def parse(self, content):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spec"
            path.write_bytes(content)
            return analyze(path)

    def upload(self, name, content):
        raw = content.encode()
        ops = self.parse(raw)
        key = hashlib.sha256(raw).hexdigest()
        with self.db() as db:
            db.execute("INSERT OR IGNORE INTO specs VALUES(?,?,?)", (key, name, raw))
        return dict(id=key, name=name, operation_count=len(ops))

    def content(self, key):
        with self.db() as db:
            row = db.execute("SELECT content FROM specs WHERE id=?", (key,)).fetchone()
        if not row:
            raise KeyError(key)
        return row[0]

    def endpoints(self, key):
        return self.parse(self.content(key))

    def touch(self):
        with self.db() as db:
            db.execute("INSERT OR REPLACE INTO heartbeat VALUES(1,?)", (time.time(),))

    def work_once(self):
        with ProcessLock(self.root / "worker.lock"):
            self.touch()
            with self.db() as db:
                db.execute(
                    "UPDATE jobs SET status='error',error='Worker interrupted; partial results retained' WHERE status='running'"
                )
                row = db.execute(
                    "SELECT id,options FROM jobs WHERE status='queued' ORDER BY rowid LIMIT 1"
                ).fetchone()
                if not row:
                    return False
                key, raw = row
                if not db.execute(
                    "UPDATE jobs SET status='running' WHERE id=? AND status='queued'", (key,)
                ).rowcount:
                    return False
            try:
                options = Options.model_validate_json(raw)
                targets = plan(self.endpoints(options.spec_id), options)
                client = None
                if options.mode == "llm-assisted":
                    client = LLMClient(
                        LLMConfig.from_env(),
                        max_calls=options.llm_max_calls,
                        token_budget=options.llm_token_budget,
                        system=REQUEST_DATA_SYSTEM,
                        prompt_version=REQUEST_DATA_PROMPT_VERSION,
                    )
                for e, t in targets[: options.max_cases]:
                    with self.db() as db:
                        if (
                            db.execute("SELECT status FROM jobs WHERE id=?", (key,)).fetchone()[0]
                            != "running"
                        ):
                            break
                    patch = None
                    advice = None
                    has_request_data = e.request_body is not None or any(
                        p["in"] in ("query", "header") for p in e.parameters
                    )
                    if (
                        client
                        and has_request_data
                        and t.intent != "invalid"
                        and client.usage["calls"] < options.llm_max_calls
                    ):
                        try:
                            patch = client.propose(
                                {
                                    "task": "Propose request data for this offline contract test",
                                    "target": t.model_dump(),
                                    "method": e.method,
                                    "path": e.path,
                                    "parameters": e.parameters,
                                    "request_body": e.request_body,
                                },
                                allowed_ids={t.target_id},
                            ).request_template
                        except ValueError as exc:
                            advice = str(exc)
                    case = build_case(e, t, patch)
                    if advice:
                        case["warnings"].append(advice)
                    doc = json.dumps(case, ensure_ascii=False)
                    with self.db() as db:
                        db.execute(
                            "INSERT INTO cases SELECT ?,?,?,? WHERE EXISTS(SELECT 1 FROM jobs WHERE id=? AND status='running')",
                            (key, t.target_id, doc, hashlib.sha256(doc.encode()).hexdigest(), key),
                        )
                        if client:
                            db.execute(
                                "UPDATE jobs SET usage=? WHERE id=?",
                                (json.dumps(client.usage), key),
                            )
                    self.touch()
                with self.db() as db:
                    db.execute(
                        "UPDATE jobs SET status='completed' WHERE id=? AND status='running'", (key,)
                    )
            except Exception as exc:
                with self.db() as db:
                    db.execute(
                        "UPDATE jobs SET status='error',error=? WHERE id=? AND status='running'",
                        (str(exc)[:500], key),
                    )
            return True

    def preview(self, options):
        targets = plan(self.endpoints(options.spec_id), options)
        selected = targets[: options.max_cases]
        excluded = targets[options.max_cases :]
        return {
            "available": len(targets),
            "targets": [target.model_dump() for _, target in selected],
            "plan": {
                "allocation": options.allocation,
                "available": len(targets),
                "selected": len(selected),
                "selected_by_intent": dict(Counter(target.intent for _, target in selected)),
                "budget_excluded": len(excluded),
                "budget_excluded_by_intent": dict(Counter(target.intent for _, target in excluded)),
                "exclusion_reason": "max_cases" if excluded else None,
            },
        }

    def enqueue(self, options):
        summary = self.preview(options)["plan"]
        if options.mode == "llm-assisted":
            LLMConfig.from_env()
        key = uuid4().hex
        with self.db() as db:
            db.execute(
                "INSERT INTO jobs VALUES(?,?,'queued',NULL,?,NULL)",
                (key, options.model_dump_json(), summary["selected"]),
            )
            db.execute("INSERT INTO plans VALUES(?,?)", (key, json.dumps(summary)))
        return {"id": key, "status": "queued"}

    def validate_inputs(self, job_id, case_id, values):
        suite = self.detail(job_id)
        case = next((case for case in suite["cases"] if case["case_id"] == case_id), None)
        if case is None:
            raise KeyError(case_id)
        if not case.get("validation", {}).get("valid"):
            raise ValueError("Ca chưa có mẫu request đã xác minh")
        options = Options.model_validate(suite["options"])
        endpoints = self.endpoints(options.spec_id)
        endpoint, target = next(
            (pair for pair in plan(endpoints, options) if pair[1].target_id == case_id),
            (None, None),
        )
        if target is None:
            raise ValueError("Mục tiêu không còn trong snapshot của lượt sinh")
        request = bind_inputs(case, values)
        reference, _ = build_base(endpoint, target)
        return {**quality(endpoint, target, request, reference), "scope": "concrete_request"}

    def case_versions(self, job_id, case_id):
        suite = self.detail(job_id, include_reviews=False)
        case = next((case for case in suite["cases"] if case["case_id"] == case_id), None)
        if case is None:
            raise KeyError(case_id)
        original = CaseVersion(
            case_id=case_id,
            spec_id=suite["options"]["spec_id"],
            case=case,
            revision=1,
            review_status="needs_review",
        )
        with self.db() as db:
            records = db.execute(
                "SELECT doc FROM case_versions WHERE job=? AND case_id=? ORDER BY revision",
                (job_id, case_id),
            ).fetchall()
        return [original.model_dump(mode="json"), *(json.loads(row["doc"]) for row in records)]

    def approve_case(self, job_id, case_id, review):
        original = CaseVersion.model_validate(self.case_versions(job_id, case_id)[0])
        if not original.case.get("validation", {}).get("valid"):
            raise ValueError("Ca chưa có request đã xác minh")
        endpoint = next(
            (
                e
                for e in self.endpoints(original.spec_id)
                if e.operation_id == original.case["operation_id"]
            ),
            None,
        )
        if endpoint is None:
            raise ValueError("Operation không có trong snapshot OpenAPI")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute(
                "SELECT COALESCE(MAX(revision),1) FROM case_versions WHERE job=? AND case_id=?",
                (job_id, case_id),
            ).fetchone()[0]
            if current != review.based_on:
                raise ValueError("Case revision đã thay đổi; tải lại trước khi duyệt")
            version = approve(original, endpoint, review, current + 1)
            db.execute(
                "INSERT INTO case_versions VALUES(?,?,?,?)",
                (job_id, case_id, version.revision, version.model_dump_json()),
            )
        return version.model_dump(mode="json")

    def detail(self, key, *, include_reviews=True):
        with self.db() as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone()
            if not row:
                raise KeyError(key)
            planned = db.execute("SELECT summary FROM plans WHERE job=?", (key,)).fetchone()
            cases = []
            for doc, digest in db.execute(
                "SELECT doc,digest FROM cases WHERE job=? ORDER BY rowid", (key,)
            ):
                if hashlib.sha256(doc.encode()).hexdigest() != digest:
                    raise ValueError("Case integrity check failed")
                cases.append(json.loads(doc))
            if include_reviews:
                reviews = {
                    row["case_id"]: json.loads(row["doc"])
                    for row in db.execute(
                        "SELECT case_id,doc FROM case_versions WHERE job=? ORDER BY revision",
                        (key,),
                    )
                }
                for case in cases:
                    if review := reviews.get(case["case_id"]):
                        case["review"] = {k: v for k, v in review.items() if k != "case"}
                        case["expected_review"] = "approved"
        counts = {}
        for case in cases:
            status = case["readiness"]
            counts[status] = counts.get(status, 0) + 1
        return dict(
            schema_version="1",
            generator_version="2" if planned else "1",
            summary={
                "readiness": counts,
                "llm_accepted": sum(c["strategy"] == "llm-assisted" for c in cases),
                "feasibility": dict(
                    Counter(c.get("feasibility", {}).get("status", "unrecorded") for c in cases)
                ),
            },
            id=key,
            status=row["status"],
            error=row["error"],
            total=row["total"],
            options=json.loads(row["options"]),
            plan=json.loads(planned["summary"]) if planned else None,
            llm=json.loads(row["usage"] or "null"),
            cases=cases,
        )
