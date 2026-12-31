"""Merge `allOf` into one object schema for sampling and target selection.

The merged view only guides generation. Requests are still validated against the original
schema, so anything the merge cannot represent must raise instead of being guessed.
"""

import json


class SchemaConflict(ValueError):
    """The branches of an allOf cannot be combined into one supported schema."""


ANNOTATIONS = {
    "title",
    "description",
    "example",
    "examples",
    "default",
    "deprecated",
    "externalDocs",
    "xml",
    "discriminator",
}
LARGEST = {"minimum", "minLength", "minItems", "minProperties"}
SMALLEST = {"maximum", "maxLength", "maxItems", "maxProperties"}
MAX_DEPTH = 20


def _same(left, right):
    # Python treats 1 == True; JSON does not.
    return json.dumps(left, sort_keys=True, default=str) == json.dumps(
        right, sort_keys=True, default=str
    )


def _type(left, right):
    if _same(left, right):
        return left
    if {"integer", "number"} == {x if isinstance(x, str) else None for x in (left, right)}:
        return "integer"
    raise SchemaConflict("allOf yêu cầu hai kiểu dữ liệu khác nhau")


def _allowed_names(schema):
    """Names a closed branch accepts, or None when it accepts any name."""
    if schema.get("additionalProperties") is not False or "patternProperties" in schema:
        return None
    return set(schema.get("properties", {}))


def _combine(left, right, depth):
    result = dict(left)
    for key, value in right.items():
        if key not in left:
            result[key] = value
        elif key in ANNOTATIONS or key.startswith("x-") or _same(left[key], value):
            continue
        elif key == "type":
            result[key] = _type(left[key], value)
        elif key == "required":
            result[key] = list(dict.fromkeys([*left[key], *value]))
        elif key == "properties":
            result[key] = {
                name: merge_all_of({"allOf": [left[key][name], value[name]]}, depth + 1)
                if name in left[key] and name in value
                else left[key].get(name, value.get(name))
                for name in dict.fromkeys([*left[key], *value])
            }
        elif key == "items":
            result[key] = merge_all_of({"allOf": [left[key], value]}, depth + 1)
        elif key in LARGEST:
            result[key] = max(left[key], value)
        elif key in SMALLEST:
            result[key] = min(left[key], value)
        elif key == "enum":
            result[key] = [x for x in left[key] if any(_same(x, y) for y in value)]
            if not result[key]:
                raise SchemaConflict("Các nhánh allOf không có giá trị enum chung")
        elif key in ("readOnly", "writeOnly", "uniqueItems"):
            result[key] = left[key] or value
        elif key == "additionalProperties":
            # Closed branches are handled below; the original schema stays authoritative.
            result[key] = False if False in (left[key], value) else left[key]
        else:
            raise SchemaConflict(f"Các nhánh allOf có {key} khác nhau")

    # OpenAPI 3.0 spells exclusive bounds as a flag on the bound of the same branch.
    for flag, bound in (("exclusiveMinimum", "minimum"), ("exclusiveMaximum", "maximum")):
        flagged = isinstance(result.get(flag), bool)
        if flagged and not (
            _same(left.get(bound), right.get(bound)) or (bound in left) != (bound in right)
        ):
            raise SchemaConflict(f"Các nhánh allOf dùng {flag} với {bound} khác nhau")

    # null is accepted only when every branch accepts it.
    if "nullable" in result:
        result["nullable"] = bool(left.get("nullable") and right.get("nullable"))

    for branch in (left, right):
        names = _allowed_names(branch)
        if names is None:
            continue
        if set(result.get("required", [])) - names:
            raise SchemaConflict("Một nhánh allOf cấm trường mà nhánh khác bắt buộc")
        if "properties" in result:
            result["properties"] = {k: v for k, v in result["properties"].items() if k in names}
    return result


def merge_all_of(schema, depth=0):
    """Return one schema without a top-level allOf, or raise SchemaConflict."""
    if not isinstance(schema, dict) or "allOf" not in schema:
        return schema
    if depth > MAX_DEPTH:
        raise SchemaConflict("allOf lồng quá sâu")
    result = {key: value for key, value in schema.items() if key != "allOf"}
    for branch in schema["allOf"]:
        branch = merge_all_of(branch, depth + 1)
        if branch is True:
            continue
        if not isinstance(branch, dict) or "$ref" in branch:
            raise SchemaConflict("Nhánh allOf đệ quy hoặc không phải object schema")
        result = _combine(result, branch, depth)
    return result


def merged_or_original(schema):
    """For target selection: an unmergeable schema keeps its original, opaque form."""
    try:
        return merge_all_of(schema)
    except SchemaConflict:
        return schema
