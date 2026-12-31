"""Cases that address a well-formed identifier with no resource behind it."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.contracts import EndpointSpec
from app.engine.coverage.targets import targets_for
from app.generation.core import Options, bind_inputs, build_case, plan, quality
from app.generation.review import ReviewInput
from app.generation.store import Library
from app.runtime.service import RunInput, Runner

OBJECT_ID = {"type": "string", "pattern": "^[0-9a-fA-F]{24}$"}


def endpoint(path_schema, body=None, *, name="id", responses=("200", "404")):
    return EndpointSpec(
        operation_id="updateOrder",
        method="PUT",
        path="/orders/{" + name + "}",
        provenance="fixture",
        parameters=[{"name": name, "in": "path", "required": True, "schema": path_schema}],
        request_body=body and {"required": True, "content": {"application/json": {"schema": body}}},
        responses={code: {"description": code} for code in responses},
    )


def unknown_cases(item):
    return {
        (t.selector["location"], t.selector["field"]): (t, build_case(e, t))
        for e, t in plan([item], Options(spec_id="0" * 64, max_cases=500))
        if t.selector.get("mutation") == "unknown_resource"
    }


@pytest.mark.parametrize(
    "schema",
    [
        OBJECT_ID,
        {"type": "string"},
        {"type": "string", "format": "uuid"},
        {"type": "string", "maxLength": 6},
        {"type": "string", "pattern": "^[0-9]+$", "example": "12"},
        {"type": "integer", "minimum": 1},
        {"type": "integer", "maximum": 500, "multipleOf": 7},
    ],
)
def test_path_identifier_is_valid_and_differs_from_the_positive_case_only_there(schema):
    body = {"type": "object", "required": ["note"], "properties": {"note": {"type": "string"}}}
    item = endpoint(schema, body)
    target, case = unknown_cases(item)["path", "id"]
    valid = next(
        build_case(e, t) for e, t in plan([item], Options(spec_id="0" * 64)) if t.intent == "valid"
    )
    assert case["feasibility"]["status"] == "SAT", case["warnings"]
    assert case["intent"] == "invalid"
    assert case["validation"]["errors"] == []
    assert valid["request"]["path"] == {"id": "{{id}}"}
    assert case["request"] == valid["request"] | {"path": case["request"]["path"]}
    assert "{{" not in str(case["request"]["path"]["id"])
    assert build_case(item, target)["request"] == case["request"]
    assert any("không tồn tại" in text for text in case["preconditions"])


def test_body_reference_keeps_the_path_bound_to_an_existing_resource():
    body = {
        "type": "object",
        "required": ["id", "userId", "paid", "warehouse"],
        "properties": {
            "id": {"type": "integer"},
            "userId": {"type": "integer"},
            "paid": {"type": "string"},
            "warehouse": OBJECT_ID | {"example": "a" * 24},
        },
    }
    cases = unknown_cases(endpoint({"type": "integer"}, body))
    assert set(cases) == {("path", "id"), ("body", "userId"), ("body", "warehouse")}
    _, case = cases["body", "userId"]
    assert case["request"]["path"] == {"id": "{{id}}"}
    assert case["request"]["body"]["userId"] == 2**31 - 1
    # The path and body share a name: only the selected one becomes a literal.
    _, by_path = cases["path", "id"]
    assert by_path["request"]["path"]["id"] == 2**31 - 1
    assert by_path["request"]["body"]["id"] == "{{id}}"


def test_closed_value_set_has_no_unknown_case_and_missing_404_is_flagged():
    assert unknown_cases(endpoint({"type": "string", "enum": ["a", "b"]}, name="type")) == {}
    _, case = unknown_cases(endpoint(OBJECT_ID, responses=("200", "400")))["path", "id"]
    assert any("404" in text for text in case["warnings"])


def test_changing_the_chosen_identifier_breaks_the_intent():
    item = endpoint(OBJECT_ID)
    target, case = unknown_cases(item)["path", "id"]
    assert quality(item, target, case["request"], {})["valid"]
    assert not quality(item, target, {"path": {"id": "0" * 24}}, {})["valid"]


def test_research_flow_does_not_receive_the_new_targets():
    item = endpoint(OBJECT_ID)
    assert all(t.selector.get("mutation") != "unknown_resource" for t in targets_for([item]))


def test_saved_job_accepts_the_inputs_of_an_unknown_resource_case(tmp_path):
    document = {
        "openapi": "3.0.3",
        "info": {"title": "Orders", "version": "1"},
        "paths": {
            "/shops/{shopId}/orders/{orderId}": {
                "get": {
                    "operationId": "getOrder",
                    "parameters": [
                        {"name": n, "in": "path", "required": True, "schema": {"type": "integer"}}
                        for n in ("shopId", "orderId")
                    ],
                    "responses": {"200": {"description": "OK"}, "404": {"description": "None"}},
                }
            }
        },
    }
    library = Library(tmp_path)
    spec = library.upload("orders.json", json.dumps(document))
    job = library.enqueue(Options(spec_id=spec["id"]))
    assert library.work_once()
    cases = library.detail(job["id"])["cases"]
    case = next(c for c in cases if c["selector"].get("field") == "orderId")
    assert case["variables"] == {"shopId": "integer"}
    assert library.validate_inputs(job["id"], case["case_id"], {"shopId": 5})["valid"]


def test_run_grades_the_documented_404_and_blocks_an_identifier_used_as_a_fixture(tmp_path):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            known = self.path in ("/", "/orders/7")
            self.send_response(200 if known else 404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"message":"none"}')

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        library = Library(tmp_path)
        profiles = tmp_path / "environments"
        profiles.mkdir()
        origin = f"http://127.0.0.1:{server.server_port}"
        profile = {
            "base_url": origin,
            "allowed_origins": [origin],
            "allowed_ips": ["127.0.0.1"],
        }
        (profiles / "clean.json").write_text(json.dumps(profile))
        clash = profile | {"fixtures": {"orderId": 2**31 - 1}}
        (profiles / "clash.json").write_text(json.dumps(clash))
        error = {
            "description": "None",
            "content": {
                "application/json": {
                    "schema": {
                        "allOf": [
                            {"type": "object", "properties": {"message": {"type": "string"}}},
                            {"required": ["message"]},
                        ]
                    }
                }
            },
        }
        parameter = {
            "name": "orderId",
            "in": "path",
            "required": True,
            "schema": {"type": "integer"},
        }
        operation = {
            "operationId": "getOrder",
            "parameters": [parameter],
            "responses": {"200": {"description": "OK"}, "404": error},
        }
        document = {
            "openapi": "3.0.3",
            "info": {"title": "Orders", "version": "1"},
            "paths": {"/orders/{orderId}": {"get": operation}},
        }
        spec = library.upload("orders.json", json.dumps(document))
        job = library.enqueue(Options(spec_id=spec["id"], kinds=["invalid"]))["id"]
        assert library.work_once()
        (case,) = library.detail(job)["cases"]
        review = ReviewInput(
            based_on=1,
            reviewer="QA",
            evidence="Spec 404",
            status_code=404,
            media_type="application/json",
            response_schema=True,
        )
        library.approve_case(job, case["case_id"], review)
        runner = Runner(library, directory=profiles)
        verdicts = {}
        for name in ("clean", "clash"):
            run = runner.enqueue(RunInput(generation_id=job, environment=name))
            assert runner.work_once()
            verdicts[name] = runner.detail(run["id"])["results"][0]
        assert verdicts["clean"]["verdict"] == "PASS"
        assert len(verdicts["clean"]["assertions"]) == 3
        assert verdicts["clash"]["verdict"] == "BLOCKED"
        assert "fixture" in verdicts["clash"]["reason"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_every_other_reference_must_be_supplied_even_when_the_spec_has_an_example():
    example = OBJECT_ID | {"example": "a" * 24}
    body = {
        "type": "object",
        "required": ["userId", "warehouse", "itemIds", "labels"],
        "properties": {
            "userId": example,
            "warehouse": example,
            "itemIds": {"type": "array", "minItems": 1, "items": {"type": "integer"}},
            "labels": {"type": "array", "minItems": 1, "items": {"type": "string"}},
        },
    }
    item = endpoint({"type": "integer"}, body)
    _, case = unknown_cases(item)["body", "userId"]
    assert case["request"]["body"] == {
        "userId": case["request"]["body"]["userId"],
        "warehouse": "{{warehouse}}",
        "itemIds": ["{{itemIdsItem}}"],
        "labels": ["sample"],
    }
    assert case["variables"] == {"id": "integer", "warehouse": "string", "itemIdsItem": "integer"}
    assert case["readiness"] == "needs_input"
    values = {"id": 4, "warehouse": "b" * 24, "itemIdsItem": 9}
    assert bind_inputs(case, values)["body"]["itemIds"] == [9]
