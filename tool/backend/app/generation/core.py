"""Plan and validate requests using only the uploaded contract."""

import copy
import hashlib
import json
import re
from collections import deque
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.engine.coverage.targets import OBJECT_ID, body_schema, fields_for, targets_for
from app.engine.generation.case_generator import example_value, mutate
from app.engine.generation.intent_validator import request_errors, validate_intent, validator_for
from app.engine.spec.merge import SchemaConflict, merge_all_of, merged_or_original
from app.generation.constraints import NoWitness, UnsupportedConstraint, numeric_outside
from app.storage import SENSITIVE


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spec_id: str = Field(pattern="^[0-9a-f]{64}$")
    operations: list[str] = Field(default_factory=list, max_length=500)
    kinds: list[Literal["valid", "invalid", "boundary"]] = Field(
        default_factory=lambda: ["valid", "invalid", "boundary"], min_length=1
    )
    seed: int = 0
    max_cases: int = Field(default=50, ge=1, le=500)
    mode: Literal["schema-only", "llm-assisted"] = "schema-only"
    allocation: Literal["breadth", "depth"] = "breadth"
    llm_max_calls: int = Field(default=5, ge=1, le=30)
    llm_token_budget: int = Field(default=16000, ge=1000, le=200000)


def plan(endpoints, options):
    indexed = {e.operation_id: e for e in endpoints}
    if set(options.operations) - indexed.keys():
        raise ValueError("Phạm vi chứa operation không thuộc đặc tả")
    groups = []
    by_intent = {kind: deque() for kind in ("valid", "invalid", "boundary")}
    for op in dict.fromkeys(options.operations or indexed):
        candidates = [
            t
            for t in targets_for([indexed[op]], unknown_resources=True)
            if t.selectable and t.intent in options.kinds
        ]
        candidates.sort(
            key=lambda t: (
                t.intent != "valid",
                hashlib.sha256(f"{options.seed}:{t.target_id}".encode()).digest(),
            )
        )
        if candidates:
            groups.append(iter(candidates))
    queue = deque(groups)
    result = []
    while queue:
        group = queue.popleft()
        target = next(group, None)
        if target:
            result.append((indexed[target.operation_id], target))
            by_intent[target.intent].append(result[-1])
            queue.append(group)
    if options.allocation == "depth":
        # Cycle through intents so the first budget slice covers all available techniques.
        # Prefer multiple distinct objectives over the first positive of every operation.
        groups = deque(by_intent[k] for k in ("valid", "invalid", "boundary") if by_intent[k])
        result = []
        while groups:
            group = groups.popleft()
            result.append(group.popleft())
            if group:
                groups.append(group)
    return result


def fixture_name(name):
    return name.lower().replace("-", "_") in SENSITIVE or bool(
        re.search(r"(?:^id$|ID$|Id$|_id$)", name)
    )


def sample(
    endpoint,
    schema,
    name,
    variables,
    reference=False,
    depth=0,
    budget=None,
    *,
    preferred_property=None,
):
    budget = [2000] if budget is None else budget
    budget[0] -= 1
    if budget[0] < 0:
        raise ValueError("Request mẫu quá lớn")
    if depth > 12 or "$ref" in schema:
        raise UnsupportedConstraint("Schema đệ quy cần chuẩn bị dữ liệu thủ công")
    original = schema
    try:
        schema = merge_all_of(schema)
    except SchemaConflict as exc:
        raise UnsupportedConstraint(str(exc)) from exc
    kind = schema.get("type")
    refers = reference or fixture_name(name) or schema.get("pattern") == OBJECT_ID
    if refers and kind in ("integer", "string"):
        # A witness is used only for local validation. The artifact carries a variable, even
        # when the spec gives an example: an example ID need not exist in the environment.
        variables[name] = kind
    if any(k in schema for k in ("oneOf", "anyOf", "not", "if")) or isinstance(kind, list):
        raise UnsupportedConstraint("Schema kết hợp cần review thủ công")
    candidates = [schema[k] for k in ("example", "default", "const") if k in schema]
    candidates += list(schema.get("examples", [])) + list(schema.get("enum", []))
    for value in candidates:
        if validator_for(endpoint, original).is_valid(value):
            return copy.deepcopy(value)
    if kind == "object" or "properties" in schema:
        properties = schema.get("properties", {})
        required = set(schema.get("required", []))
        obj = {
            k: sample(endpoint, v, k, variables, depth=depth + 1, budget=budget)
            for k, v in properties.items()
            if k in required and not merged_or_original(v).get("readOnly")
        }
        minimum = schema.get("minProperties", 0)
        if len(obj) >= minimum:
            return obj
        # Prefer the field selected for mutation so a single-property PATCH/PUT stays isolated.
        for k in sorted(properties, key=lambda key: key != preferred_property):
            prop = properties[k]
            if k in obj or not isinstance(prop, dict) or merged_or_original(prop).get("readOnly"):
                continue
            optional_variables = {}
            try:
                value = sample(
                    endpoint, prop, k, optional_variables, depth=depth + 1, budget=budget
                )
            except (ValueError, ArithmeticError):
                if budget[0] < 0:
                    raise
                continue
            if validator_for(endpoint, prop).is_valid(value):
                obj[k] = value
                variables.update(optional_variables)
                if len(obj) >= minimum:
                    break
        return obj
    if kind == "array":
        n = schema.get("minItems", 0 if schema.get("maxItems") == 0 else 1)
        if n > 100:
            raise ValueError("Mảng vượt giới hạn sinh mẫu")
        return [
            sample(
                endpoint,
                schema.get("items", {}),
                name + "Item",
                variables,
                reference=bool(re.search(r"(?:IDs|Ids|_ids)$", name)),
                depth=depth + 1,
                budget=budget,
            )
            for _ in range(n)
        ]
    if name in variables and schema.get("pattern") == OBJECT_ID:
        return "0" * 24
    if kind in ("integer", "number"):
        step = Decimal(str(schema.get("multipleOf", 1 if kind == "integer" else 0.01)))
        if kind == "integer" and step != step.to_integral_value():
            from fractions import Fraction

            step = Decimal(Fraction(step).numerator)
        lower, upper = schema.get("minimum"), schema.get("maximum")
        exlo, exhi = schema.get("exclusiveMinimum"), schema.get("exclusiveMaximum")
        if type(exlo) in (int, float):
            lower = exlo
        if type(exhi) in (int, float):
            upper = exhi
        if lower is not None:
            value = (Decimal(str(lower)) / step).to_integral_value(rounding=ROUND_CEILING) * step
            if exlo is not False and exlo is not None and value == Decimal(str(lower)):
                value += step
        elif upper is not None:
            value = (Decimal(str(upper)) / step).to_integral_value(rounding=ROUND_FLOOR) * step
            if exhi is not False and exhi is not None and value == Decimal(str(upper)):
                value -= step
        else:
            value = step
        return int(value) if kind == "integer" else float(value)
    return example_value(schema, "", depth)


def build_base(e, target):
    base, variables = {}, {}
    if e.request_body:
        if "application/json" not in e.request_body.get("content", {}):
            raise UnsupportedConstraint("Chỉ hỗ trợ request body application/json")
        schema = dict(body_schema(e))
        media = e.request_body["content"]["application/json"]
        if "example" in media:
            schema["example"] = media["example"]
        preferred = (
            target.selector.get("field") if target.selector.get("location") == "body" else None
        )
        base["body"] = sample(e, schema, "body", variables, preferred_property=preferred)
    for p in e.parameters:
        loc, name = p["in"], p["name"]
        if (
            loc == "cookie"
            or p.get("style", "simple" if loc in ("path", "header") else "form")
            not in ("simple", "form")
            or "content" in p
            or merged_or_original(p.get("schema", {})).get("type") in ("object", "array")
        ):
            raise UnsupportedConstraint("Serialization tham số này cần review thủ công")
        if p.get("required") or target.selector.get("field") == name:
            schema = dict(p.get("schema", {}))
            if "example" in p:
                schema["example"] = p["example"]
            base.setdefault("headers" if loc == "header" else loc, {})[name] = sample(
                e, schema, name, variables, reference=loc == "path"
            )
    return base, variables


def absent_value(endpoint, target):
    """A schema-valid identifier that is very unlikely to exist, stable for one target.

    Offline generation cannot prove absence; the case carries a precondition saying so.
    """
    location, name = target.selector["location"], target.selector["field"]
    schema = next(s for loc, key, s, _ in fields_for(endpoint) if (loc, key) == (location, name))
    digest = hashlib.sha256(f"absent:{target.target_id}".encode()).hexdigest()
    if schema["type"] == "integer":
        # The largest documented value, within a signed 32-bit database key.
        top = {"type": "integer", "maximum": 2**31 - 1} | {
            k: schema[k]
            for k in ("maximum", "exclusiveMaximum", "multipleOf")
            if k in schema and not (k == "maximum" and schema[k] > 2**31 - 1)
        }
        candidates = [sample(endpoint, top, "", {})]
    else:
        candidates = [
            "missing-" + digest[:12],
            digest[:24],
            f"{digest[:8]}-{digest[8:12]}-4{digest[13:16]}-8{digest[17:20]}-{digest[20:32]}",
            str(int(digest[:12], 16)),
        ]
        size = schema.get("maxLength", 1000)
        candidates += [value[:size] for value in (digest, candidates[-1])]
    for value in candidates:
        if validator_for(endpoint, schema).is_valid(value):
            return value
    raise UnsupportedConstraint("Chưa tự tạo được ID không tồn tại đúng với schema")


def quality(e, t, request, base):
    if t.selector.get("mutation") == "unknown_resource":
        errors = request_errors(e, request)
        section = request.get(t.selector["location"])
        intended = isinstance(section, dict) and section.get(t.selector["field"]) == absent_value(
            e, t
        )
        valid = not errors and intended
        reason = "" if valid else "Request phải đúng schema và chỉ dùng ID không tồn tại đã chọn"
        return {"valid": valid, "errors": errors, "reason": reason}
    check = validate_intent(t, e, request, reference=base, strict=True)
    if check["valid"] and t.intent == "boundary":
        s = t.selector
        schema = next(
            v for loc, k, v, _ in fields_for(e) if (loc, k) == (s["location"], s["field"])
        )
        value = request["headers" if s["location"] == "header" else s["location"]][s["field"]]
        bound = s["mutation"]
        actual = len(value) if bound.endswith(("Length", "Items")) else value
        if actual != schema[bound]:
            return {"valid": False, "reason": "Giá trị không đúng điểm biên"}
    return check


def generate_request(endpoint, target, base):
    request = copy.deepcopy(base)
    location, name, mutation = (
        target.selector.get(key) for key in ("location", "field", "mutation")
    )
    if mutation == "unknown_resource":
        request.setdefault(location, {})[name] = absent_value(endpoint, target)
        return request
    mutate(request, target, endpoint)
    if mutation in ("outside_minimum", "outside_maximum"):
        schema = next(
            s for loc, key, s, _ in fields_for(endpoint) if (loc, key) == (location, name)
        )
        if not quality(endpoint, target, request, base)["valid"]:
            for value in numeric_outside(schema, mutation.removeprefix("outside_")):
                request["headers" if location == "header" else location][name] = value
                if quality(endpoint, target, request, base)["valid"]:
                    break
    return request


def allowed_patch(endpoint, patch):
    if not isinstance(patch, dict) or set(patch) - {"body", "path", "query", "headers"}:
        return False
    if "body" in patch and not endpoint.request_body:
        return False
    if "{{" in json.dumps(patch):
        return False
    for loc in ("headers", "path", "query"):
        values = patch.get(loc, {})
        names = {
            p["name"]
            for p in endpoint.parameters
            if p["in"] == ("header" if loc == "headers" else loc)
        }
        if not isinstance(values, dict) or set(values) - names:
            return False
    from app.storage import redact

    return redact(patch) == patch


def fixture_bindings(value, variables, location=()):
    if isinstance(value, dict):
        for key, child in value.items():
            child_location = (*location, key)
            if key in variables or key + "Item" in variables or fixture_name(key):
                yield child_location, child
            else:
                yield from fixture_bindings(child, variables, child_location)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from fixture_bindings(child, variables, (*location, index))


def apply_proposal(request, proposal):
    candidate = dict(request)
    for section, values in proposal.items():
        original = request.get(section)
        candidate[section] = (
            original | values if isinstance(original, dict) and isinstance(values, dict) else values
        )
    return candidate


def bind_inputs(case, values):
    variables = case["variables"]
    if set(values) - variables.keys():
        raise ValueError("Dữ liệu có biến ngoài danh sách của testcase")
    for name, kind in variables.items():
        expected = int if kind == "integer" else str
        if type(values.get(name)) is not expected:
            raise ValueError(f"Biến {name} cần dữ liệu kiểu {kind}")

    replacements = {"{{" + name + "}}": values[name] for name in variables}

    def bind(value):
        if isinstance(value, dict):
            return {key: bind(item) for key, item in value.items()}
        if isinstance(value, list):
            return [bind(item) for item in value]
        return replacements.get(value, value) if isinstance(value, str) else value

    return bind(case["request"])


def security_schemes(endpoint):
    declared = endpoint.components.get("securitySchemes", {})
    return {
        name: {
            k: v
            for k, v in (declared.get(name) or {}).items()
            if k in ("type", "in", "name", "scheme")
        }
        for alternative in endpoint.security
        for name in alternative
    }


def build_case(e, t, proposal=None):
    case = dict(
        case_id=t.target_id,
        operation_id=e.operation_id,
        method=e.method,
        path=e.path,
        intent=t.intent,
        objective=t.description,
        selector=t.selector,
        source=e.provenance,
        expected={
            "documented_responses": list(e.responses),
            "source": e.provenance + "/responses",
            "review": "Đối chiếu điều kiện của ca với response được mô tả trong spec.",
        },
        security=e.security,
        security_schemes=security_schemes(e),
        servers=[s.get("url", "") for s in e.servers],
        preconditions=[],
        validation={"checked": False},
        feasibility={"status": "UNKNOWN", "reason": "No validated witness"},
        expected_review="needs_review",
        request={},
        variables={},
        readiness="unsupported",
        strategy="schema-only",
        warnings=[],
    )
    try:
        base, variables = build_base(e, t)
        req = generate_request(e, t, base)
        if (
            proposal
            and t.intent != "invalid"
            and allowed_patch(e, proposal)
            and "path" not in proposal
        ):
            candidate = apply_proposal(req, proposal)
            if (
                candidate != req
                and dict(fixture_bindings(candidate, variables))
                == dict(fixture_bindings(req, variables))
                and quality(e, t, candidate, base)["valid"]
            ):
                req = copy.deepcopy(candidate)
                case["strategy"] = "llm-assisted"
        if proposal and case["strategy"] == "schema-only":
            case["warnings"].append("Đề xuất model không được dùng; giữ mẫu theo schema.")
        check = quality(e, t, req, base)
        case["validation"] = {
            **check,
            "checked": True,
            "selector": t.selector,
            "basis": "OpenAPI request schema and target condition",
            "scope": "concrete_request",
            "source": e.provenance,
        }
        if not check["valid"]:
            raise ValueError(check.get("reason", "Không xác minh được mục tiêu"))

        location = t.selector.get("location")
        chosen = ("headers" if location == "header" else location, t.selector.get("field"))

        def symbolize(obj, parent=()):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if k in variables and (*parent, k) != chosen:
                        obj[k] = "{{" + k + "}}"
                        case["variables"][k] = variables[k]
                    else:
                        symbolize(v, (*parent, k))
            elif isinstance(obj, list):
                name = str(parent[-1]) + "Item"
                for i, v in enumerate(obj):
                    if name in variables and not isinstance(v, (dict, list)):
                        obj[i] = "{{" + name + "}}"
                        case["variables"][name] = variables[name]
                    else:
                        symbolize(v, (*parent, None))

        symbolize(req)
        if case["variables"]:
            case["validation"]["scope"] = "example_values"
        case["feasibility"] = {
            "status": "SAT",
            "reason": "A sample request passes intent verification",
        }
        case["preconditions"] = [
            f"Điền {k} ({kind}) bằng dữ liệu của môi trường kiểm thử."
            for k, kind in case["variables"].items()
        ]
        if t.selector.get("mutation") == "unknown_resource":
            value = req[t.selector["location"]][t.selector["field"]]
            case["preconditions"].append(
                f"Xác nhận {t.selector['field']} = {value} không tồn tại trong môi trường kiểm thử."
            )
            if "404" not in e.responses:
                case["warnings"].append(
                    "Spec không khai báo 404 cho operation này; cần xác nhận expected."
                )
        case.update(
            request=req, readiness="needs_input" if case["variables"] or e.security else "ready"
        )
        if e.security and {} not in e.security:
            case["warnings"].append("Cấu hình xác thực theo security của operation trước khi chạy.")
    except NoWitness as exc:
        case["feasibility"] = {"status": "UNSAT", "reason": str(exc)}
        case["warnings"].append(str(exc))
    except UnsupportedConstraint as exc:
        case["feasibility"] = {"status": "UNSUPPORTED", "reason": str(exc)}
        case["warnings"].append(str(exc))
    except (ValueError, TypeError, KeyError, ArithmeticError, StopIteration, IndexError) as exc:
        case["feasibility"]["reason"] = str(exc)
        case["warnings"].append(str(exc))
    return case
