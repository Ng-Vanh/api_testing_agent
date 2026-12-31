"""Deterministic schema cases. Missing semantic fixtures are BLOCKED, never invented as valid IDs."""

import copy
import hashlib

from app.contracts import AbstractTestCase, ExecutionPlan, PlanStep, TestObjective
from app.engine.coverage.targets import body_schema, fields_for
from app.engine.execution.resource_registry import ResourceRegistry
from app.engine.spec.merge import merge_all_of


def example_value(schema, name="", depth=0):
    if depth > 12 or "$ref" in schema:
        raise ValueError("Recursive or unresolved input schema requires a request template")
    schema = merge_all_of(schema)
    if schema.get("enum"):
        return copy.deepcopy(schema["enum"][0])
    if name.lower().endswith(("id", "ids")) or schema.get("pattern") == "^[0-9a-fA-F]{24}$":
        raise ValueError(f"Real fixture binding required for {name}")
    for key in ("example", "default"):
        if key in schema:
            return copy.deepcopy(schema[key])
    if schema.get("examples"):
        return copy.deepcopy(schema["examples"][0])
    kind = schema.get("type", "object" if "properties" in schema else "string")
    if kind == "object":
        return {
            k: example_value(s, k, depth + 1)
            for k, s in schema.get("properties", {}).items()
            if not s.get("readOnly") and k in schema.get("required", [])
        }
    if kind == "array":
        count = max(1, schema.get("minItems", 0))
        if count > 100:
            raise ValueError("Array fixture exceeds generator bound")
        return [example_value(schema.get("items", {}), "", depth + 1) for _ in range(count)]
    if kind in ("integer", "number"):
        low = schema.get("minimum", 1)
        if schema.get("exclusiveMinimum") is True:
            low += 1
        elif isinstance(schema.get("exclusiveMinimum"), (int, float)) and not isinstance(
            schema["exclusiveMinimum"], bool
        ):
            low = schema["exclusiveMinimum"] + 1
        value = min(low, schema.get("maximum", low))
        multiple = schema.get("multipleOf", 1)
        import math

        return math.ceil(value / multiple) * multiple
    if kind == "boolean":
        return True
    if kind == "null":
        return None
    if schema.get("pattern"):
        raise ValueError("Pattern needs an explicit example or request template")
    formats = {
        "email": "api-test@example.test",
        "date": "2030-01-02",
        "date-time": "2030-01-02T12:00:00Z",
        "uuid": "00000000-0000-4000-8000-000000000001",
    }
    value = formats.get(schema.get("format"), "sample")
    length = schema.get("minLength", 0)
    if length > 1000:
        raise ValueError("String fixture exceeds generator bound")
    return value.ljust(length, "a")[: schema.get("maxLength", max(len(value), length))]


def baseline(endpoint, profile):
    template = ResourceRegistry(profile.fixtures).render(
        copy.deepcopy(profile.request_templates.get(endpoint.operation_id, {}))
    )
    if endpoint.request_body and "body" not in template:
        if not body_schema(endpoint):
            raise ValueError("Only JSON request body generation is currently supported")
        template["body"] = example_value(body_schema(endpoint))
    for location, field, schema, required in fields_for(endpoint):
        if location == "body":
            continue
        section = template.setdefault("headers" if location == "header" else location, {})
        if field not in section and required:
            section[field] = example_value(schema, field)
    return template


def mutate(template, target, endpoint):
    selector = target.selector
    if not selector.get("mutation"):
        return
    location, field, mutation = (selector[k] for k in ("location", "field", "mutation"))
    section = template.setdefault("headers" if location == "header" else location, {})
    schema = next(s for loc, key, s, _ in fields_for(endpoint) if (loc, key) == (location, field))
    if mutation == "missing":
        section.pop(field, None)
    elif mutation == "type":
        section[field] = [] if schema.get("type") != "array" else "invalid-array"
    elif mutation == "enum":
        kind = schema.get("type")
        candidates = (
            range(10000, 11000)
            if kind in ("integer", "number")
            else ("__invalid_enum_" + str(i) for i in range(1000))
        )
        section[field] = next(v for v in candidates if v not in schema["enum"])
    else:
        key = mutation.removeprefix("outside_")
        value = schema[key]
        if mutation.startswith("outside_"):
            value += -1 if key.startswith("min") else 1
        if key.endswith("Length"):
            if not 0 <= value <= 1000:
                raise ValueError("String boundary exceeds generator bound")
            section[field] = "a" * value
        elif key.endswith("Items"):
            if not 0 <= value <= 100:
                raise ValueError("Array boundary exceeds generator bound")
            current = section.get(field)
            item = current[0] if isinstance(current, list) and current else None
            section[field] = [
                copy.deepcopy(item) if item is not None else example_value(schema.get("items", {}))
                for _ in range(value)
            ]
        else:
            section[field] = value


def generate_case(target, endpoint, profile, *, seed=0):
    key = hashlib.sha256(f"{seed}:{target.target_id}".encode()).hexdigest()[:20]
    case_id = "case-" + key
    template = baseline(endpoint, profile)
    mutate(template, target, endpoint)
    objective = TestObjective(
        **{k: getattr(target, k) for k in ("target_id", "operation_id", "intent", "description")}
    )
    case = AbstractTestCase(case_id=case_id, objective=objective)
    plan = ExecutionPlan(
        case_id=case_id,
        intent=target.intent,
        intent_target=target,
        steps=[
            PlanStep(
                step_id=case_id + ".action",
                role="action",
                operation_id=endpoint.operation_id,
                request_template=template,
            )
        ],
    )
    if endpoint.operation_id in profile.case_plans:
        plan = ExecutionPlan.model_validate(
            copy.deepcopy(profile.case_plans[endpoint.operation_id])
        )
        plan.case_id, plan.intent, plan.intent_target = case_id, target.intent, target
        primary = next(
            s for s in plan.steps if s.role == "action" and s.operation_id == endpoint.operation_id
        )
        primary.request_template, primary.bindings = template, {}
        if target.intent == "invalid":
            primary.assertions = []
    return {"case": case, "plan": plan}
