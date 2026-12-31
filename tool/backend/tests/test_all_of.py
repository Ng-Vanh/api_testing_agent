"""allOf handling: the merged view guides sampling, the original schema decides validity."""

import pytest

from app.contracts import EndpointSpec
from app.engine.spec.merge import SchemaConflict, merge_all_of
from app.generation.core import Options, build_case, plan


def endpoint(schema, version="3.0.3"):
    return EndpointSpec(
        operation_id="createItem",
        method="POST",
        path="/items",
        provenance="fixture",
        openapi_version=version,
        request_body={"required": True, "content": {"application/json": {"schema": schema}}},
        responses={"201": {"description": "Created"}},
    )


def cases(schema, version="3.0.3"):
    item = endpoint(schema, version)
    return {
        (target.selector.get("field"), target.selector.get("mutation")): build_case(e, target)
        for e, target in plan([item], Options(spec_id="0" * 64, max_cases=500))
    }


BASE = {
    "type": "object",
    "required": ["name"],
    "properties": {"name": {"type": "string", "minLength": 2}},
}
STOCK = {
    "type": "object",
    "required": ["quantity"],
    "properties": {
        "quantity": {"type": "integer", "minimum": 1},
        "name": {"type": "string", "maxLength": 5},
    },
}


@pytest.mark.parametrize("version", ["3.0.3", "3.1.0"])
def test_required_fields_and_shared_property_from_both_branches(version):
    result = cases({"allOf": [BASE, STOCK]}, version)
    body = result[None, None]["request"]["body"]
    assert set(body) == {"name", "quantity"}
    assert 2 <= len(body["name"]) <= 5
    for key in [
        ("name", "missing"),
        ("quantity", "missing"),
        ("name", "minLength"),
        ("name", "maxLength"),
        ("name", "outside_minLength"),
        ("name", "outside_maxLength"),
        ("quantity", "outside_minimum"),
        ("quantity", "type"),
    ]:
        assert result[key]["feasibility"]["status"] == "SAT", (key, result[key]["warnings"])


def test_wrapped_property_keeps_its_enum_targets():
    kind = {"description": "Loại", "allOf": [{"type": "string", "enum": ["a", "b"]}]}
    result = cases({"type": "object", "required": ["kind"], "properties": {"kind": kind}})
    assert result[None, None]["request"] == {"body": {"kind": "a"}}
    assert result["kind", "enum"]["validation"]["errors"] == [("body", "kind", "enum")]


@pytest.mark.parametrize(
    "branch",
    [
        {"properties": {"name": {"type": "integer"}}},
        {"additionalProperties": False, "properties": {"other": {"type": "string"}}},
        {"type": "array"},
    ],
)
def test_conflicting_branches_are_unsupported_without_breaking_the_plan(branch):
    result = cases({"allOf": [BASE, branch]})
    assert set(result) == {(None, None)}
    assert result[None, None]["feasibility"]["status"] == "UNSUPPORTED"


def test_recursive_branch_is_unsupported():
    with pytest.raises(SchemaConflict):
        merge_all_of({"allOf": [{"$ref": "#/components/schemas/Node"}]})


def test_merge_keeps_the_tightest_bounds_and_only_optional_fields_of_a_closed_branch():
    merged = merge_all_of(
        {
            "allOf": [
                {"type": "number", "minimum": 1, "maximum": 9},
                {"type": "integer", "minimum": 3, "maximum": 20},
            ]
        }
    )
    assert merged == {"type": "integer", "minimum": 3, "maximum": 9}
    closed = merge_all_of(
        {
            "allOf": [
                {"properties": {"a": {"type": "string"}, "b": {"type": "string"}}},
                {"properties": {"a": {"type": "string"}}, "additionalProperties": False},
            ]
        }
    )
    assert set(closed["properties"]) == {"a"}


def test_ambiguous_exclusive_flags_are_rejected():
    with pytest.raises(SchemaConflict):
        merge_all_of(
            {
                "allOf": [
                    {"type": "integer", "minimum": 1, "exclusiveMinimum": True},
                    {"type": "integer", "minimum": 5},
                ]
            }
        )
