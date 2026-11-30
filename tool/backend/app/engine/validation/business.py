"""Operator-reviewed rules are executable data; no Python expressions or LLM verdicts."""

import json
import math

from app.contracts import Oracle, ValidationResult


def pointer(document, path):
    if path == "":
        return document
    if not isinstance(path, str) or not path.startswith("/"):
        raise ValueError("Expected JSON Pointer")
    for part in path[1:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        document = document[int(part)] if isinstance(document, list) else document[part]
    return document


def operand(expression, body, resources, depth=0):
    if depth > 10 or not isinstance(expression, dict) or len(expression) != 1:
        raise ValueError("Unsupported rule expression")
    kind, value = next(iter(expression.items()))
    if kind == "literal":
        return value
    if kind == "response":
        return pointer(body, value)
    if kind == "resource":
        return resources[value]
    if kind == "request":
        return pointer(resources["__request__"], value)
    if kind in ("sum", "multiply") and isinstance(value, list) and 1 <= len(value) <= 100:
        items = [operand(x, body, resources, depth + 1) for x in value]
        if any(
            isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x)
            for x in items
        ):
            raise ValueError("Arithmetic requires finite numbers")
        return sum(items) if kind == "sum" else math.prod(items)
    raise ValueError("Unsupported rule operand")


def leaked_fields(body, names, path=""):
    found = []
    if isinstance(body, dict):
        for key, value in body.items():
            if key.lower() in names:
                found.append(path + "/" + key)
            else:
                found.extend(leaked_fields(value, names, path + "/" + key))
    elif isinstance(body, list):
        for index, value in enumerate(body):
            found.extend(leaked_fields(value, names, path + f"/{index}"))
    return found


def evaluate_rules(rules, operation_id, intent, selector, trace, resources):
    resources = {**resources, "__request__": trace.request.model_dump()}
    results = []
    for rule in rules:
        if (
            rule.operation_id != operation_id
            or (rule.intent and rule.intent != intent)
            or (rule.mutation and rule.mutation != selector.get("mutation"))
        ):
            continue
        oracle = Oracle(
            basis="business_rule",
            source=f"{rule.rule_id}: {rule.source}; reviewer={rule.reviewer}; evidence={rule.evidence}",
            approved=rule.review == "approved",
        )
        expected, actual, reason, verdict = True, None, "", "UNKNOWN"
        if trace.error or not trace.response:
            verdict, reason = "ERROR", "Rule could not be checked because HTTP execution failed"
        else:
            try:
                params = rule.parameters
                status = trace.response["status"]
                if rule.kind != "status" and not 200 <= status < 300:
                    raise ValueError("Rule requires a successful response")
                if rule.kind == "status":
                    expected = params["allowed"]
                    passed = status in expected
                    actual = status
                else:
                    body = json.loads(trace.response["body"])
                    if rule.kind == "no_sensitive_fields":
                        actual = {
                            "field_paths": leaked_fields(
                                body, {x.lower() for x in params["fields"]}
                            )
                        }
                        passed = not actual["field_paths"]
                        expected = {"field_paths": []}
                    else:
                        left = operand(params["left"], body, resources)
                        right = operand(params["right"], body, resources)
                        operation = params.get("op", "eq")
                        if operation == "eq":
                            passed = left == right
                        elif operation == "ge":
                            passed = left >= right
                        elif operation == "le":
                            passed = left <= right
                        elif operation == "close":
                            passed = math.isclose(
                                left, right, abs_tol=params.get("tolerance", 0.01), rel_tol=0
                            )
                        else:
                            raise ValueError("Unsupported comparison")
                        # Values may contain sensitive data. Preserve the comparison result only.
                        expected, actual = (
                            {"comparison": operation, "matched": True},
                            {"matched": passed},
                        )
                if oracle.trusted:
                    verdict = "PASS" if passed else "FAIL"
                else:
                    reason = "Business rule is draft; observation is not ground truth"
            except (ValueError, KeyError, TypeError, IndexError, OverflowError):
                reason = "Insufficient evidence or unsupported rule input"
        results.append(
            ValidationResult(
                assertion_id=f"{trace.attempt_id}.rule.{rule.rule_id}",
                verdict=verdict,
                expected=expected,
                actual=actual,
                oracle=oracle,
                operation_id=operation_id,
                reason=reason,
            )
        )
    return results
