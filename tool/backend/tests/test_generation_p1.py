"""Acceptance fixtures have explicit expected data, independent of generator rules."""

from pathlib import Path

import pytest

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
