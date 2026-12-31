"""Rule templates on two unrelated APIs: the Catalog fixture and a shop with its own names."""

import json
import re
import threading
import time
from collections import Counter
from pathlib import Path

import pytest
import uvicorn
from fastapi import Body, FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.config import TargetProfile
from app.engine.dependency.resources import find_resources, plain, singular
from app.engine.spec import analyze
from app.obligations.grounding import ground
from app.obligations.templates import derive
from app.obligations.trial import TrialSession
from fixtures.catalog_api import create_app

REPO = Path(__file__).resolve().parents[3]
QAIRLINE = REPO / "QAirline/specs/qairline_openapi.json"


def shop(fault=None):
    """Warehouses and orders. Responses are wrapped, and IDs have different names and types."""
    app = FastAPI()
    warehouses, orders = {"w1": {"code": "w1", "label": "Main", "stock": 5}}, {}

    class NewOrder(BaseModel):
        warehouse_id: str
        note: str = Field(max_length=20)
        quantity: int = Field(ge=1, le=9)

    class Order(NewOrder):
        orderId: int

    class OrderEnvelope(BaseModel):
        data: Order

    class Warehouse(BaseModel):
        code: str
        label: str
        stock: int

    class Change(BaseModel):
        note: str | None = None
        quantity: int | None = Field(default=None, ge=1, le=9)

    missing = {404: {"description": "Not found"}}

    @app.get("/warehouses", response_model=list[Warehouse])
    def w_list():
        return list(warehouses.values())

    @app.post("/warehouses", response_model=Warehouse, status_code=201)
    def w_add(body: Warehouse):
        warehouses[body.code] = body.model_dump()
        return warehouses[body.code]

    @app.get("/warehouses/{code}", response_model=Warehouse, responses=missing)
    def w_get(code: str):
        if code not in warehouses:
            raise HTTPException(404)
        return warehouses[code]

    @app.post("/orders", response_model=OrderEnvelope, status_code=201, responses=missing)
    def o_add(body: NewOrder):
        order = {"orderId": len(orders) + 1, **body.model_dump()}
        if fault == "orphan":
            orders[order["orderId"]] = order
        if body.warehouse_id not in warehouses:
            raise HTTPException(404)
        orders[order["orderId"]] = order
        return {"data": order}

    @app.get("/orders", response_model=dict[str, list[Order]])
    def o_list():
        return {"items": list(orders.values())}

    @app.get("/orders/{orderId}", response_model=OrderEnvelope, responses=missing)
    def o_get(orderId: int):  # noqa: N803
        if orderId not in orders:
            raise HTTPException(404)
        return {"data": orders[orderId]}

    @app.patch("/orders/{orderId}", response_model=OrderEnvelope, responses=missing)
    def o_patch(orderId: int, body: Change = Body()):  # noqa: N803
        if orderId not in orders:
            raise HTTPException(404)
        changed = orders[orderId] | body.model_dump(exclude_none=True)
        if fault != "lost-update":
            orders[orderId] = changed
        return {"data": changed}

    @app.delete("/orders/{orderId}", status_code=204, responses=missing)
    def o_delete(orderId: int):  # noqa: N803
        if orderId not in orders:
            raise HTTPException(404)
        if fault != "kept-delete":
            del orders[orderId]

    document = app.openapi()
    listed = document["paths"]["/orders"]["get"]["responses"]["200"]["content"]
    listed["application/json"]["schema"] = {
        "type": "object",
        "properties": {"items": {"type": "array", "items": {"$ref": "#/components/schemas/Order"}}},
    }
    return app


def specification(app, tmp_path):
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(app.openapi()))
    return analyze(path), json.loads(path.read_text())


def trial(app, tmp_path, fixtures=None):
    """Derive from the app's own spec and run against it, without a reset function."""
    endpoints, document = specification(app, tmp_path)
    obligations, _ = derive(endpoints)
    assert all(ground(o, endpoints, document).grounded for o in obligations)
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        while not server.started:
            time.sleep(0.01)
        origin = "http://127.0.0.1:%d" % server.servers[0].sockets[0].getsockname()[1]
        profile = TargetProfile(
            base_url=origin,
            allowed_origins=[origin],
            allowed_ips=["127.0.0.1"],
            probe_path="/openapi.json",
            allow_writes=True,
            fixtures=fixtures or {},
            request_budget=500,
        )
        session = TrialSession(endpoints, profile)
        return {o.id: session.run(o) for o in obligations}
    finally:
        server.should_exit = True
        thread.join()


def conflicts(results):
    return {key for key, result in results.items() if result.outcome == "conflict"}


def test_catalog_runs_every_derived_obligation(tmp_path):
    results = trial(create_app(), tmp_path)
    assert Counter(r.outcome for r in results.values()) == {"consistent": 8}
    assert {r.repeat for r in results.values()} == {"unverified"}
    assert {"add-product-read-back", "remove-product-gone"} <= results.keys()


def test_a_correct_shop_has_no_conflict(tmp_path):
    results = trial(shop(), tmp_path, {"warehouse.id": "w1"})
    assert {r.outcome for r in results.values()} == {"consistent"}, results
    kinds = {key.split("-orders")[0] for key in results}
    assert len(kinds) > 3


@pytest.mark.parametrize(
    ("fault", "expected"),
    [
        ("lost-update", "read-back"),
        ("kept-delete", "gone"),
        ("orphan", "unchanged-unknown-resource-body-warehouse-id"),
    ],
)
def test_each_shop_fault_is_found_by_the_matching_template(tmp_path, fault, expected):
    found = conflicts(trial(shop(fault), tmp_path, {"warehouse.id": "w1"}))
    assert found
    assert all(key.endswith(expected) for key in found), found


def test_state_of_a_referenced_resource_is_watched(tmp_path):
    endpoints, _ = specification(shop(), tmp_path)
    obligations, _ = derive(endpoints)
    case = next(o for o in obligations if o.id.endswith("outside-minimum-body-quantity"))
    watched = [s.operation_id for s in case.steps if s.id == "related1-after"]
    assert watched == [e.operation_id for e in endpoints if e.path == "/warehouses/{code}"]


def test_qairline_resources_and_reported_gaps():
    endpoints = analyze(QAIRLINE)
    resources = {r.noun: r for r in find_resources(endpoints)}
    assert len(resources) == 7
    assert sum(bool(r.update and r.delete) for r in resources.values()) == 6
    assert [n for n, r in resources.items() if r.gaps] == ["content"]
    assert resources["airport"].read_root == "/airport"
    assert resources["airport"].index_root == "/airports"

    obligations, skipped = derive(endpoints)
    assert len(obligations) == 60
    assert len({o.id for o in obligations}) == 60
    assert {s.reason for s in skipped if s.subject == "/api/content"} == {
        "Response tạo mới không mô tả ID"
    }
    assert [o.digest() for o in derive(endpoints)[0]] == [o.digest() for o in obligations]


def test_examples_in_the_spec_are_not_sent_as_new_records():
    obligations, _ = derive(analyze(QAIRLINE))
    case = next(o for o in obligations if o.id == "create-airport-read-back")
    assert case.steps[0].request["body"]["code"] == {"generate": "unique"}
    user = next(o for o in obligations if o.id == "create-user-read-back")
    assert user.steps[0].request["body"]["password"] == {"generate": "password"}
    assert "password" not in json.dumps([c.model_dump() for c in user.checks])


def test_optional_wrapper_is_transparent_but_real_unions_are_not():
    text = {"type": "string", "maxLength": 20}
    null = {"type": "null"}
    assert plain({"title": "Note", "anyOf": [text, null]}) == {"title": "Note", **text}
    union = {"anyOf": [text, {"type": "integer"}, null]}
    assert plain(union) == union


def test_rules_do_not_know_the_api_under_study():
    backend = REPO / "tool/backend/app"
    text = "".join(
        (backend / name).read_text().lower()
        for name in ("obligations/templates.py", "engine/dependency/resources.py")
    )
    words = {w for e in analyze(QAIRLINE) for w in [e.operation_id.lower()]}
    words |= {"airport", "flight", "booking", "passenger", "aircraft", "airline"}
    assert not [word for word in words if re.search(rf"\b{re.escape(word)}\b", text)]


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("users", "user"),
        ("categories", "category"),
        ("boxes", "box"),
        ("addresses", "address"),
        ("status", "statu"),
        ("aircraft", "aircraft"),
        ("order-items", "orderitem"),
        ("class", "class"),
    ],
)
def test_singular_only_needs_to_be_consistent(word, expected):
    assert singular(word) == expected
