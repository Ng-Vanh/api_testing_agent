"""What is written down so that a run can be repeated or checked later.

logs/calls/ARM-N.jsonl.gz   every model call: exact request body, raw reply, time, error
logs/runs.jsonl             every command: arguments, start and end, code and environment
tool/data/evaluation/logs   every HTTP exchange with QAirline (redacted, too large for Git)

A model does not answer the same way twice, so repeating means replaying: `replay.py` feeds the
recorded replies through the same code and must arrive at the same proposals. No credential is
written; the request headers are not recorded.
"""

import contextlib
import fcntl
import gzip
import hashlib
import json
import os
import platform
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from names import CLOCK, DATA, REPO, SPEC  # noqa: E402

LOGS = HERE / "logs"
CALLS = LOGS / "calls"
# Everything that decides what is asked, sent or graded.
SOURCES = (
    "tool/backend/app/**/*.py",
    "tool/experiments/evaluation/*.py",
    "tool/experiments/evaluation/cases-*.json",
    "tool/experiments/obligation-pilot/*.py",
    "tool/experiments/obligation-pilot/extra-faults.cjs",
    "tool/fixtures/qairline-mutants.cjs",
    "tool/examples/qairline/reset-seed.cjs",
    "QAirline/backend/*.js",
    "QAirline/backend/package-lock.json",
    "QAirline/backend/controllers/*.js",
    "QAirline/backend/models/*.js",
    "QAirline/backend/routes/*.js",
    "QAirline/backend/seed/*.js",
    "QAirline/seed/data.json",
    "QAirline/specs/qairline_openapi.json",
)


def sources():
    files = sorted({p for pattern in SOURCES for p in REPO.glob(pattern) if p.is_file()})
    return {str(p.relative_to(REPO)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def output(*command):
    try:
        return subprocess.run(
            command, cwd=REPO, check=True, capture_output=True, text=True, timeout=30
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def environment():
    found = sources()
    return {
        "commit": output("git", "rev-parse", "HEAD"),
        "uncommitted_changes": bool(
            output("git", "status", "--porcelain", "--", "tool", "QAirline")
        ),
        "sources_sha256": hashlib.sha256(json.dumps(found).encode()).hexdigest(),
        "spec_sha256": hashlib.sha256(SPEC.read_bytes()).hexdigest(),
        "seed_clock": CLOCK,
        "python": platform.python_version(),
        "packages": {n: version(n) for n in ("httpx", "pydantic", "jsonschema")},
        "node": output("node", "--version"),
        "mongo_image": output("docker", "image", "inspect", "mongo:7", "--format", "{{.Id}}"),
        "system": platform.platform(),
        "workers": os.getenv("WORKERS"),
    }


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


@contextlib.contextmanager
def run(name, **details):
    """Log one command. The list of source hashes is stored once per distinct state."""
    LOGS.mkdir(exist_ok=True)
    record = {"command": name, "arguments": sys.argv[1:], "started": now(), **details}
    record["environment"] = environment()
    listing = LOGS / f"sources-{record['environment']['sources_sha256'][:12]}.json"
    if not listing.exists():
        listing.write_text(json.dumps(sources(), indent=1) + "\n")
    record["outcome"] = "stopped"
    try:
        yield record
        record["outcome"] = "done"
    finally:
        record["finished"] = now()
        with (LOGS / "runs.jsonl").open("a") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")


class Recorder:
    """Collect the model calls of one round. Lines reach the disk at once, compressed at the end."""

    def __init__(self, name):
        CALLS.mkdir(parents=True, exist_ok=True)
        self.plain = CALLS / f"{name}.jsonl"
        self.packed = CALLS / f"{name}.jsonl.gz"
        self.lock = threading.Lock()
        self.plain.write_text("")

    def __call__(self, exchange):
        line = json.dumps(exchange, ensure_ascii=False)
        with self.lock, self.plain.open("a") as stream:
            stream.write(line + "\n")

    def close(self):
        # A fixed time stamp keeps the file identical when the content is.
        self.packed.write_bytes(gzip.compress(self.plain.read_bytes(), mtime=0))
        self.plain.unlink()


def calls(name):
    with gzip.open(CALLS / f"{name}.jsonl.gz", "rt") as stream:
        return [json.loads(line) for line in stream]


def fingerprint(request):
    return hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()


def playback(name):
    """An HTTP transport that answers from the log and never touches the network."""
    import httpx

    recorded = {}
    for call in calls(name):
        recorded.setdefault(fingerprint(call["request"]), []).append(call)

    def answer(request):
        waiting = recorded.get(fingerprint(json.loads(request.content)))
        if not waiting:
            raise httpx.ConnectError("This request is not in the log")
        call = waiting.pop(0)
        if "response" not in call:
            raise httpx.ConnectError(call.get("error", "No reply was recorded"))
        return httpx.Response(call["status"], content=call["response"].encode())

    return httpx.MockTransport(answer)


def paced(inner=None, interval=0.4, attempts=6):
    """A transport for live calls that keeps every process together under the provider's limit.

    The provider allows 4 requests a second and refuses bursts with 429. Refused calls wait and
    are sent again; the log then holds the answer that was finally used.
    """
    import httpx

    class Paced(httpx.BaseTransport):
        def __init__(self):
            self.inner = inner or httpx.HTTPTransport()

        def handle_request(self, request):
            for attempt in range(1, attempts + 1):
                self.wait()
                response = self.inner.handle_request(request)
                if response.status_code not in (429, 503) or attempt == attempts:
                    return response
                response.close()
                time.sleep(2 * attempt)

        def wait(self):
            DATA.mkdir(parents=True, exist_ok=True)
            with (DATA / "pace").open("a+") as stream:
                fcntl.flock(stream, fcntl.LOCK_EX)
                stream.seek(0)
                last = float(stream.read() or 0)
                time.sleep(min(interval, max(0, last + interval - time.time())))
                stream.truncate(0)
                stream.write(str(time.time()))

        def close(self):
            pass  # LLMClient opens one HTTP client per call around this shared transport.

    return Paced()
