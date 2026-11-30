import hashlib

from app.contracts import CoverageTarget


def fields_for(endpoint):
    fields = []
    for parameter in endpoint.parameters:
        if parameter.get("in") in ("path", "query", "header"):
            fields.append(
                (
                    parameter["in"],
                    parameter["name"],
                    parameter.get("schema", {}),
                    parameter.get("required", False),
                )
            )
    schema = body_schema(endpoint)
    for key, value in schema.get("properties", {}).items():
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


def targets_for(endpoints, scenarios=()):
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
