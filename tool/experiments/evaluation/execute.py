"""Run tests of every arm the same way, and remember results so nothing runs twice.

A test is {"kind": "obligation", "doc": ...} or {"kind": "case", "doc": ...}. A case is one
request with its accepted statuses and response schemas; an obligation is a sequence with checks.
Each test starts from the seeded state. Outcomes use the words of a trial: `consistent`,
`conflict`, `not_triggered`, `inconclusive`, `not_run`.

Every request and response is also written, redacted, to tool/data/evaluation/logs, one folder per
version of QAirline. That is too large for Git; results/ holds what the scores need.
"""

import collections
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from uuid import uuid4

HERE = Path(__file__).resolve().parent
PILOT = HERE.parent / "obligation-pilot"
sys.path[:0] = [str(HERE), str(PILOT)]
from faults import FAULTS, MUTANTS  # noqa: E402
from names import CLOCK, DATA, REPO, SPEC  # noqa: E402

WORKERS = int(os.getenv("WORKERS", "6"))
CHUNK = 60
READS = {"GET", "HEAD", "OPTIONS"}
CASE_FIELDS = ("outcome", "reason", "violated", "trace")


def digest(value):
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def key(test):
    """Same requests and same expectations, same result: wording does not matter."""
    doc = test["doc"]
    if test["kind"] == "obligation":
        doc = {"steps": doc["steps"], "checks": doc["checks"]}
    return digest([test["kind"], doc])[:24]


def operations(test):
    if test["kind"] == "case":
        return {test["doc"]["operation_id"]}
    return {step["operation_id"] for step in test["doc"]["steps"]}


def size(test):
    return 1 if test["kind"] == "case" else len(test["doc"]["steps"])


# Faulty versions


def patched_backend(patch, folder):
    """A throwaway copy of the backend with one sealed patch applied."""
    root = folder / f"{patch.stem}-{os.getpid()}"
    shutil.rmtree(root, ignore_errors=True)
    target = root / "QAirline"
    shutil.copytree(
        REPO / "QAirline/backend", target / "backend", ignore=shutil.ignore_patterns("node_modules")
    )
    shutil.copytree(REPO / "QAirline/specs", target / "specs")
    (target / "backend/node_modules").symlink_to(REPO / "QAirline/backend/node_modules")
    # The copy keeps the repository's paths. The ceiling makes Git treat it as a plain folder;
    # otherwise it would find the surrounding repository and silently skip the patch.
    subprocess.run(
        ["git", "apply", str(patch.resolve())],
        cwd=root,
        env={**os.environ, "GIT_CEILING_DIRECTORIES": str(root.resolve().parent)},
        check=True,
        capture_output=True,
        text=True,
    )
    return root


def fingerprint(variant, patches):
    parts = [CLOCK, (REPO / "tool/examples/qairline/reset-seed.cjs").read_text()]
    parts += [p.read_text() for p in sorted((REPO / "QAirline/backend/controllers").glob("*.js"))]
    if variant in patches:
        parts.append(Path(patches[variant]).read_text())
    elif variant != "control":
        source = (
            REPO / "tool/fixtures/qairline-mutants.cjs"
            if variant in MUTANTS
            else PILOT / "extra-faults.cjs"
        )
        parts += [variant, source.read_text()]
    return digest(parts)[:16]


# Execution, inside a worker process


def run_case(session, doc):
    """(outcome, reason, violated checks, redacted trace) of one request; graded with the product's own status, content type and schema assertions."""
    from app.engine.execution.http_executor import execute, public_trace
    from app.generation.core import security_schemes
    from app.runtime.assertions import evaluate_assertions
    from app.runtime.request import concrete_request

    if reason := session._ready():
        return "not_run", reason, [], None
    endpoint = session.endpoints[doc["operation_id"]]
    try:
        request = concrete_request(
            method=endpoint.method,
            path=endpoint.path,
            request=doc["request"],
            base_url=session.profile.base_url,
            security=endpoint.security,
            security_schemes=security_schemes(endpoint),
        )
    except ValueError as exc:
        return "not_run", str(exc), [], None
    trace = execute(request, session.profile, run_id="evaluation", case_id="c", step_id="s")
    shown_trace = public_trace(trace)
    if trace.response is None:
        return "not_run", trace.error or "no response", [], shown_trace
    status = trace.response["status"]
    if status not in doc["statuses"]:
        expected = "/".join(map(str, doc["statuses"]))
        wrong = [{"kind": "status", "expected": expected, "actual": str(status)}]
        return "conflict", "", wrong, shown_trace
    media, schema = doc["schemas"].get(str(status), [None, None])
    assertions = [{"kind": "content_type", "expected": media, "source": "spec"}] if media else []
    if schema is not None:
        assertions.append({"kind": "schema", "expected": schema, "source": "spec"})
    graded = evaluate_assertions(
        {"assertions": assertions, "case": {"operation_id": endpoint.operation_id}}, trace
    )
    failed = [r for r in graded if r.verdict == "FAIL"]
    shown = [
        {"kind": r.assertion_id, "expected": "", "actual": json.dumps(r.actual, default=str)[:300]}
        for r in failed
    ]
    return ("conflict" if failed else "consistent"), "", shown, shown_trace


def worker(job):
    variant, patch, tests, repeats, log = job
    for name in ("PILOT_FAULT", "NODE_OPTIONS"):
        os.environ.pop(name, None)
    if variant in FAULTS and variant not in MUTANTS:
        os.environ["PILOT_FAULT"] = variant
        os.environ["NODE_OPTIONS"] = f"--require {PILOT}/extra-faults.cjs"
    from harness import fixtures

    from app.adapters.qairline.environment import IsolatedQAirline, ResetLoop
    from app.config import TargetProfile
    from app.engine.spec import analyze
    from app.obligations.model import Obligation
    from app.obligations.trial import TrialSession

    folder = DATA / "environments"
    folder.mkdir(parents=True, exist_ok=True)
    root = patched_backend(Path(patch), folder) if patch else None
    options = {"mutant": variant if variant in MUTANTS else None}
    if root:
        options["backend_source"] = root / "QAirline/backend"
    endpoints = analyze(SPEC)
    methods = {e.operation_id: e.method for e in endpoints}
    found = {}
    log = Path(log)
    log.mkdir(parents=True, exist_ok=True)
    stream = gzip.open(log / f"{uuid4().hex[:12]}.jsonl.gz", "wt", encoding="utf-8")

    def keep(test, details):
        line = {"key": key(test), "kind": test["kind"], "test": test["doc"], **details}
        stream.write(json.dumps(line, ensure_ascii=False) + "\n")

    try:
        with IsolatedQAirline(folder, CLOCK, **options) as api, ResetLoop(api) as reseed:
            base = api.manifest["base_url"]
            from suites import REFERENCES

            profile = TargetProfile(
                base_url=base,
                allowed_origins=[base],
                allowed_ips=["127.0.0.1"],
                probe_path="/api/airports",
                allow_writes=True,
                fixtures=fixtures(base) | REFERENCES,
                request_budget=100_000,
                time_budget_seconds=3600,
            )
            state = {"dirty": False, "writes": False}

            def restore():
                # Reads leave the seeded state as it is, so only writes need a reset.
                if state["dirty"]:
                    reseed()
                state["dirty"] = state["writes"]

            session = TrialSession(endpoints, profile, reset=restore, repeats=repeats)
            for test in tests:
                state["writes"] = any(methods.get(o, "POST") not in READS for o in operations(test))
                if test["kind"] == "obligation":
                    result = session.run(Obligation.model_validate(test["doc"]))
                    run = next((r for r in result.runs if r.outcome == result.outcome), None)
                    found[key(test)] = {
                        "outcome": result.outcome,
                        "reason": result.reason,
                        "sensitivity": result.sensitivity and result.sensitivity.level,
                        "server_errors": result.server_errors,
                        "violated": [
                            {"kind": c.kind, "expected": c.expected, "actual": c.actual}
                            for c in (run.checks if run else [])
                            if c.outcome == "violated"
                        ],
                    }
                    trial = result.model_dump(mode="json")
                    keep(test, {"trial": trial})
                    if variant == "control":
                        found[key(test)]["trial"] = trial
                    continue
                runs = []
                for _ in range(repeats):
                    restore()
                    runs.append(run_case(session, test["doc"]))
                outcome, reason, violated, _ = runs[0]
                keep(test, {"runs": [dict(zip(CASE_FIELDS, run, strict=True)) for run in runs]})
                if any(r[0] != outcome for r in runs):
                    outcome, reason = "inconclusive", "Hai lần chạy cho kết quả khác nhau"
                found[key(test)] = {"outcome": outcome, "reason": reason, "violated": violated}
    finally:
        stream.close()
        if root:
            shutil.rmtree(root, ignore_errors=True)
    return variant, found


class Results:
    """Outcomes by variant and test, kept on disk between runs."""

    def __init__(self, patches=None, folder=DATA / "results"):
        self.patches = {k: str(v) for k, v in (patches or {}).items()}
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.cache = {}

    def path(self, variant):
        return self.folder / f"{variant}-{fingerprint(variant, self.patches)}.json"

    def of(self, variant):
        if variant not in self.cache:
            path = self.path(variant)
            self.cache[variant] = json.loads(path.read_text()) if path.exists() else {}
        return self.cache[variant]

    def run(self, variant_tests, log=print):
        """`variant_tests` is {variant: [test]}. Control runs twice, faults once."""
        jobs = []
        for variant, tests in variant_tests.items():
            missing = {key(t): t for t in tests if key(t) not in self.of(variant)}
            missing = list(missing.values())
            # Reads first: they share one seeded state.
            for start in range(0, len(missing), CHUNK):
                part = missing[start : start + CHUNK]
                repeats = 2 if variant == "control" else 1
                kept = DATA / "logs" / self.path(variant).stem
                jobs.append((variant, self.patches.get(variant), part, repeats, str(kept)))
        if jobs:
            log(f"{len(jobs)} jobs, {sum(len(j[2]) for j in jobs)} tests to run")
        with ProcessPoolExecutor(WORKERS, max_tasks_per_child=1) as pool:
            for variant, found in pool.map(worker, jobs):
                self.of(variant).update(found)
                self.path(variant).write_text(json.dumps(self.of(variant), ensure_ascii=False))
        return self

    def evaluate(self, tests, variants, log=print):
        """Control first; a fault reruns only agreeing tests that call a changed operation.

        A sealed patch does not say what it changes, so every agreeing test runs on it.
        """
        self.run({"control": tests}, log)
        agreeing = [t for t in tests if self.of("control")[key(t)]["outcome"] == "consistent"]
        self.run(
            {
                v: [
                    t for t in agreeing if v in self.patches or FAULTS[v].operation in operations(t)
                ]
                for v in variants
            },
            log,
        )
        return self

    def detects(self, test, variant):
        found = self.of(variant).get(key(test))
        return bool(found) and found["outcome"] == "conflict"


def outcomes(results, tests):
    control = results.of("control")
    return dict(collections.Counter(control[key(t)]["outcome"] for t in tests))
