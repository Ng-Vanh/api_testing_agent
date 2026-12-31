import copy
import json
from collections import Counter

import pytest
from test_obligation_pilot_data import PILOT, proposals

from app.contracts import EndpointSpec
from app.engine.spec import analyze
from app.obligations.model import Obligation
from app.obligations.triage import request_features, triage

SPEC = PILOT.parents[2] / "QAirline/specs/qairline_openapi.json"


@pytest.fixture(scope="module")
def pilot():
    checks = json.loads((PILOT / "engine-checks.json").read_text())
    items = [
        (Obligation.model_validate(item).model_copy(update={"id": key}), checks[key])
        for key, item in proposals().items()
    ]
    return triage(items, analyze(SPEC))


def test_never_merges_two_rules_that_were_separate_by_hand(pilot):
    groups, waiting = pilot
    manual = json.loads((PILOT / "manual-groups.json").read_text())["groups"]
    owner = {key: name for name, members in manual.items() for key in members}
    conflicts = [g for g in groups if g.outcome == "conflict"]
    assert sum(len(g.members) for g in conflicts) == len(owner) == 29
    for group in conflicts:
        assert len({owner[key] for key in group.members}) == 1, group.members
    # Ten groups by hand. The extra one splits an unknown aircraft from an unknown airport.
    assert len(conflicts) == 11
    assert waiting == ["3:booking-overbooking-rejected"]


def test_order_follows_evidence_then_outcome(pilot):
    groups, _ = pilot
    ranks = [g.rank for g in groups]
    assert ranks == sorted(ranks)
    assert Counter(ranks) == {1: 6, 2: 3, 3: 2, 4: 30, 5: 12}
    assert all((g.rank <= 3) == (g.outcome == "conflict") for g in groups)
    first = [g.server_error for g in groups if g.rank == 1]
    assert first == sorted(first, reverse=True)
    # One hypothesis agrees with two explicit proposals about the leaked hash.
    leak = next(g for g in groups if "password" in g.key and g.outcome == "conflict")
    assert (leak.level, len(leak.members)) == ("explicit", 5)


def test_agreeing_rules_about_the_same_number_stay_apart(pilot):
    groups, _ = pilot
    home = {key: g.key for g in groups for key in g.members}
    assert home["1:booking-decrements-seats"] == home["2:booking-seats-decrease"]
    assert home["1:booking-decrements-seats"] != home["1:booking-overbook-rejected"]
    assert home["1:booking-cancel-restores-seats"] != home["2:booking-double-cancel"]


ENDPOINT = EndpointSpec(
    operation_id="createTrip",
    method="POST",
    path="/trips",
    provenance="fixture",
    request_body={
        "content": {
            "application/json": {
                "schema": {
                    "type": "object",
                    "required": ["code"],
                    "properties": {
                        "code": {"type": "string"},
                        "kind": {"type": "string", "enum": ["a", "b"]},
                        "fromId": {"type": "string"},
                        "toId": {"type": "string"},
                        "start": {"type": "string", "format": "date-time"},
                        "end": {"type": "string", "format": "date-time"},
                        "seatCount": {"type": "integer"},
                        "riders": {"type": "array", "items": {"type": "string"}},
                    },
                }
            }
        }
    },
    responses={"201": {"description": "Created"}},
)


def step(name, body):
    request = {"body": body}
    return {"id": name, "operation_id": "createTrip", "role": "action", "request": request}


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"code": "x"}, set()),
        ({"code": "x", "kind": "z"}, {"enum:kind"}),
        ({"kind": "a"}, {"missing:code"}),
        ({"code": "x", "fromId": "f" * 24}, {"unknown:fromid"}),
        ({"code": "x", "fromId": {"generate": "object_id"}}, {"unknown:fromid"}),
        ({"code": "x", "fromId": {"fixture": "missing.id"}}, {"unknown:fromid"}),
        ({"code": "x", "fromId": {"fixture": "stop.id"}}, set()),
        (
            {"code": "x", "fromId": {"fixture": "s.id"}, "toId": {"fixture": "s.id"}},
            {"same:fromid,toid"},
        ),
        (
            {"code": "x", "start": "2030-01-02T10:00:00Z", "end": "2030-01-02T09:00:00Z"},
            {"order:start,end"},
        ),
        ({"code": "x", "seatCount": -1}, {"negative:seatcount"}),
        ({"code": "x", "seatCount": 3, "riders": ["a"]}, {"count:seatcount"}),
        ({"code": "x", "seatCount": 1, "riders": ["a"]}, set()),
    ],
)
def test_unusual_parts_of_a_request_are_named(body, expected):
    obligation = Obligation.model_validate(
        {
            "id": "x",
            "title": "x",
            "evidence": {"level": "structural"},
            "steps": [step("s", body)],
            "checks": [{"kind": "status", "step": "s", "in": [400]}],
        }
    )
    assert request_features(obligation, obligation.steps[0], ENDPOINT) == expected


def test_unexplained_conflicts_are_never_merged():
    base = {
        "id": "one",
        "title": "x",
        "evidence": {"level": "hypothesis"},
        "steps": [step("s", {"code": "x"})],
        "checks": [{"kind": "status", "step": "s", "in": [400]}],
    }
    trial = {
        "outcome": "conflict",
        "server_errors": [],
        "runs": [
            {
                "outcome": "conflict",
                "checks": [{"index": 0, "kind": "status", "outcome": "violated", "actual": "201"}],
            }
        ],
    }
    items = [
        (Obligation.model_validate(base | {"id": name}), copy.deepcopy(trial))
        for name in ("one", "two")
    ]
    groups, _ = triage(items, [ENDPOINT])
    assert [g.members for g in groups] == [["one"], ["two"]]
