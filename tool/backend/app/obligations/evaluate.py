"""Grade an obligation on recorded responses. No network, no code from the proposal.

Steps carry the raw response so that a leaked secret can be detected; results never do.
`expected`/`actual` in a result are redacted and shortened before they leave this module.
"""

import json
import math
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.obligations.grounding import tokens
from app.obligations.model import expression_references
from app.storage import SENSITIVE, redact

# "holds" and "violated" describe the observation. PASS and FAIL need an approved obligation.
Outcome = Literal["holds", "violated", "not_triggered", "inconclusive"]
Verdict = Literal["consistent", "conflict", "not_triggered", "inconclusive"]

SENSITIVE_NAMES = {name.replace("-", "_") for name in SENSITIVE}
MISSING = object()
MAX_SHOWN = 500


class Observation(BaseModel):
    """One executed step, in memory only."""

    model_config = ConfigDict(extra="forbid")
    status: int
    request: dict[str, Any]
    has_json: bool = False
    json_body: Any = None


class CheckResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    index: int
    kind: str
    outcome: Outcome
    reason: str = ""
    expected: str | None = None
    actual: str | None = None


class Unavailable(Exception):
    """The data a check needs was not observed."""


class EmptyList(Exception):
    """A quantified check had nothing to look at."""


def lookup(document, pointer):
    for part in tokens(pointer):
        if isinstance(document, dict) and part in document:
            document = document[part]
        elif isinstance(document, list) and part.isdigit() and int(part) < len(document):
            document = document[int(part)]
        else:
            return MISSING
    return document


def body(observations, step):
    observation = observations.get(step)
    if observation is None:
        raise Unavailable(f"Bước {step} chưa chạy")
    if not observation.has_json:
        raise Unavailable(f"Response của bước {step} không phải JSON")
    return observation.json_body


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def resolve(expression, observations, fixtures):
    kind, argument = next(iter(expression.items()))
    if kind == "literal":
        return argument
    if kind == "fixture":
        if argument not in fixtures:
            raise Unavailable(f"Thiếu fixture {argument}")
        return fixtures[argument]
    if kind in ("response", "request"):
        step, pointer = argument
        if kind == "response":
            document = body(observations, step)
        elif step in observations:
            document = observations[step].request
        else:
            raise Unavailable(f"Bước {step} chưa chạy")
        value = lookup(document, pointer)
        if value is MISSING:
            raise Unavailable(f"Bước {step} không có {pointer or '/'} trong {kind}")
        return value
    if kind == "len":
        value = resolve(argument, observations, fixtures)
        if not isinstance(value, (list, str)):
            raise Unavailable("Chỉ tính được độ dài của danh sách hoặc chuỗi")
        return len(value)
    left, right = (resolve(item, observations, fixtures) for item in argument)
    if not (number(left) and number(right)):
        raise Unavailable("Phép tính cần hai số")
    return left + right if kind == "add" else left - right if kind == "sub" else left * right


def instant(value):
    if not isinstance(value, str) or "T" not in value:
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    return moment if moment.tzinfo else None


def equal(left, right):
    """JSON equality: true is not 1, 1 equals 1.0, and one instant has several spellings."""
    if number(left) and number(right):
        return left == right or math.isclose(left, right, rel_tol=1e-9, abs_tol=1e-9)
    if type(left) is not type(right):
        return False
    if isinstance(left, list):
        return len(left) == len(right) and all(map(equal, left, right))
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(equal(left[k], right[k]) for k in left)
    if left != right and instant(left) and instant(right):
        return instant(left) == instant(right)
    return left == right


def compare(op, left, right):
    if op in ("eq", "ne"):
        return equal(left, right) == (op == "eq")
    if instant(left) and instant(right):
        left, right = instant(left), instant(right)
    elif not (number(left) and number(right)):
        if not (isinstance(left, str) and isinstance(right, str)):
            raise Unavailable("Không so được thứ tự của hai giá trị khác kiểu")
    if op in ("le", "ge") and equal(left, right):
        return True
    return left < right if op in ("lt", "le") else left > right


def sensitive(*pointers):
    return any(
        part.lower().replace("-", "_") in SENSITIVE_NAMES
        for pointer in pointers
        for part in tokens(pointer)
    )


def shown(value, secret):
    if secret:
        return "[REDACTED]"
    text = json.dumps(redact(value), ensure_ascii=False, default=str)
    return text if len(text) <= MAX_SHOWN else text[:MAX_SHOWN] + "…"


def pointers(expression):
    return [
        argument[1] if kind in ("response", "request") else "/" + argument.replace(".", "/")
        for kind, argument in expression_references(expression)
        if kind != "literal"
    ]


def elements(check, observations):
    found = lookup(body(observations, check.step), check.list)
    if not isinstance(found, list):
        raise Unavailable(f"Bước {check.step}: {check.list or '/'} không phải danh sách")
    return found


def presence(check, document):
    value = lookup(document, check.pointer)
    if value is not MISSING:
        # Never copy the value: `absent` is mostly used on secrets.
        return check.kind == "exists", "có trường", "không có trường"
    parts = tokens(check.pointer)
    for size in range(len(parts)):
        parent = lookup(document, "".join("/" + escape(p) for p in parts[:size]))
        if isinstance(parent, list) and not parent:
            raise EmptyList("Danh sách rỗng")
    if check.kind == "absent":
        parent = lookup(document, "".join("/" + escape(p) for p in parts[:-1]))
        if not isinstance(parent, (dict, list)):
            raise Unavailable(f"Không có đối tượng chứa {check.pointer}")
    return check.kind == "absent", "có trường", "không có trường"


def escape(part):
    return part.replace("~", "~0").replace("/", "~1")


def grade(check, observations, fixtures):
    """Return (satisfied, expected, actual); the last two are already safe to store."""
    if check.kind == "status":
        if check.step not in observations:
            raise Unavailable(f"Bước {check.step} chưa chạy")
        status = observations[check.step].status
        return status in check.allowed, " hoặc ".join(map(str, check.allowed)), str(status)

    if check.kind in ("absent", "exists"):
        satisfied, present, missing = presence(check, body(observations, check.step))
        wanted = present if check.kind == "exists" else missing
        return satisfied, wanted, wanted if satisfied else present if wanted == missing else missing

    right = resolve(check.right, observations, fixtures)
    if check.kind == "compare":
        left = resolve(check.left, observations, fixtures)
        secret = sensitive(*pointers(check.left), *pointers(check.right))
        return (
            compare(check.op, left, right),
            f"{check.op} {shown(right, secret)}",
            shown(left, secret),
        )

    items = elements(check, observations)
    secret = sensitive(check.list, check.item, *pointers(check.right))
    values = [lookup(item, check.item) for item in items]
    # An element without the field compares like null, so "always null" also accepts "never sent".
    values = [None if value is MISSING else value for value in values]
    if check.kind == "forall":
        if not values:
            raise EmptyList("Danh sách rỗng")
        failing = [value for value in values if not compare(check.op, value, right)]
        actual = f"{len(failing)}/{len(values)} phần tử vi phạm"
        if failing:
            actual += f", ví dụ {shown(failing[0], secret)}"
        return not failing, f"mọi phần tử {check.op} {shown(right, secret)}", actual
    matching = sum(equal(value, right) for value in values)
    wanted = check.kind == "contains"
    return (
        bool(matching) == wanted,
        f"{'có' if wanted else 'không có'} phần tử bằng {shown(right, secret)}",
        f"{matching}/{len(values)} phần tử khớp",
    )


def evaluate(obligation, observations, fixtures=None):
    """Grade every check. `observations` maps step id to Observation."""
    results = []
    for index, check in enumerate(obligation.checks):
        base = {"index": index, "kind": check.kind}
        try:
            satisfied, expected, actual = grade(check, observations, fixtures or {})
        except EmptyList as exc:
            results.append(CheckResult(**base, outcome="not_triggered", reason=str(exc)))
        except Unavailable as exc:
            results.append(CheckResult(**base, outcome="inconclusive", reason=str(exc)))
        else:
            results.append(
                CheckResult(
                    **base,
                    outcome="holds" if satisfied else "violated",
                    expected=expected,
                    actual=actual,
                )
            )
    return results


def overall(results) -> Verdict:
    outcomes = {result.outcome for result in results}
    if "violated" in outcomes:
        return "conflict"
    for outcome in ("inconclusive", "not_triggered"):
        if outcome in outcomes:
            return outcome
    return "consistent" if outcomes else "inconclusive"
