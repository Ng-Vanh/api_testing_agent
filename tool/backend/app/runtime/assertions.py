"""Grade only the assertions from a reviewed case revision."""

import json

from jsonschema import Draft7Validator
from jsonschema.exceptions import ValidationError
from jsonschema.validators import extend

from app.contracts import Oracle, ValidationResult
from app.generation.patterns import runner_pattern


def _pattern(_validator, pattern, instance, _schema):
    if isinstance(instance, str) and not runner_pattern(pattern).search(instance):
        yield ValidationError("Value does not match the documented pattern")


# Approved schemas contain only patterns accepted by check_pattern.
ResponseValidator = extend(Draft7Validator, {"pattern": _pattern})


def evaluate_assertions(version, trace):
    if trace.error or not trace.response:
        return [
            ValidationResult(
                assertion_id="transport",
                verdict="ERROR",
                reason=trace.error or "Missing HTTP response",
            )
        ]
    response = trace.response
    results = []
    for assertion in version["assertions"]:
        kind, expected = assertion["kind"], assertion["expected"]
        oracle = Oracle(basis="business_rule", source=assertion["source"], approved=True)
        if kind == "status":
            actual = response["status"]
            passed = actual == expected
        elif kind == "content_type":
            actual = response["headers"].get("content-type", "").split(";", 1)[0].strip().lower()
            passed = actual == expected
        elif kind == "schema":
            if response["headers"].get("content-encoding", "identity").lower() != "identity":
                results.append(
                    ValidationResult(
                        assertion_id=kind,
                        verdict="UNKNOWN",
                        reason="Response content encoding not supported",
                    )
                )
                continue
            try:
                body = json.loads(response["body"])
                actual = [
                    {"path": list(error.path), "keyword": error.validator}
                    for error in ResponseValidator(expected).iter_errors(body)
                ]
                passed = not actual
            except (ValueError, TypeError, RecursionError):
                actual, passed = "Malformed JSON", False
        else:
            results.append(
                ValidationResult(
                    assertion_id=kind,
                    verdict="UNKNOWN",
                    reason="Unsupported assertion kind",
                )
            )
            continue
        results.append(
            ValidationResult(
                assertion_id=kind,
                verdict="PASS" if passed else "FAIL",
                oracle=oracle,
                expected=expected,
                actual=actual,
                operation_id=version["case"]["operation_id"],
            )
        )
    return results
