"""Gate 1: a proposal must be about this API and quote it truthfully.

Errors reject the proposal. Warnings travel with it to the reviewer: an undocumented status or
response field may be a mistake in the proposal or a gap in the spec.
"""

import json
import unicodedata

from pydantic import BaseModel, ConfigDict, Field

from app.engine.coverage.targets import body_schema
from app.engine.spec.merge import SchemaConflict, merge_all_of
from app.obligations.model import expression_references, value_references

MIN_QUOTE = 12


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    message: str


class Grounding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    errors: list[Finding] = Field(default_factory=list)
    warnings: list[Finding] = Field(default_factory=list)

    @property
    def grounded(self):
        return not self.errors


def tokens(pointer):
    return [p.replace("~1", "/").replace("~0", "~") for p in pointer.split("/")[1:]]


def locate(document, pointer):
    """Resolve a JSON Pointer, following local $ref on the way."""
    node = document
    for part in [*tokens(pointer), None]:
        for _ in range(20):
            if not (isinstance(node, dict) and isinstance(node.get("$ref"), str)):
                break
            if part is not None and part in node:
                break
            node = locate_plain(document, node["$ref"])
        else:
            raise KeyError("Circular $ref")
        if part is not None:
            node = node[int(part)] if isinstance(node, list) else node[part]
    return node


def locate_plain(document, reference):
    if not reference.startswith("#/"):
        raise KeyError(reference)
    node = document
    for part in tokens(reference[1:]):
        node = node[int(part)] if isinstance(node, list) else node[part]
    return node


def normal(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def strings(document, node, visited=frozenset()):
    """Every string under a node, following each local $ref once."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, list):
        for child in node:
            yield from strings(document, child, visited)
    elif isinstance(node, dict):
        reference = node.get("$ref")
        if isinstance(reference, str) and reference not in visited:
            try:
                target = locate_plain(document, reference)
            except (KeyError, IndexError, ValueError, TypeError):
                target = None
            yield from strings(document, target, visited | {reference})
        for key, child in node.items():
            if key != "$ref":
                yield from strings(document, child, visited)


def quoted(document, node, quote):
    """A scalar must be quoted whole; text may be quoted in part when the part is not trivial."""
    quote = normal(quote)
    if isinstance(node, str) and normal(node) == quote:
        return True
    if node is None or isinstance(node, (bool, int, float)):
        return json.dumps(node) == quote
    return len(quote) >= MIN_QUOTE and any(
        quote in normal(text) for text in strings(document, node)
    )


def described(schema, path, depth=0):
    """Whether a response schema mentions a pointer. None means the schema cannot tell."""
    if depth > 40 or not isinstance(schema, dict):
        return None
    try:
        schema = merge_all_of(schema)
    except SchemaConflict:
        return None
    if {"$ref", "oneOf", "anyOf", "not", "if", "patternProperties"} & schema.keys():
        return None
    if not path:
        return True
    head, rest = path[0], path[1:]
    if schema.get("type") == "array" or "items" in schema:
        return described(schema.get("items", {}), rest, depth + 1) if head.isdigit() else False
    if "properties" not in schema:
        return None if schema.get("type", "object") == "object" else False
    if head in schema["properties"]:
        return described(schema["properties"][head], rest, depth + 1)
    extra = schema.get("additionalProperties")
    return described(extra, rest, depth + 1) if isinstance(extra, dict) and extra else False


def response_paths(obligation):
    """(step, pointer) pairs the obligation expects to find in responses."""
    for step in obligation.steps:
        for kind, argument in value_references(step.request):
            if kind == "from":
                yield argument[0], argument[1]
    for check in obligation.checks:
        for name in ("left", "right"):
            expression = getattr(check, name, None)
            for kind, argument in expression_references(expression) if expression else ():
                if kind == "response":
                    yield argument[0], argument[1]
        if check.kind == "exists":
            yield check.step, check.pointer
        elif check.kind in ("forall", "contains", "not_contains"):
            yield check.step, f"{check.list}/0{check.item}"


def documented(endpoint, status):
    responses = endpoint.responses
    code = str(status)
    return responses.get(code) or responses.get(code[0] + "XX") or responses.get("default")


def ground(obligation, endpoints, document):
    """`endpoints` come from analyze(); `document` is the uploaded OpenAPI object."""
    result = Grounding()
    known = {e.operation_id: e for e in endpoints}

    def error(code, message):
        result.errors.append(Finding(code=code, message=message))

    def warn(code, message):
        if all(message != item.message for item in result.warnings):
            result.warnings.append(Finding(code=code, message=message))

    for step in obligation.steps:
        endpoint = known.get(step.operation_id)
        if endpoint is None:
            error("unknown_operation", f"{step.id}: spec không có operation {step.operation_id}")
            continue
        for section in ("path", "query"):
            declared = {p["name"]: p for p in endpoint.parameters if p["in"] == section}
            given = step.request.get(section, {})
            for name in given.keys() - declared.keys():
                error("unknown_parameter", f"{step.id}: không có tham số {section} {name}")
            if section == "path":
                for name in declared.keys() - given.keys():
                    error("missing_path_parameter", f"{step.id}: thiếu tham số path {name}")
        if "body" in step.request:
            if not body_schema(endpoint):
                error("unexpected_body", f"{step.id}: operation không nhận body JSON")
            elif isinstance(step.request["body"], dict):
                for name in step.request["body"]:
                    if described(body_schema(endpoint), [name]) is False:
                        warn("undocumented_field", f"{step.id}: spec không có trường body {name}")

    evidence = obligation.evidence
    if evidence.level == "explicit" and not evidence.quote.strip():
        error("missing_quote", "Mức 'nói rõ' cần trích dẫn từ spec")
    if evidence.pointer or evidence.quote.strip():
        try:
            node = locate(document, evidence.pointer)
        except (KeyError, IndexError, ValueError, TypeError):
            error("unknown_source", f"Spec không có vị trí {evidence.pointer[:200]}")
        else:
            place = tokens(evidence.pointer)
            if len(place) == 3 and place[0] == "paths" and isinstance(node, dict):
                # Parameters shared by a path belong to each of its operations.
                shared = document["paths"][place[1]].get("parameters", [])
                node = {"operation": node, "parameters": shared}
            if evidence.quote.strip() and not quoted(document, node, evidence.quote):
                error("wrong_quote", "Trích dẫn không khớp nguyên văn tại vị trí đã nêu")

    if result.errors:
        return result

    operation = {step.id: known[step.operation_id] for step in obligation.steps}
    allowed = {}
    for check in obligation.checks:
        if check.kind == "status":
            allowed.setdefault(check.step, set()).update(check.allowed)
            for status in check.allowed:
                if documented(operation[check.step], status) is None:
                    warn("undocumented_status", f"{check.step}: spec không khai báo HTTP {status}")
    for step, pointer in response_paths(obligation):
        endpoint = operation[step]
        statuses = allowed.get(step) or [s for s in endpoint.responses if s.startswith("2")]
        answers = [
            described(media["schema"], tokens(pointer))
            for status in statuses
            for name, media in (documented(endpoint, status) or {}).get("content", {}).items()
            if "json" in name and "schema" in media
        ]
        if answers and all(answer is False for answer in answers):
            warn("undocumented_response_field", f"{step}: spec không mô tả {pointer or '/'}")
    return result
