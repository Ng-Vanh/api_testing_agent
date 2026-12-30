"""Acceptance fixtures have explicit expected data, independent of generator rules."""

from pathlib import Path

import pytest

from app.contracts import EndpointSpec
from app.engine.spec import analyze
from app.generation.core import Options, build_case, plan
from app.generation.store import Library

SPEC = Path(__file__).parent / "fixtures/generation_p1.json"


@pytest.fixture(scope="module")
def outcomes():
    endpoints = analyze(SPEC)
    options = Options(spec_id="0" * 64, seed=13)
    return {
        (target.operation_id, target.selector.get("mutation")): build_case(endpoint, target)
        for endpoint, target in plan(endpoints, options)
    }


def test_required_empty_array_is_a_valid_request(outcomes):
    case = outcomes["emptyArray", None]
    assert case["request"] == {"body": {"items": []}}
    assert case["readiness"] == "ready"


def test_fills_min_properties_from_optional_writable_fields():
    options = Options(spec_id="0" * 64, operations=["patchResource"])
    cases = [build_case(endpoint, target) for endpoint, target in plan(analyze(SPEC), options)]
    valid = next(case for case in cases if case["intent"] == "valid")
    assert valid["request"] == {"body": {"name": "sample"}}
    assert valid["validation"]["valid"]
    assert valid["variables"] == {}

    negative = next(case for case in cases if case["selector"].get("field") == "category")
    assert negative["request"] == {"body": {"category": []}}
    assert negative["validation"]["errors"] == [("body", "category", "type")]
    assert negative["validation"]["valid"]


def test_llm_body_data_keeps_path_and_body_fixtures():
    schema = {
        "type": "object",
        "required": ["ownerId", "name"],
        "properties": {"ownerId": {"type": "integer"}, "name": {"type": "string"}},
    }
    endpoint = EndpointSpec(
        operation_id="updateResource",
        method="PATCH",
        path="/resources/{id}",
        provenance="fixture",
        parameters=[{"name": "id", "in": "path", "required": True, "schema": {"type": "integer"}}],
        request_body={"required": True, "content": {"application/json": {"schema": schema}}},
        responses={"200": {"description": "Updated"}},
    )
    _, target = plan([endpoint], Options(spec_id="0" * 64, kinds=["valid"]))[0]
    proposal = {"body": {"name": "Updated label"}}
    case = build_case(endpoint, target, proposal)
    assert case["strategy"] == "llm-assisted"
    assert case["request"] == {
        "path": {"id": "{{id}}"},
        "body": {"ownerId": "{{ownerId}}", "name": "Updated label"},
    }
    assert case["variables"] == {"id": "integer", "ownerId": "integer"}

    changed_owner = {"body": {"ownerId": 92, "name": "Updated label"}}
    assert build_case(endpoint, target, changed_owner)["strategy"] == "schema-only"


@pytest.mark.parametrize(
    ("mutation", "expected"), [("outside_maximum", 12), ("outside_minimum", 0)]
)
def test_numeric_candidate_only_breaks_one_constraint(outcomes, mutation, expected):
    case = outcomes["boundedQuantity", mutation]
    assert case["request"] == {"body": {"qty": expected}}
    assert case["validation"]["valid"]


def test_distinguishes_infeasible_from_missing_input(outcomes):
    impossible = outcomes["enumQuantity", "outside_maximum"]
    assert impossible["feasibility"]["status"] == "UNSAT"
    assert impossible["readiness"] == "unsupported"
    unresolved = outcomes["readResource", None]
    assert unresolved["feasibility"]["status"] == "SAT"
    assert unresolved["readiness"] == "needs_input"
    assert unresolved["validation"]["scope"] == "example_values"


def test_distinguishes_search_failure_from_an_unsupported_media_type(outcomes, tmp_path):
    # A type mutation that also breaks enum is rejected. This check does not prove UNSAT.
    wrong_type = outcomes["enumQuantity", "type"]
    assert wrong_type["feasibility"]["status"] == "UNKNOWN"
    assert not wrong_type["validation"]["valid"]

    data = SPEC.read_text().replace("application/json", "application/xml")
    spec = tmp_path / "xml.json"
    spec.write_text(data)
    options = Options(spec_id="0" * 64, operations=["emptyArray"], kinds=["valid"])
    endpoint, target = plan(analyze(spec), options)[0]
    assert build_case(endpoint, target)["feasibility"]["status"] == "UNSUPPORTED"


def test_revalidates_the_concrete_request_after_binding(tmp_path):
    library = Library(tmp_path)
    spec = library.upload(SPEC.name, SPEC.read_text())
    job = library.enqueue(Options(spec_id=spec["id"], operations=["readResource"], max_cases=1))
    assert library.work_once()
    case = library.detail(job["id"])["cases"][0]
    assert library.validate_inputs(job["id"], case["case_id"], {"resourceId": 5})["valid"]
    assert not library.validate_inputs(job["id"], case["case_id"], {"resourceId": 0})["valid"]
    with pytest.raises(ValueError, match="resourceId"):
        library.validate_inputs(job["id"], case["case_id"], {"resourceId": "5"})


def test_preview_and_saved_plan_distinguish_budget_and_intent(tmp_path):
    library = Library(tmp_path)
    spec = library.upload(SPEC.name, SPEC.read_text())
    natural = ["emptyArray", "boundedQuantity", "enumQuantity", "readResource"]
    common = dict(spec_id=spec["id"], operations=natural, max_cases=3, seed=13)
    wide = library.preview(Options(**common))
    deep_options = Options(**common, allocation="depth")
    deep = library.preview(deep_options)
    assert len({target["operation_id"] for target in wide["targets"]}) == 3
    assert {target["intent"] for target in deep["targets"]} == {"valid", "invalid", "boundary"}
    assert deep["plan"]["selected"] == 3
    assert deep["plan"]["budget_excluded"] == deep["available"] - 3
    job = library.enqueue(deep_options)
    assert library.work_once()
    suite = library.detail(job["id"])
    assert suite["plan"] == deep["plan"]
    assert [c["case_id"] for c in suite["cases"]] == [t["target_id"] for t in deep["targets"]]
