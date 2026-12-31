"""The obligation format. Everything here is data: no expression is ever evaluated as code."""

import hashlib
import json
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictInt, model_validator

MAX_STEPS = 12
MAX_CHECKS = 20
MAX_EXPRESSION_DEPTH = 6
MAX_VALUE_DEPTH = 20
MAX_BYTES = 20_000

GENERATORS = ("unique", "email", "password", "object_id", "integer_id", "uuid")
SECTIONS = ("path", "query", "body")
ARITHMETIC = ("add", "sub", "mul")
OPERATORS = Literal["eq", "ne", "lt", "le", "gt", "ge"]


def _pointer(value):
    if not isinstance(value, str) or len(value) > 500 or (value and not value.startswith("/")):
        raise ValueError("JSON Pointer must be empty or start with '/'")
    return value


def _step_reference(value):
    if (
        not isinstance(value, list)
        or len(value) != 2
        or not all(isinstance(part, str) for part in value)
    ):
        raise ValueError("A step reference is [step, JSON Pointer]")
    _pointer(value[1])


def _literal(value, depth=0):
    if depth > MAX_VALUE_DEPTH:
        raise ValueError("Literal is nested too deeply")
    children = value.values() if isinstance(value, dict) else value
    if isinstance(value, (dict, list)):
        for child in children:
            _literal(child, depth + 1)


def _expression(value, depth=1):
    if depth > MAX_EXPRESSION_DEPTH:
        raise ValueError(f"Expression is deeper than {MAX_EXPRESSION_DEPTH}")
    if not isinstance(value, dict) or len(value) != 1:
        raise ValueError("An expression is an object with exactly one key")
    kind, argument = next(iter(value.items()))
    if kind == "literal":
        _literal(argument)
    elif kind in ("response", "request"):
        _step_reference(argument)
    elif kind == "fixture":
        if not isinstance(argument, str) or not argument:
            raise ValueError("A fixture is referenced by name")
    elif kind == "len":
        _expression(argument, depth + 1)
    elif kind in ARITHMETIC:
        if not isinstance(argument, list) or len(argument) != 2:
            raise ValueError(f"{kind} takes two expressions")
        for item in argument:
            _expression(item, depth + 1)
    else:
        raise ValueError(f"Unknown expression {str(kind)[:40]!r}")
    return value


def value_source(value):
    """Return (kind, argument) when a request value is a reference, else None.

    A single-key object whose argument has another shape is ordinary data; `literal` lets an
    author write data that would otherwise look like a reference.
    """
    if not isinstance(value, dict) or len(value) != 1:
        return None
    kind, argument = next(iter(value.items()))
    if kind == "literal":
        return kind, argument
    if kind == "fixture" and isinstance(argument, str) and argument:
        return kind, argument
    if kind == "generate" and isinstance(argument, str):
        if argument not in GENERATORS:
            raise ValueError(f"Unknown generator {argument[:40]!r}")
        return kind, argument
    if kind in ("from", "request") and isinstance(argument, list):
        _step_reference(argument)
        return kind, argument
    return None


def value_references(value, depth=0):
    """Every reference inside a request value."""
    if depth > MAX_VALUE_DEPTH:
        raise ValueError("Request is nested too deeply")
    source = value_source(value)
    if source:
        if source[0] == "literal":
            _literal(source[1])
        yield source
    elif isinstance(value, dict):
        for child in value.values():
            yield from value_references(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            yield from value_references(child, depth + 1)


def expression_references(value):
    kind, argument = next(iter(value.items()))
    if kind == "len":
        yield from expression_references(argument)
    elif kind in ARITHMETIC:
        for item in argument:
            yield from expression_references(item)
    else:
        yield kind, argument


Pointer = Annotated[str, AfterValidator(_pointer)]
Expression = Annotated[dict[str, Any], AfterValidator(_expression)]
StepId = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,39}$")]


class Part(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(Part):
    level: Literal["explicit", "structural", "hypothesis"]
    pointer: Pointer = ""
    quote: str = Field(default="", max_length=1000)


class Step(Part):
    id: StepId
    operation_id: str = Field(min_length=1, max_length=200)
    role: Literal["setup", "action", "observe"]
    request: dict[Literal["path", "query", "body"], Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def request_shape(self):
        for section in ("path", "query"):
            if not isinstance(self.request.get(section, {}), dict):
                raise ValueError(f"{section} must be an object")
        list(value_references(self.request))
        return self


class StatusCheck(Part):
    kind: Literal["status"]
    step: StepId
    allowed: list[Annotated[StrictInt, Field(ge=100, le=599)]] = Field(
        alias="in", min_length=1, max_length=20
    )


class CompareCheck(Part):
    kind: Literal["compare"]
    op: OPERATORS
    left: Expression
    right: Expression


class PresenceCheck(Part):
    kind: Literal["absent", "exists"]
    step: StepId
    pointer: Pointer


class ForallCheck(Part):
    """Every element of a list satisfies the comparison. An empty list proves nothing."""

    kind: Literal["forall"]
    step: StepId
    list: Pointer
    item: Pointer
    op: OPERATORS
    right: Expression


class MembershipCheck(Part):
    """Some element (contains) or no element (not_contains) has `item` equal to `right`."""

    kind: Literal["contains", "not_contains"]
    step: StepId
    list: Pointer
    item: Pointer
    right: Expression


Check = Annotated[
    StatusCheck | CompareCheck | PresenceCheck | ForallCheck | MembershipCheck,
    Field(discriminator="kind"),
]


def check_steps(check):
    """Steps a check reads."""
    steps = {check.step} if hasattr(check, "step") else set()
    for name in ("left", "right"):
        for kind, argument in expression_references(getattr(check, name, None) or {"literal": 0}):
            if kind in ("response", "request"):
                steps.add(argument[0])
    return steps


class Obligation(Part):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,99}$")
    title: str = Field(min_length=1, max_length=300)
    evidence: Evidence
    steps: list[Step] = Field(min_length=1, max_length=MAX_STEPS)
    checks: list[Check] = Field(min_length=1, max_length=MAX_CHECKS)

    @model_validator(mode="after")
    def consistent_references(self):
        seen = set()
        for step in self.steps:
            if step.id in seen:
                raise ValueError(f"Duplicate step {step.id}")
            for kind, argument in value_references(step.request):
                if kind in ("from", "request") and argument[0] not in seen:
                    raise ValueError(f"Step {step.id} refers to {argument[0]}, not an earlier step")
            seen.add(step.id)
        for check in self.checks:
            if unknown := check_steps(check) - seen:
                raise ValueError(f"Check refers to unknown step {sorted(unknown)[0]}")
        if len(self.canonical()) > MAX_BYTES:
            raise ValueError("Obligation is too large")
        return self

    def canonical(self):
        return json.dumps(
            self.model_dump(mode="json", by_alias=True), sort_keys=True, ensure_ascii=False
        ).encode()

    def digest(self):
        """Identity of the behaviour under test: wording and evidence do not change it."""
        content = self.model_dump(mode="json", by_alias=True, include={"steps", "checks"})
        return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
