import copy
import json

import pytest
from pydantic import ValidationError
from test_obligation_pilot_data import proposals

from app.obligations.model import Obligation

LOAN = {
    "id": "loan-lowers-copies",
    "title": "Creating a loan lowers copies by one",
    "evidence": {"level": "hypothesis"},
    "steps": [
        {
            "id": "before",
            "operation_id": "getBook",
            "role": "setup",
            "request": {"path": {"id": {"fixture": "book.id"}}},
        },
        {
            "id": "loan",
            "operation_id": "createLoan",
            "role": "action",
            "request": {"body": {"bookId": {"request": ["before", "/path/id"]}}},
        },
    ],
    "checks": [{"kind": "status", "step": "loan", "in": [201]}],
}


def changed(**parts):
    return copy.deepcopy(LOAN) | parts


def nested(depth):
    value = {"literal": 1}
    for _ in range(depth - 1):
        value = {"len": value}
    return value


def compare(left):
    return [{"kind": "compare", "op": "eq", "left": left, "right": {"literal": 1}}]


def test_reads_every_saved_proposal_without_losing_content():
    for item in proposals().values():
        parsed = Obligation.model_validate(item)
        assert json.loads(parsed.canonical()) == item


def test_digest_ignores_wording_but_not_behaviour():
    base = Obligation.model_validate(LOAN)
    assert Obligation.model_validate(changed(title="Khác")).digest() == base.digest()
    other = changed(checks=[{"kind": "status", "step": "loan", "in": [200]}])
    assert Obligation.model_validate(other).digest() != base.digest()


def test_limits_accept_the_boundary():
    steps = [LOAN["steps"][1] | {"id": f"s{i}", "request": {}} for i in range(12)]
    checks = [{"kind": "status", "step": "s0", "in": [200]}] * 20
    Obligation.model_validate(changed(steps=steps, checks=checks))
    Obligation.model_validate(changed(checks=compare(nested(6))))


@pytest.mark.parametrize(
    ("parts", "message"),
    [
        ({"note": "x"}, "Extra inputs"),
        ({"steps": [LOAN["steps"][1] | {"id": f"s{i}", "request": {}} for i in range(13)]}, "12"),
        ({"checks": [LOAN["checks"][0]] * 21}, "20"),
        ({"checks": compare(nested(7))}, "deeper than 6"),
        ({"checks": compare({"eval": "1+1"})}, "Unknown expression"),
        ({"checks": compare({"literal": 1, "len": {"literal": 1}})}, "exactly one key"),
        ({"checks": compare({"response": ["later", "/x"]})}, "unknown step"),
        ({"checks": compare({"response": ["loan", "x"]})}, "JSON Pointer"),
        ({"checks": compare({"add": [{"literal": 1}]})}, "two expressions"),
        ({"checks": [{"kind": "script", "step": "loan"}]}, "does not match any"),
        ({"checks": [{"kind": "status", "step": "loan", "in": [201], "x": 1}]}, "Extra inputs"),
        ({"checks": [{"kind": "status", "step": "loan", "in": ["201"]}]}, "valid integer"),
        ({"steps": list(reversed(LOAN["steps"]))}, "not an earlier step"),
        ({"steps": [LOAN["steps"][0]], "checks": LOAN["checks"]}, "unknown step"),
        ({"steps": [LOAN["steps"][0]] * 2}, "Duplicate step"),
        ({"title": "x" * 301}, "300"),
    ],
)
def test_rejects_unknown_fields_and_structures_over_the_limit(parts, message):
    with pytest.raises(ValidationError, match=message):
        Obligation.model_validate(changed(**parts))


@pytest.mark.parametrize(
    ("request_data", "message"),
    [
        ({"headers": {"Authorization": "x"}}, "path"),
        ({"body": {"p": {"generate": "shell"}}}, "Unknown generator"),
        ({"path": []}, "must be an object"),
        ({"body": {"p": {"from": ["before", "x"]}}}, "JSON Pointer"),
        ({"body": {"text": "a" * 20_001}}, "too large"),
    ],
)
def test_rejects_requests_outside_the_format(request_data, message):
    steps = copy.deepcopy(LOAN["steps"])
    steps[1]["request"] = request_data
    with pytest.raises(ValidationError, match=message):
        Obligation.model_validate(changed(steps=steps))


def test_data_that_only_resembles_a_reference_stays_data():
    steps = copy.deepcopy(LOAN["steps"])
    steps[1]["request"] = {"body": {"range": {"from": "2030-01-01"}, "x": {"literal": {"from": 1}}}}
    Obligation.model_validate(changed(steps=steps))
