"""Gate 3: checks that accept any response are recognised without sending anything."""

import time

import pytest
from test_obligation_trial import LIFECYCLE, READ, obligation, session, status, step
from test_obligation_trial import api as api
from test_obligation_trial import endpoints as endpoints

from app.obligations.evaluate import Observation
from app.obligations.mutate import sensitivity
from app.obligations.triage import triage

STEP = [step("get", "getBook", path={"id": "b1"})]
BOOK = {"id": "b1", "seats": 149, "tags": ["a", "b"], "owner": {"name": "An"}}


def seen(body, code=200):
    return {"get": Observation(status=code, request={}, has_json=True, json_body=body)}


def compare(op, left, right):
    return {"kind": "compare", "op": op, "left": left, "right": right}


SEATS = {"response": ["get", "/seats"]}


@pytest.mark.parametrize(
    "check",
    [
        compare("eq", SEATS, SEATS),
        compare("ge", {"len": {"response": ["get", "/tags"]}}, {"literal": 0}),
        compare("eq", {"literal": 1}, {"literal": 1}),
    ],
    ids=["compares a value with itself", "length is never negative", "reads no response"],
)
def test_checks_that_accept_anything_are_vacuous(check):
    found = sensitivity(obligation(STEP, check), seen(BOOK))
    assert (found.level, found.blind_checks) == ("vacuous", [0])


@pytest.mark.parametrize(
    "check",
    [
        compare("eq", SEATS, {"literal": 149}),
        compare("ge", SEATS, {"literal": 0}),
        compare("eq", {"len": {"response": ["get", "/tags"]}}, {"literal": 2}),
        {"kind": "exists", "step": "get", "pointer": "/owner/name"},
        {"kind": "absent", "step": "get", "pointer": "/owner/password"},
        {
            "kind": "not_contains",
            "step": "get",
            "list": "/tags",
            "item": "",
            "right": {"literal": "z"},
        },
        {
            "kind": "contains",
            "step": "get",
            "list": "/tags",
            "item": "",
            "right": {"literal": "a"},
        },
    ],
    ids=lambda c: c["kind"] + c.get("op", ""),
)
def test_checks_that_notice_a_wrong_value_are_strong(check):
    assert sensitivity(obligation(STEP, check), seen(BOOK)).model_dump() == {
        "level": "strong",
        "blind_checks": [],
    }


def test_a_value_that_must_not_appear_is_tried_even_in_an_empty_list():
    check = {
        "kind": "not_contains",
        "step": "get",
        "list": "",
        "item": "/id",
        "right": {"literal": "gone"},
    }
    assert sensitivity(obligation(STEP, check), seen([])).level == "strong"


def test_status_and_blind_checks_are_told_apart():
    found = sensitivity(
        obligation(STEP, status("get", 200), compare("eq", SEATS, SEATS)), seen(BOOK)
    )
    assert (found.level, found.blind_checks) == ("status_only", [1])


def test_a_long_list_does_not_hide_the_value_or_take_long():
    rows = [{"id": i, **{f"f{n}": n for n in range(20)}} for i in range(200)]
    check = compare("eq", {"response": ["get", "/rows/199/f19"]}, {"literal": 19})
    started = time.monotonic()
    blind = compare("eq", {"len": {"response": ["get", "/rows"]}}, {"literal": 200})
    found = sensitivity(obligation(STEP, check, blind), seen({"rows": rows}))
    assert found.level == "strong" and found.blind_checks == []
    assert time.monotonic() - started < 5


def test_recorded_response_is_not_modified():
    body = {"rows": [{"id": 1}], "n": 1}
    observations = seen(body)
    sensitivity(obligation(STEP, compare("eq", SEATS, SEATS), status("get", 200)), observations)
    assert observations["get"].json_body == {"rows": [{"id": 1}], "n": 1}


def test_trials_measure_it_and_vacuous_ones_never_reach_a_reviewer(api, endpoints):
    trial = session(api, endpoints)
    blind = obligation(READ.model_dump(by_alias=True)["steps"], compare("eq", *[TITLE] * 2))
    results = {
        name: trial.run(item).model_dump(mode="json")
        for name, item in {"read": READ, "life": LIFECYCLE, "blind": blind}.items()
    }
    levels = {name: r["sensitivity"]["level"] for name, r in results.items()}
    assert levels == {"read": "strong", "life": "status_only", "blind": "vacuous"}
    items = [
        (item.model_copy(update={"id": name}), results[name])
        for name, item in {"read": READ, "life": LIFECYCLE, "blind": blind}.items()
    ]
    groups, waiting = triage(items, endpoints)
    assert [(g.rank, g.members) for g in groups] == [(4, ["read"]), (5, ["life"])]
    assert waiting == ["blind"]


TITLE = {"response": ["get", "/title"]}


def test_a_conflict_is_never_dropped(api, endpoints):
    api.fault = "delete-noop"
    result = session(api, endpoints).run(LIFECYCLE)
    assert result.outcome == "conflict" and result.sensitivity is None
