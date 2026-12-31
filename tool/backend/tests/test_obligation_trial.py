"""Gate 2 against a small stateful API with faults that the tests switch on."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.config import TargetProfile
from app.engine.spec import analyze
from app.obligations.model import Obligation
from app.obligations.trial import TrialSession

ITEM = {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}
JSON_BODY = {"content": {"application/json": {"schema": {"type": "object"}}}}
DONE = {"200": {"description": "OK"}, "500": {"description": "Error"}}
SPEC = {
    "openapi": "3.0.3",
    "info": {"title": "Library", "version": "1"},
    "paths": {
        "/books": {
            "get": {"operationId": "listBooks", "responses": DONE},
            "post": {"operationId": "createBook", "requestBody": JSON_BODY, "responses": DONE},
        },
        "/books/{id}": {
            "parameters": [ITEM],
            "get": {"operationId": "getBook", "responses": DONE},
            "delete": {"operationId": "deleteBook", "responses": DONE},
        },
        "/private": {
            "get": {
                "operationId": "getPrivate",
                "security": [{"bearer": []}],
                "responses": DONE,
            }
        },
    },
    "components": {"securitySchemes": {"bearer": {"type": "http", "scheme": "bearer"}}},
}


class Api:
    def __init__(self):
        self.fault = None
        self.log = []
        self.resets = 0
        self.seed()

    def seed(self):
        self.books = {"b1": {"id": "b1", "title": "Seeded"}}

    def reset(self):
        self.resets += 1
        self.seed()

    def answer(self, method, path, body):
        self.log.append(f"{method} {path}")
        key = path.rsplit("/", 1)[-1]
        if path == "/":
            return 200, {}
        if path == "/private":
            return 200, {"ok": True}
        if path == "/books" and method == "GET":
            return 200, list(self.books.values())
        if path == "/books":
            if self.fault == "create-500":
                return 500, {"message": "boom"}
            if self.fault == "create-400":
                return 400, {"message": "bad"}
            book = {**body, "id": f"n{len(self.books)}"}
            self.books[book["id"]] = book
            if self.fault == "hang-after-create":
                return None
            return 200, book | {"echo": body.get("password")}
        if key not in self.books:
            return 404, {"message": "none"}
        if method == "DELETE":
            if self.fault != "delete-noop":
                del self.books[key]
            return 200, {}
        if self.fault == "flaky" and self.resets % 2 == 0:
            return 200, self.books[key] | {"title": "Changed"}
        return 200, self.books[key]


@pytest.fixture
def api():
    state = Api()

    class Handler(BaseHTTPRequestHandler):
        def handle_any(self):
            size = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(size)) if size else None
            result = state.answer(self.command, self.path, body)
            if result is None:
                self.close_connection = True
                return
            payload = json.dumps(result[1]).encode()
            self.send_response(result[0])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = do_POST = do_DELETE = handle_any

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    state.origin = f"http://127.0.0.1:{server.server_port}"
    yield state
    server.shutdown()
    server.server_close()
    thread.join()


@pytest.fixture(scope="module")
def endpoints(tmp_path_factory):
    path = tmp_path_factory.mktemp("spec") / "library.json"
    path.write_text(json.dumps(SPEC))
    return analyze(path)


def session(api, endpoints, *, reset=True, authorization="", **profile):
    settings = {
        "base_url": api.origin,
        "allowed_origins": [api.origin],
        "allowed_ips": ["127.0.0.1"],
        "allow_writes": True,
        "fixtures": {"book.id": "b1", "old.password": "Pass-1234"},
    }
    return TrialSession(
        endpoints,
        TargetProfile(**settings | profile),
        reset=api.reset if reset else None,
        authorization=authorization,
    )


def step(name, operation, role="action", **request):
    return {"id": name, "operation_id": operation, "role": role, "request": request}


def obligation(steps, *checks):
    return Obligation.model_validate(
        {
            "id": "case",
            "title": "case",
            "evidence": {"level": "structural"},
            "steps": steps,
            "checks": checks,
        }
    )


def status(name, *codes):
    return {"kind": "status", "step": name, "in": list(codes)}


CREATED = {"id": {"from": ["new", "/id"]}}
LIFECYCLE = obligation(
    [
        step("new", "createBook", "setup", body={"title": {"generate": "unique"}}),
        step("drop", "deleteBook", path=CREATED),
        step("after", "getBook", "observe", path=CREATED),
    ],
    status("drop", 200),
    status("after", 404),
)
READ = obligation(
    [step("get", "getBook", path={"id": {"fixture": "book.id"}})],
    status("get", 200),
    {
        "kind": "compare",
        "op": "eq",
        "left": {"response": ["get", "/title"]},
        "right": {"literal": "Seeded"},
    },
)


def test_runs_twice_from_a_reset_state(api, endpoints):
    result = session(api, endpoints).run(LIFECYCLE)
    assert (result.outcome, result.repeat) == ("consistent", "verified")
    assert api.resets == 2
    assert api.log == ["GET /"] + ["POST /books", "DELETE /books/n1", "GET /books/n1"] * 2


def test_a_lost_delete_is_a_conflict_not_a_verdict(api, endpoints):
    api.fault = "delete-noop"
    result = session(api, endpoints).run(LIFECYCLE)
    assert (result.outcome, result.repeat) == ("conflict", "verified")
    assert [c.outcome for c in result.runs[0].checks] == ["holds", "violated"]
    assert result.runs[0].checks[1].actual == "200"


def test_without_reset_it_runs_once_and_keeps_existing_records(api, endpoints):
    trial = session(api, endpoints, reset=False)
    result = trial.run(LIFECYCLE)
    assert (result.outcome, result.repeat, len(result.runs)) == ("consistent", "unverified", 1)

    sent = len(api.log)
    listed = {"id": {"from": ["all", "/0/id"]}}
    for case in (
        [step("drop", "deleteBook", path={"id": {"fixture": "book.id"}})],
        [step("drop", "deleteBook", path={"id": "b1"})],
        [step("all", "listBooks", "setup"), step("drop", "deleteBook", path=listed)],
        [
            step("get", "getBook", "setup", path={"id": {"fixture": "book.id"}}),
            step("drop", "deleteBook", path={"id": {"request": ["get", "/path/id"]}}),
        ],
    ):
        refused = trial.run(obligation(case, status("drop", 200)))
        assert refused.outcome == "not_run"
        assert "không xóa" in refused.reason
    assert len(api.log) == sent
    assert "b1" in api.books

    absent = [step("drop", "deleteBook", path={"id": {"generate": "object_id"}})]
    assert trial.run(obligation(absent, status("drop", 404))).outcome == "consistent"


def test_a_failed_setup_is_not_a_conflict(api, endpoints):
    api.fault = "create-400"
    result = session(api, endpoints).run(LIFECYCLE)
    assert (result.outcome, result.reason) == ("not_run", "Bước chuẩn bị new trả HTTP 400")
    assert api.log == ["GET /", "POST /books"]


def test_a_violation_before_the_stop_is_still_reported(api, endpoints):
    api.fault = "create-500"
    case = obligation(
        [step("new", "createBook", body={}), step("after", "getBook", "observe", path=CREATED)],
        status("new", 200),
        status("after", 200),
    )
    result = session(api, endpoints).run(case)
    assert result.outcome == "conflict"
    assert "/id" in result.reason
    # 500 is documented in this spec and is flagged anyway.
    assert result.server_errors == ["new"]


def test_a_write_with_unknown_delivery_is_never_sent_again(api, endpoints):
    api.fault = "hang-after-create"
    result = session(api, endpoints).run(LIFECYCLE)
    assert result.outcome == "not_run"
    assert result.delivery_unknown == ["new"]
    assert api.log.count("POST /books") == 1


def test_different_results_on_repetition_are_inconclusive(api, endpoints):
    api.fault = "flaky"
    result = session(api, endpoints).run(READ)
    assert (result.outcome, result.repeat) == ("inconclusive", "unstable")
    assert {run.outcome for run in result.runs} == {"consistent", "conflict"}


def test_budget_is_checked_before_a_sequence_starts(api, endpoints):
    # Preflight and one repetition of three requests fit; the second does not.
    trial = session(api, endpoints, request_budget=5)
    result = trial.run(LIFECYCLE)
    assert (result.outcome, result.repeat) == ("consistent", "unverified")
    assert "ngân sách" in result.reason
    assert trial.run(LIFECYCLE).outcome == "not_run"
    assert trial.requests_sent == len(api.log) == 4


@pytest.mark.parametrize(
    ("profile", "case", "reason"),
    [
        ({"allow_writes": False}, LIFECYCLE, "không cho phép ghi"),
        ({"fixtures": {}}, READ, "Thiếu fixture book.id"),
        ({"probe_path": "/missing"}, READ, "404"),
        ({}, obligation([step("p", "getPrivate")], status("p", 200)), "Bearer"),
        ({}, obligation([step("p", "gone")], status("p", 200)), "gone"),
    ],
)
def test_reasons_not_to_run(api, endpoints, profile, case, reason):
    result = session(api, endpoints, **profile).run(case)
    assert result.outcome == "not_run"
    assert reason in result.reason
    assert all(entry in ("GET /", "GET /missing") for entry in api.log)


def test_a_failing_reset_stops_without_exposing_its_message(api, endpoints):
    trial = session(api, endpoints)

    def broken():
        raise RuntimeError("mongodb://user:secret@host")

    trial.reset = broken
    result = trial.run(READ)
    assert result.outcome == "not_run"
    assert "RuntimeError" in result.reason
    assert "secret" not in result.reason


def test_secrets_stay_out_of_the_stored_result(api, endpoints):
    case = obligation(
        [
            step("a", "createBook", body={"password": {"generate": "password"}}),
            step("b", "createBook", body={"title": {"fixture": "old.password"}}),
        ],
        {
            "kind": "compare",
            "op": "eq",
            "left": {"response": ["a", "/echo"]},
            "right": {"request": ["a", "/body/password"]},
        },
        {
            "kind": "compare",
            "op": "ne",
            "left": {"response": ["b", "/title"]},
            "right": {"literal": "x"},
        },
        {
            "kind": "compare",
            "op": "eq",
            "left": {"response": ["a", "/echo"]},
            "right": {"literal": "x"},
        },
    )
    result = session(api, endpoints, authorization="Bearer top-secret-token").run(case)
    assert [c.outcome for c in result.runs[0].checks] == ["holds", "holds", "violated"]
    stored = result.model_dump_json()
    made = next(b["password"] for b in api.books.values() if "password" in b)
    assert made not in stored
    assert "Pass-1234" not in stored
    assert "top-secret-token" not in stored
