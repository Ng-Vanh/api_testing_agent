"""Disposable local QAirline environment. Reset never accepts a caller-supplied DB URI."""

import argparse
import hashlib
import json
import os
import re
import secrets
import socket
import subprocess
import time
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from uuid import uuid4

from app.config import DATA_DIR, TargetProfile
from app.runs.manager import Manager
from app.storage.locking import ProcessLock

REPO = Path(__file__).resolve().parents[5]
ID = re.compile(r"^qairline-[a-f0-9]{12}$")


def source_digest(backend=REPO / "QAirline/backend"):
    digest = hashlib.sha256()
    files = [
        *backend.glob("controllers/*.js"),
        *backend.glob("models/*.js"),
        backend / "server.js",
        backend / "package-lock.json",
    ]
    for path in sorted(files):
        digest.update(str(path.relative_to(backend)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def verified_uri(manifest):
    identifier = manifest["id"]
    if not ID.fullmatch(identifier) or manifest["container"] != "apitesting-" + identifier:
        raise ValueError("Not an isolated tool environment")
    details = json.loads(
        subprocess.check_output(["docker", "inspect", manifest["container"]], text=True)
    )[0]
    labels = details["Config"].get("Labels", {})
    if (
        labels.get("apitesting.owner") != "api-testing-tool"
        or labels.get("apitesting.environment") != identifier
    ):
        raise ValueError("Docker ownership labels do not match")
    mappings = details["NetworkSettings"]["Ports"]["27017/tcp"]
    if len(mappings) != 1 or mappings[0]["HostIp"] != "127.0.0.1":
        raise ValueError("MongoDB must be bound to one loopback port")
    port = int(mappings[0]["HostPort"])
    if port == 27017:
        raise ValueError("Reset cannot use the default MongoDB port")
    uri = f"mongodb://127.0.0.1:{port}/qairline"
    if manifest.get("mongo_uri", uri) != uri:
        raise ValueError("MongoDB URI differs from verified Docker mapping")
    return uri


def reset(
    directory: Path,
    environment_id: str,
    clock: str,
    password=None,
    *,
    active_run_id=None,
    lock_held=False,
):
    if not ID.fullmatch(environment_id):
        raise ValueError("Invalid isolated environment ID")
    directory = Path(directory)
    path = directory / "environments" / f"{environment_id}.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest["id"] != environment_id:
        raise ValueError("Environment identity mismatch")
    manager = Manager(directory)
    with (
        nullcontext() if lock_held else ProcessLock(directory / "locks" / f"{environment_id}.lock")
    ):
        with manager.store.connect() as db:
            jobs = db.execute(
                "SELECT run_id,payload FROM jobs WHERE status IN ('queued','running')"
            ).fetchall()
        if any(
            row[0] != active_run_id
            and json.loads(row[1])["profile"].get("environment_id") == environment_id
            for row in jobs
        ):
            raise ValueError("Cannot reset an environment with queued/running jobs")
        uri = verified_uri(manifest)
        env = {
            **os.environ,
            "QAIRLINE_SEED_MONGO_URI": uri,
            "QAIRLINE_SEED_PASSWORD": password
            or os.getenv("QAIRLINE_SEED_PASSWORD")
            or secrets.token_urlsafe(24),
            "APITEST_SEED_CLOCK": clock,
            "APITEST_ENVIRONMENT_ID": environment_id,
            "APITEST_ISOLATED_MONGO_VERIFIED": "true",
        }
        completed = subprocess.run(
            ["node", str(REPO / "tool/examples/qairline/reset-seed.cjs")],
            cwd=REPO,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        summary = json.loads(completed.stdout.strip().splitlines()[-1])
        manifest["seed"] = summary
        path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        booking_plan = json.loads(
            (REPO / "tool/examples/scenarios/booking-create-cancel.json").read_text()
        )
        booking_plan["steps"][1]["capture"]["price"] = "/flightClass/economy/price"
        booking_plan["guards"][0]["intents"].append("boundary")
        profile = TargetProfile(
            base_url=manifest["base_url"],
            allowed_origins=[manifest["base_url"]],
            allowed_ips=["127.0.0.1"],
            probe_path="/api/airports",
            allow_writes=True,
            required_fixtures=["seeded"],
            ready_fixtures=["seeded"],
            reset_available=True,
            environment_id=environment_id,
            target_version=manifest.get("source_digest"),
            fixtures=summary["fixtures"],
            request_templates={
                "getUser": {"path": {"id": "${fixture.user_id}"}},
                "getFlight": {"path": {"id": "${fixture.flight_id}"}},
                "createBooking": {
                    "body": {
                        "userID": "${fixture.user_id}",
                        "flightID": "${fixture.flight_id}",
                        "flightClass": "economy",
                        "passengerCount": 1,
                        "passengerIDs": "${fixture.passenger_ids}",
                    }
                },
            },
            case_plans={"createBooking": booking_plan},
            business_rules=json.loads(
                (REPO / "tool/examples/qairline/business-rules.json").read_text()
            ),
            contract_gaps={
                "getFlight": ["Populated airport/aircraft fields differ from scalar ID schema"],
                "getBooking": ["Populated flight/passenger fields differ from scalar ID schema"],
            },
        )
        profiles = directory / "profiles"
        profiles.mkdir(parents=True, exist_ok=True)
        if active_run_id is None:
            (profiles / f"{environment_id}.json").write_text(
                profile.model_dump_json(indent=2), encoding="utf-8"
            )
        return summary


class ResetLoop:
    """Many resets of one environment that `reset` has verified, without a new process each time."""

    def __init__(self, environment):
        self.environment = environment
        self.process = None

    def __enter__(self):
        env = {
            **os.environ,
            "QAIRLINE_SEED_MONGO_URI": verified_uri(self.environment.manifest),
            "QAIRLINE_SEED_PASSWORD": secrets.token_urlsafe(24),
            "APITEST_SEED_CLOCK": self.environment.clock,
            "APITEST_ENVIRONMENT_ID": self.environment.identifier,
            "APITEST_ISOLATED_MONGO_VERIFIED": "true",
        }
        self.process = subprocess.Popen(
            ["node", str(REPO / "tool/examples/qairline/reset-seed.cjs"), "--serve"],
            cwd=REPO,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        return self

    def __call__(self):
        self.process.stdin.write("\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError("Seed process stopped")
        return json.loads(line)

    def __exit__(self, *args):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.process.stdout.close()


class IsolatedQAirline:
    def __init__(self, directory=DATA_DIR, clock=None, *, mutant=None, backend_source=None):
        """`backend_source` runs another copy of QAirline/backend; the seed stays the original."""
        if mutant not in (None, "booking-price", "cancel-seats", "passenger-shape"):
            raise ValueError("Unknown controlled test mutant")
        if mutant and backend_source:
            raise ValueError("A mutant preload always wraps the original backend")
        self.mutant = mutant
        self.backend_source = Path(backend_source or REPO / "QAirline/backend")
        self.directory = Path(directory)
        self.clock = (
            clock
            or datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        )
        self.identifier = "qairline-" + uuid4().hex[:12]
        self.container = "apitesting-" + self.identifier
        self.backend = self.log = None
        self.created = False
        self.manifest = {"id": self.identifier, "container": self.container}

    def __enter__(self):
        try:
            subprocess.run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "-d",
                    "--name",
                    self.container,
                    "--label",
                    "apitesting.owner=api-testing-tool",
                    "--label",
                    f"apitesting.environment={self.identifier}",
                    "-p",
                    "127.0.0.1::27017",
                    # Each reset leaves files open until a checkpoint; at the default of 1024
                    # mongod aborts after about 65 resets. 64000 is MongoDB's own advice.
                    "--ulimit",
                    "nofile=64000:64000",
                    "mongo:7",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            self.created = True
            mapping = subprocess.check_output(
                ["docker", "port", self.container, "27017/tcp"], text=True
            ).strip()
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            self.manifest = {
                "id": self.identifier,
                "container": self.container,
                "mongo_uri": f"mongodb://127.0.0.1:{int(mapping.rsplit(':', 1)[1])}/qairline",
                "base_url": f"http://127.0.0.1:{port}",
                "source_digest": source_digest(self.backend_source),
            }
            if self.mutant:
                preload = REPO / "tool/fixtures/qairline-mutants.cjs"
                self.manifest["mutant"] = self.mutant
                self.manifest["source_digest"] = hashlib.sha256(
                    (self.manifest["source_digest"] + self.mutant + preload.read_text()).encode()
                ).hexdigest()
            folder = self.directory / "environments"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{self.identifier}.json").write_text(
                json.dumps(self.manifest), encoding="utf-8"
            )
            reset(self.directory, self.identifier, self.clock)
            self.log = (folder / f"{self.identifier}.log").open("w", encoding="utf-8")
            env = {
                **os.environ,
                "MONGO_URI": self.manifest["mongo_uri"],
                "PORT": str(port),
                "QAIRLINE_SCHEDULER_ENABLED": "false",
                "APITEST_ENVIRONMENT_ID": self.identifier,
                "APITEST_ISOLATED_MONGO_VERIFIED": "true",
            }
            command = ["node", "server.js"]
            if self.mutant:
                env["APITEST_MUTANT_ID"] = self.mutant
                command = [
                    "node",
                    "--require",
                    str(REPO / "tool/fixtures/qairline-mutants.cjs"),
                    "server.js",
                ]
            self.backend = subprocess.Popen(
                command,
                cwd=self.backend_source,
                env=env,
                stdout=self.log,
                stderr=self.log,
            )
            for _ in range(80):
                if self.backend.poll() is not None:
                    raise RuntimeError("Isolated backend exited; inspect environment log")
                try:
                    with urlopen(
                        self.manifest["base_url"] + "/api/airports", timeout=1
                    ) as response:
                        if response.status == 200:
                            return self
                except (OSError, URLError):
                    time.sleep(0.2)
            raise RuntimeError("Isolated backend readiness timed out")
        except BaseException:
            self.__exit__()
            raise

    def __exit__(self, *args):
        if self.backend and self.backend.poll() is None:
            self.backend.terminate()
            try:
                self.backend.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.backend.kill()
                self.backend.wait()
        if self.log:
            self.log.close()
        if self.created:
            verified_uri(self.manifest)
            subprocess.run(
                ["docker", "stop", "-t", "2", self.container], check=True, stdout=subprocess.DEVNULL
            )
            self.created = False
        profile = self.directory / "profiles" / f"{self.identifier}.json"
        if profile.exists():
            profile.unlink()


def main():
    parser = argparse.ArgumentParser(
        description="Serve or reset an isolated seeded QAirline environment"
    )
    parser.add_argument("command", choices=["serve", "reset"])
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument(
        "--clock",
        default=datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).isoformat(),
    )
    parser.add_argument("--environment-id")
    args = parser.parse_args()
    if args.command == "reset":
        if not args.environment_id:
            parser.error("--environment-id is required for reset")
        print(json.dumps(reset(args.data_dir, args.environment_id, args.clock), indent=2))
        return
    try:
        with IsolatedQAirline(args.data_dir, args.clock) as environment:
            print(
                json.dumps(
                    {
                        "profile_id": environment.identifier,
                        "base_url": environment.manifest["base_url"],
                        "clock": args.clock,
                        "message": "Ready. Keep this terminal open; Ctrl+C stops only this environment.",
                    }
                ),
                flush=True,
            )
            while environment.backend.poll() is None:
                time.sleep(0.5)
    except KeyboardInterrupt:
        print("Isolated QAirline stopped")


if __name__ == "__main__":
    main()
