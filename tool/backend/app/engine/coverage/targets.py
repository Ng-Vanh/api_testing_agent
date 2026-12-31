import hashlib
import re

from app.contracts import CoverageTarget
from app.engine.spec.merge import merged_or_original


def fields_for(endpoint):
    fields = []
    for parameter in endpoint.parameters:
        if parameter.get("in") in ("path", "query", "header"):
            fields.append(
                (
                    parameter["in"],
                    parameter["name"],
                    merged_or_original(parameter.get("schema", {})),
                    parameter.get("required", False),
                )
            )
    schema = merged_or_original(body_schema(endpoint))
    for key, value in schema.get("properties", {}).items():
        value = merged_or_original(value)
        if not value.get("readOnly"):
            fields.append(("body", key, value, key in schema.get("required", [])))
    return fields


def body_schema(endpoint):
    content = (endpoint.request_body or {}).get("content", {})
    return content.get("application/json", {}).get("schema", {})


def make_target(operation_id, dimension, intent="valid", selector=None, *, selectable=True):
    import json

    selector = selector or {}
    key = json.dumps([operation_id, dimension, intent, selector], sort_keys=True)
    return CoverageTarget(
        target_id=hashlib.sha256(key.encode()).hexdigest()[:20],
        operation_id=operation_id,
        dimension=dimension,
        intent=intent,
        selector=selector,
        selectable=selectable,
        description=f"{operation_id}: {dimension} {intent} {selector}",
    )


OBJECT_ID = "^[0-9a-fA-F]{24}$"


def names_resource(location, field, schema):
    """Whether a value selects an existing resource, judged from the contract alone.

    A closed value set (enum/const) cannot be given a value that is both valid and absent.
    A body's own `id` belongs to the resource being written, so it is not a reference.
    """
    if schema.get("type") not in ("string", "integer") or {"enum", "const"} & schema.keys():
        return False
    if location == "path":
        return True
    return location == "body" and (
        bool(re.search(r".(?:ID|Id|_id)$", field)) or schema.get("pattern") == OBJECT_ID
    )


def targets_for(endpoints, scenarios=(), *, unknown_resources=False):
    """`unknown_resources` stays off for the M4 research flow so its numbers stay comparable."""
    result = []
    for endpoint in endpoints:
        op = endpoint.operation_id
        result.extend([make_target(op, "operation", selectable=False), make_target(op, "intent")])
        for status in endpoint.responses:
            result.append(make_target(op, "status", selector={"status": status}, selectable=False))
        for location, field, schema, required in fields_for(endpoint):
            base = {"location": location, "field": field}
            result.append(make_target(op, "parameter", selector=base, selectable=False))
            if required and location != "path":
                result.append(make_target(op, "intent", "invalid", {**base, "mutation": "missing"}))
            if unknown_resources and names_resource(location, field, schema):
                result.append(
                    make_target(op, "intent", "invalid", {**base, "mutation": "unknown_resource"})
                )
            if schema.get("type") and location == "body":
                result.append(make_target(op, "intent", "invalid", {**base, "mutation": "type"}))
            if schema.get("enum"):
                result.append(make_target(op, "intent", "invalid", {**base, "mutation": "enum"}))
            for bound in ("minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems"):
                if bound in schema:
                    result.append(
                        make_target(op, "boundary", "boundary", {**base, "mutation": bound})
                    )
                    if not bound.startswith("min") or schema[bound] > 0 or bound == "minimum":
                        result.append(
                            make_target(
                                op, "boundary", "invalid", {**base, "mutation": "outside_" + bound}
                            )
                        )
    for key, plan in scenarios:
        result.append(
            make_target(plan.steps[0].operation_id, "sequence", plan.intent, {"scenario_id": key})
        )
    return result
