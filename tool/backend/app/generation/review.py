"""Versioned expectations for cases from the offline generator."""

import json
from datetime import UTC, datetime
from typing import Any, Literal

from jsonschema import Draft7Validator
from jsonschema.exceptions import SchemaError
from pydantic import BaseModel, ConfigDict, Field, StrictInt


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    based_on: int = Field(ge=1)
    reviewer: str = Field(min_length=1, max_length=100)
    evidence: str = Field(min_length=1, max_length=1000)
    status_code: StrictInt = Field(ge=100, le=599)
    media_type: str | None = Field(default=None, max_length=100)
    response_schema: bool = False


class ReviewAssertion(BaseModel):
    kind: Literal["status", "content_type", "schema"]
    expected: int | str | dict[str, Any] | bool
    source: str


class CaseVersion(BaseModel):
    case_id: str
    spec_id: str
    revision: int
    review_status: Literal["needs_review", "approved"]
    case: dict[str, Any]
    reviewer: str | None = None
    reviewed_at: datetime | None = None
    assertions: list[ReviewAssertion] = Field(default_factory=list)


def portable_schema(schema):
    """Keep the first exporter subset aligned with Draft 7 and OpenAPI."""
    annotations = {"description", "title", "example", "examples", "default", "deprecated"}
    scalar = {
        "type",
        "required",
        "enum",
        "const",
        "minLength",
        "maxLength",
        "minimum",
        "maximum",
        "multipleOf",
        "minItems",
        "maxItems",
        "uniqueItems",
    }
    schema_fields = {"items", "additionalProperties"}
    if isinstance(schema, bool):
        return schema
    if not isinstance(schema, dict) or set(schema) - annotations - scalar - schema_fields - {
        "properties"
    }:
        raise ValueError("Response schema vượt phạm vi assertion Postman hiện hỗ trợ")
    result = {key: value for key, value in schema.items() if key in scalar}
    for key in schema_fields & schema.keys():
        result[key] = portable_schema(schema[key])
    if "properties" in schema:
        result["properties"] = {
            name: portable_schema(value) for name, value in schema["properties"].items()
        }
    return result


def approve(original, endpoint, review, revision):
    if original.review_status != "needs_review":
        raise ValueError("Cần dùng bản thiết kế gốc để lập revision")
    code = str(review.status_code)
    declared = endpoint.responses.get(code) or endpoint.responses.get(code[0] + "XX")
    content = (declared or {}).get("content", {})
    media = review.media_type.lower() if review.media_type else None
    if media and media not in content:
        raise ValueError("Content type hoặc schema không có trong response của status được chọn")
    assertions = [
        ReviewAssertion(kind="status", expected=review.status_code, source=review.evidence)
    ]
    if media:
        assertions.append(
            ReviewAssertion(kind="content_type", expected=media, source=review.evidence)
        )
    if review.response_schema:
        schema = content.get(media, {}).get("schema")
        if schema is None or (media != "application/json" and not (media or "").endswith("+json")):
            raise ValueError("Response đã chọn không có schema JSON để kiểm")
        schema = portable_schema(schema)
        try:
            Draft7Validator.check_schema(schema)
        except SchemaError as exc:
            raise ValueError("Response schema không dùng được cho assertion") from exc
        response_key = code if code in endpoint.responses else code[0] + "XX"
        assertions.append(
            ReviewAssertion(
                kind="schema",
                expected=schema,
                source=f"{endpoint.provenance}/responses/{response_key}/content/{media.replace('/', '~1')}/schema",
            )
        )
    return CaseVersion(
        **original.model_dump(
            exclude={"revision", "review_status", "reviewer", "reviewed_at", "assertions"}
        ),
        revision=revision,
        review_status="approved",
        reviewer=review.reviewer,
        reviewed_at=datetime.now(UTC),
        assertions=assertions,
    )


def postman_tests(assertions):
    """Encode approved data as literals. Assertion code comes solely from the exporter."""
    lines = []
    for item in assertions:
        expected = json.dumps(item["expected"], ensure_ascii=True)
        if item["kind"] == "status":
            lines.append(
                f'pm.test("Expected status", () => pm.expect(pm.response.code).to.equal({expected}));'
            )
        elif item["kind"] == "content_type":
            lines.append(
                'pm.test("Expected content type", () => {'
                'const media = (pm.response.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();'
                f"pm.expect(media).to.equal({expected});"
                "});"
            )
        elif item["kind"] == "schema":
            schema_literal = json.dumps(expected)
            lines.append(
                'pm.test("Expected response schema", () => '
                f"pm.response.to.have.jsonSchema(JSON.parse({schema_literal})));"
            )
    return lines
