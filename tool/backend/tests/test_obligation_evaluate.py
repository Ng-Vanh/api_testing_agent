import json

import pytest

from app.obligations.evaluate import Observation, evaluate, overall
from app.obligations.model import Obligation

BODY = {
    "total": 30,
    "price": 0.1,
    "ok": True,
    "at": "2030-01-02T12:00:00.000Z",
    "none": None,
    "items": [{"id": 1, "kind": "a"}, {"id": 2, "kind": "a"}],
    "mixed": [{"kind": "a"}, {"kind": "b"}, {}],
    "empty": [],
    "user": {"name": "An", "password": "$2b$10$hash"},
    "a/b": {"~c": 1},
}


def run(*checks, body=BODY, status=200, request=None, fixtures=None, has_json=True):
    obligation = Obligation.model_validate(
        {
            "id": "x",
            "title": "x",
            "evidence": {"level": "structural"},
            "steps": [{"id": "s", "operation_id": "op", "role": "action"}],
            "checks": list(checks),
        }
    )
    observed = Observation(
        status=status,
        request=request or {},
        has_json=has_json,
        json_body=body if has_json else None,
    )
    return evaluate(obligation, {"s": observed}, fixtures)


def read(pointer):
    return {"response": ["s", pointer]}


def compare(op, left, right):
    return {"kind": "compare", "op": op, "left": left, "right": right}


def forall(pointer, op="eq", right="a"):
    return {
        "kind": "forall",
        "step": "s",
        "list": pointer,
        "item": "/kind",
        "op": op,
        "right": {"literal": right},
    }


def member(kind, pointer, right):
    return {
        "kind": kind,
        "step": "s",
        "list": pointer,
        "item": "/id",
        "right": {"literal": right},
    }


@pytest.mark.parametrize(
    ("check", "outcome"),
    [
        ({"kind": "status", "step": "s", "in": [200, 201]}, "holds"),
        ({"kind": "status", "step": "s", "in": [404]}, "violated"),
        ({"kind": "exists", "step": "s", "pointer": "/none"}, "holds"),
        ({"kind": "exists", "step": "s", "pointer": "/missing"}, "violated"),
        ({"kind": "exists", "step": "s", "pointer": "/a~1b/~0c"}, "holds"),
        ({"kind": "exists", "step": "s", "pointer": "/empty/0/id"}, "not_triggered"),
        ({"kind": "absent", "step": "s", "pointer": "/user/hash"}, "holds"),
        ({"kind": "absent", "step": "s", "pointer": "/user/password"}, "violated"),
        ({"kind": "absent", "step": "s", "pointer": "/account/password"}, "inconclusive"),
        ({"kind": "absent", "step": "s", "pointer": "/empty/0/password"}, "not_triggered"),
        (compare("eq", read("/total"), {"mul": [{"literal": 10}, {"literal": 3}]}), "holds"),
        (compare("eq", {"mul": [read("/price"), {"literal": 3}]}, {"literal": 0.3}), "holds"),
        (compare("eq", read("/total"), {"add": [read("/total"), {"literal": 1}]}), "violated"),
        (compare("eq", read("/total"), {"sub": [read("/total"), {"literal": 0}]}), "holds"),
        (compare("eq", {"len": read("/items")}, {"literal": 2}), "holds"),
        (compare("eq", read("/ok"), {"literal": 1}), "violated"),
        (compare("ne", read("/total"), {"literal": "30"}), "holds"),
        (compare("eq", read("/at"), {"literal": "2030-01-02T19:00:00+07:00"}), "holds"),
        (compare("lt", read("/at"), {"literal": "2030-01-02T12:00:01Z"}), "holds"),
        (compare("le", read("/total"), {"literal": 30}), "holds"),
        (compare("gt", read("/total"), {"literal": 30}), "violated"),
        (compare("gt", read("/total"), {"literal": "3"}), "inconclusive"),
        (compare("ge", read("/none"), {"literal": 1}), "inconclusive"),
        (compare("eq", read("/missing"), {"literal": 1}), "inconclusive"),
        (compare("eq", {"add": [read("/ok"), {"literal": 1}]}, {"literal": 2}), "inconclusive"),
        (forall("/items"), "holds"),
        (forall("/mixed"), "violated"),
        (forall("/empty"), "not_triggered"),
        (forall("/total"), "inconclusive"),
        (forall("/items", "ne", "b"), "holds"),
        (member("contains", "/items", 2), "holds"),
        (member("contains", "/items", 3), "violated"),
        (member("contains", "/empty", 3), "violated"),
        (member("not_contains", "/items", 3), "holds"),
        (member("not_contains", "/items", 1), "violated"),
        (member("not_contains", "/empty", 1), "holds"),
    ],
)
def test_each_check_kind(check, outcome):
    (result,) = run(check)
    assert result.outcome == outcome, result
    assert bool(result.reason) == (outcome in ("not_triggered", "inconclusive"))


def test_request_and_fixture_values_can_be_compared():
    check = compare("eq", {"request": ["s", "/body/qty"]}, {"fixture": "qty"})
    assert run(check, request={"body": {"qty": 2}}, fixtures={"qty": 2})[0].outcome == "holds"
    assert run(check, request={"body": {"qty": 2}})[0].outcome == "inconclusive"


def test_a_body_that_is_not_json_only_blocks_checks_that_read_it():
    status, field = run(
        {"kind": "status", "step": "s", "in": [500]},
        {"kind": "absent", "step": "s", "pointer": "/password"},
        status=500,
        has_json=False,
    )
    assert (status.outcome, field.outcome) == ("holds", "inconclusive")


@pytest.mark.parametrize(
    "check",
    [
        {"kind": "absent", "step": "s", "pointer": "/user/password"},
        compare("eq", read("/user/password"), {"literal": "guess"}),
        compare("eq", read("/user"), {"literal": {}}),
        {
            "kind": "forall",
            "step": "s",
            "list": "/users",
            "item": "/password",
            "op": "eq",
            "right": {"literal": None},
        },
    ],
)
def test_a_leaked_secret_is_detected_but_never_stored(check):
    (result,) = run(check, body=BODY | {"users": [BODY["user"]]})
    assert result.outcome == "violated"
    assert "hash" not in json.dumps(result.model_dump())


def test_overall_reports_a_violation_before_missing_evidence():
    holds = {"kind": "status", "step": "s", "in": [200]}
    broken = {"kind": "status", "step": "s", "in": [201]}
    missing = compare("eq", read("/missing"), {"literal": 1})
    assert overall(run(holds)) == "consistent"
    assert overall(run(holds, forall("/empty"))) == "not_triggered"
    assert overall(run(holds, forall("/empty"), missing)) == "inconclusive"
    assert overall(run(missing, broken)) == "conflict"
