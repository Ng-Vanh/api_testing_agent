"""Independent semantic matcher. Runtime intent_valid/coverage labels are not consulted."""

import json
import re
from urllib.parse import parse_qs, unquote, urlsplit

from openapi_schema_validator import OAS30ReadValidator, OAS30WriteValidator, OAS31Validator
from referencing import Registry

MISSING = object()


def lookup(document, path, default=MISSING):
    if path in document:
        return document[path]
    value = document
    for key in path.split("."):
        if not isinstance(value, dict) or key not in value:
            return default
        value = value[key]
    return value


def operation_request(trace, operation):
    if (
        trace.get("delivery") != "response_received"
        or trace.get("error")
        or not trace.get("response")
    ):
        return None
    request = trace["request"]
    if request["method"] != operation["method"]:
        return None
    names = re.findall(r"\{([^{}]+)\}", operation["path"])
    pattern = re.escape(operation["path"])
    for name in names:
        pattern = pattern.replace(re.escape("{" + name + "}"), "([^/]+)", 1)
    parts = urlsplit(request["url"])
    matched = re.fullmatch(pattern, parts.path)
    if not matched:
        return None
    query = {k: v[-1] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
    return {
        "path": dict(zip(names, map(unquote, matched.groups()))),
        "query": {**query, **request.get("query", {})},
        "body": request.get("body"),
        "header": {k.lower(): v for k, v in request.get("headers", {}).items()},
    }


def validator(endpoint, schema, *, response=False):
    cls = (
        OAS31Validator
        if endpoint.openapi_version.startswith("3.1")
        else OAS30ReadValidator
        if response
        else OAS30WriteValidator
    )
    root = {**schema, "components": endpoint.components} if isinstance(schema, dict) else schema
    return cls(root, registry=Registry(), format_checker=cls.FORMAT_CHECKER)


def input_errors(endpoint, request):
    if endpoint is None:
        return None
    errors = []
    if endpoint.request_body and "application/json" not in endpoint.request_body.get("content", {}):
        return None
    body = (
        (endpoint.request_body or {}).get("content", {}).get("application/json", {}).get("schema")
    )
    if body is not None:
        for error in validator(endpoint, body).iter_errors(request.get("body")):
            if error.validator == "required" and isinstance(error.instance, dict):
                errors.extend(
                    ("body", str(name), "required")
                    for name in error.validator_value
                    if name not in error.instance
                )
            else:
                errors.append(("body", ".".join(map(str, error.path)), error.validator))
    for parameter in endpoint.parameters:
        location, name = parameter["in"], parameter["name"]
        value = request.get(location, {}).get(name, MISSING)
        if value is MISSING:
            if parameter.get("required"):
                errors.append((location, name, "required"))
            continue
        schema = parameter.get("schema", {})
        if (
            location in ("path", "query")
            and schema.get("type") == "integer"
            and isinstance(value, str)
            and re.fullmatch(r"-?\d+", value)
        ):
            value = int(value)
        errors.extend(
            (location, name, error.validator)
            for error in validator(endpoint, schema).iter_errors(value)
        )
    return errors


def field_schema(endpoint, location, field):
    if endpoint is None:
        return {}
    if location == "body":
        return (
            (endpoint.request_body or {})
            .get("content", {})
            .get("application/json", {})
            .get("schema", {})
            .get("properties", {})
            .get(field, {})
        )
    return next(
        (
            p.get("schema", {})
            for p in endpoint.parameters
            if (p["in"], p["name"]) == (location, field)
        ),
        {},
    )


def predicate_matches(predicate, request, endpoint, facts, predicates):
    kind = predicate["kind"]
    location, field = predicate.get("location"), predicate.get("field")
    value = lookup(request, f"{location}.{field}") if location and field else MISSING
    if kind == "field_absent":
        return value is MISSING
    if kind == "field_equals":
        return value is not MISSING and value == predicate["value"]
    if kind == "empty_body":
        return request.get("body") == {}
    if kind == "valid_request":
        errors = input_errors(endpoint, request)
        if errors is None:
            return None
        if errors:
            return False
        return (
            facts.get("references_valid")
            if predicate.get("scope") == "operation_schema_and_references"
            else True
        )
    if kind == "otherwise_valid":
        errors = input_errors(endpoint, request)
        if errors is None:
            return None
        intentional = {
            (p.get("location"), p.get("field"))
            for p in predicates
            if p["kind"] in ("field_absent", "field_equals", "invalid_format", "value_outside_enum")
        }
        return all((location, path) in intentional for location, path, _ in errors)
    if kind == "value_outside_enum":
        enum = field_schema(endpoint, location, field).get("enum")
        return value is not MISSING and value not in enum if enum else None
    if kind == "invalid_format":
        schema = field_schema(endpoint, location, field)
        return (
            bool(list(validator(endpoint, schema).iter_errors(value)))
            if endpoint and value is not MISSING
            else None
        )
    if kind == "length_mismatch":
        count, values = (
            lookup(request, predicate["count_field"]),
            lookup(request, predicate["list_field"]),
        )
        return (
            count != len(values) if isinstance(values, list) and isinstance(count, int) else False
        )
    if kind == "field_relation":
        left, right = lookup(request, predicate["left"]), lookup(request, predicate["right"])
        if left is MISSING or right is MISSING:
            return False
        return left <= right if predicate["operator"] == "<=" else None
    if kind in ("capacity_exceeded", "destination_capacity_exceeded"):
        count = (
            lookup(request, predicate["count_field"])
            if "count_field" in predicate
            else lookup(facts, predicate["count"])
        )
        capacity = lookup(facts, predicate["capacity"])
        return (
            count > capacity
            if isinstance(count, (int, float)) and isinstance(capacity, (int, float))
            else None
        )
    if kind == "state_snapshot":
        return (
            all(
                resource in facts.get("state_before", {})
                and resource in facts.get("state_after", {})
                for resource in predicate["resources"]
            )
            or None
        )
    if kind in ("resource_absent", "no_matching_resource", "existing_value"):
        return facts.get(kind, {}).get(f"{location}.{field}")
    if kind == "invalid_credentials":
        return (
            facts.get("username_exists") is predicate["username_exists"]
            and facts.get("password_matches") is predicate["password_matches"]
            if "password_matches" in facts
            else None
        )
    return None


def match_obligation(case, obligation, endpoints, facts):
    operation = obligation["_operation"]
    endpoint = endpoints.get(operation["operationId"])
    target = obligation["coverage_target"]
    for precondition in target.get("preconditions", []):
        if precondition.get("kind") != "fixture_state" or precondition["name"] not in facts.get(
            "fixtures", []
        ):
            return None, "Missing independently recorded fixture precondition"
    required = target.get("evidence_required", [])
    for name in ("state_before", "state_after"):
        if name in required and not facts.get(name):
            return None, f"Missing {name}"
    for trace in case.get("traces", []):
        if trace.get("case_id") and trace["case_id"] != case["case_id"]:
            continue
        request = operation_request(trace, operation)
        if request is None:
            continue
        try:
            results = [
                predicate_matches(p, request, endpoint, facts, target["request_predicates"])
                for p in target["request_predicates"]
            ]
        except (TypeError, ValueError, KeyError, IndexError, RecursionError):
            return None, "Unsupported or malformed semantic input"
        if results and all(value is True for value in results):
            return trace, ""
        if any(value is None for value in results):
            return None, "Predicate needs independent state/reference evidence or is unsupported"
    return None, "Request does not satisfy semantic target"


def engine_prediction(case, trace, obligation, facts):
    """Compare the same oracle scope; unrelated setup/business UNKNOWN is not an error."""
    assertions = [
        a
        for a in case.get("assertions", [])
        if a["assertion_id"].startswith(trace["attempt_id"] + ".")
    ]
    expected_status = {str(x) for x in obligation["expected"]["status"]}
    selected = []
    status = [
        a
        for a in assertions
        if isinstance(a.get("expected"), list)
        and a["expected"]
        and {str(x) for x in a["expected"]} <= expected_status
    ]
    selected.extend(a["verdict"] for a in status)
    if not status:
        selected.append("UNKNOWN")
    for rule in obligation["expected"].get("assertions", []):
        kind = rule["kind"]
        if kind == "response_matches_openapi":
            checks = [
                a
                for a in assertions
                if a["assertion_id"].partition(".")[2] in ("schema", "json", "content_type")
            ]
        else:
            mapping = facts.get("engine_assertion_map", {}).get(kind, [])
            checks = [a for a in assertions if a["assertion_id"].partition(".")[2] in mapping]
        selected.extend(a["verdict"] for a in checks)
        if not checks:
            selected.append("UNKNOWN")
    if "FAIL" in selected:
        return "FAIL"
    return "PASS" if selected and all(v == "PASS" for v in selected) else "UNKNOWN"


def reference_verdict(trace, obligation, endpoint, facts):
    response = trace["response"]
    if response["status"] not in obligation["expected"]["status"]:
        return "FAIL", "Unexpected response status"
    unknown = False
    for assertion in obligation["expected"].get("assertions", []):
        kind = assertion["kind"]
        if kind == "response_matches_openapi":
            if endpoint is None:
                unknown = True
                continue
            definition = endpoint.responses.get(
                str(response["status"]), endpoint.responses.get("default", {})
            )
            content = definition.get("content", {})
            if not content:
                continue
            media = response.get("headers", {}).get("content-type", "").split(";")[0].lower()
            schema = content.get(media, {}).get("schema")
            if media not in content:
                return "FAIL", "Response content type differs from approved contract"
            if schema is None or not response.get("body_complete", True):
                unknown = True
                continue
            try:
                if list(
                    validator(endpoint, schema, response=True).iter_errors(
                        json.loads(response["body"])
                    )
                ):
                    return "FAIL", "Response differs from approved schema"
            except (ValueError, TypeError):
                return "FAIL", "Response is not valid JSON"
        elif kind == "response_field_absent":
            try:
                body = json.loads(response["body"])
                path = (
                    assertion.get("path", assertion.get("field", ""))
                    .removeprefix("$.")
                    .replace("/", ".")
                    .strip(".")
                )
                if lookup(body, path) is not MISSING:
                    return "FAIL", "Forbidden response field is present"
            except (ValueError, TypeError):
                unknown = True
        elif kind == "state_unchanged":
            before, after = facts.get("state_before", {}), facts.get("state_after", {})
            resources = assertion["resources"]
            if not all(r in before and r in after for r in resources):
                unknown = True
            elif any(before[r] != after[r] for r in resources):
                return "FAIL", "Approved unchanged-state invariant violated"
        else:
            # External domain oracle results must be collected independently; never read
            # the engine's assertions as an answer key.
            observed = facts.get("assertions", {}).get(kind)
            if observed == "FAIL":
                return "FAIL", f"Independent {kind} oracle failed"
            unknown = unknown or observed != "PASS"
    return ("UNKNOWN", "Insufficient independent oracle evidence") if unknown else ("PASS", "")
