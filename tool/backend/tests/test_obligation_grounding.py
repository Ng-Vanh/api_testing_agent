import copy
import json
from pathlib import Path

import pytest
from test_obligation_pilot_data import proposals

from app.engine.spec import analyze
from app.obligations.grounding import ground
from app.obligations.model import Obligation

QAIRLINE = Path(__file__).resolve().parents[3] / "QAirline/specs/qairline_openapi.json"
RULE = "Số bản còn lại giảm một sau khi mượn."
SPEC = {
    "openapi": "3.0.3",
    "info": {"title": "Library", "version": "1"},
    "paths": {
        "/books/{id}": {
            "get": {
                "operationId": "getBook",
                "parameters": [
                    {"name": "id", "in": "path", "required": True, "schema": {"type": "integer"}}
                ],
                "responses": {
                    "200": {
                        "description": "OK",
                        "content": {
                            "application/json": {"schema": {"$ref": "#/components/schemas/Book"}}
                        },
                    },
                    "4XX": {"description": "Error"},
                },
            }
        },
        "/loans": {
            "post": {
                "operationId": "createLoan",
                "description": RULE + "\n  Mỗi người   mượn tối đa 5 cuốn.",
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {"bookId": {"type": "integer", "minimum": 1}},
                            }
                        }
                    }
                },
                "responses": {"201": {"description": "Created"}},
            }
        },
    },
    "components": {
        "schemas": {
            "Book": {
                "allOf": [
                    {"type": "object", "properties": {"copies": {"type": "integer"}}},
                    {
                        "properties": {
                            "tags": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {"name": {"type": "string"}},
                                },
                            }
                        }
                    },
                ]
            }
        }
    },
}
POST = "/paths/~1loans/post"
LOAN = {
    "id": "loan",
    "title": "Loan",
    "evidence": {"level": "explicit", "pointer": POST + "/description", "quote": RULE},
    "steps": [
        {
            "id": "book",
            "operation_id": "getBook",
            "role": "setup",
            "request": {"path": {"id": {"fixture": "book.id"}}},
        },
        {
            "id": "loan",
            "operation_id": "createLoan",
            "role": "action",
            "request": {"body": {"bookId": 1}},
        },
    ],
    "checks": [
        {"kind": "status", "step": "loan", "in": [201]},
        {"kind": "exists", "step": "book", "pointer": "/copies"},
    ],
}


@pytest.fixture(scope="module")
def endpoints(tmp_path_factory):
    path = tmp_path_factory.mktemp("spec") / "library.json"
    path.write_text(json.dumps(SPEC))
    return analyze(path)


def findings(endpoints, change=None):
    item = copy.deepcopy(LOAN)
    if change:
        change(item)
    result = ground(Obligation.model_validate(item), endpoints, SPEC)
    return [f.code for f in result.errors], [f.code for f in result.warnings]


def test_a_truthful_proposal_passes_without_findings(endpoints):
    assert findings(endpoints) == ([], [])


@pytest.mark.parametrize(
    ("code", "change"),
    [
        ("unknown_operation", lambda o: o["steps"][0].update(operation_id="readBook")),
        (
            "unknown_parameter",
            lambda o: o["steps"][0]["request"].update(query={"verbose": True}),
        ),
        ("missing_path_parameter", lambda o: o["steps"][0].update(request={})),
        ("unexpected_body", lambda o: o["steps"][0]["request"].update(body={"a": 1})),
        ("missing_quote", lambda o: o["evidence"].update(quote=" ")),
        ("unknown_source", lambda o: o["evidence"].update(pointer="/paths/~1loan/post")),
        ("wrong_quote", lambda o: o["evidence"].update(quote="Số bản còn lại giảm hai")),
    ],
)
def test_each_unfounded_claim_is_rejected_for_its_own_reason(endpoints, code, change):
    assert findings(endpoints, change)[0] == [code]


@pytest.mark.parametrize(
    ("code", "change"),
    [
        ("undocumented_status", lambda o: o["checks"][0].update({"in": [409]})),
        ("undocumented_field", lambda o: o["steps"][1]["request"]["body"].update(bookID=1)),
        ("undocumented_response_field", lambda o: o["checks"][1].update(pointer="/copy")),
        ("undocumented_response_field", lambda o: o["checks"][1].update(pointer="/tags/0/id")),
    ],
)
def test_departures_from_the_documentation_only_warn(endpoints, code, change):
    assert findings(endpoints, change) == ([], [code])


def test_documented_details_do_not_warn(endpoints):
    def change(item):
        item["checks"][1]["pointer"] = "/tags/0/name"
        item["checks"].append({"kind": "status", "step": "book", "in": [200, 404]})
        # createLoan documents no response body, so the spec cannot contradict this.
        item["checks"].append({"kind": "exists", "step": "loan", "pointer": "/id"})

    assert findings(endpoints, change) == ([], [])


@pytest.mark.parametrize(
    ("pointer", "quote", "accepted"),
    [
        (POST, "Mỗi người mượn tối đa 5 cuốn.", True),  # Whitespace may differ.
        (POST + "/requestBody/content/application~1json/schema/properties/bookId/minimum", "1", 1),
        (POST + "/requestBody/content/application~1json/schema/properties/bookId/minimum", "10", 0),
        ("/components/schemas/Book/allOf/0/properties/copies/type", "integer", True),
        (POST, "cuốn", False),  # Too short to be evidence.
        (POST, "createLoan", False),
        ("/paths/~1loans/post/operationId", "createLoan", True),
        ("", "Mỗi người mượn tối đa 5 cuốn.", True),
    ],
)
def test_quotes_are_checked_at_the_cited_place(endpoints, pointer, quote, accepted):
    errors, _ = findings(endpoints, lambda o: o["evidence"].update(pointer=pointer, quote=quote))
    assert errors == ([] if accepted else ["wrong_quote"])


def test_pointer_may_pass_through_a_reference(endpoints):
    schema = "/paths/~1books~1{id}/get/responses/200/content/application~1json/schema"
    pointer = schema + "/allOf/0/properties/copies/type"
    errors, _ = findings(
        endpoints, lambda o: o["evidence"].update(pointer=pointer, quote="integer")
    )
    assert errors == []


def test_every_saved_proposal_was_grounded():
    document = json.loads(QAIRLINE.read_text())
    endpoints = analyze(QAIRLINE)
    for key, item in proposals().items():
        result = ground(Obligation.model_validate(item), endpoints, document)
        assert result.grounded, (key, result.errors)
