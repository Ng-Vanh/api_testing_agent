"""Validate the intended deviation, rather than requiring every negative request to be valid."""

from openapi_schema_validator import OAS30WriteValidator, OAS31Validator
from referencing import Registry

from app.engine.coverage.targets import body_schema, fields_for


def validator_for(endpoint, schema):
    cls = OAS31Validator if endpoint.openapi_version.startswith("3.1") else OAS30WriteValidator
    root = {**schema, "components": endpoint.components} if isinstance(schema, dict) else schema
    return cls(root, format_checker=cls.FORMAT_CHECKER, registry=Registry())


def request_errors(endpoint, template):
    errors = []
    schema = body_schema(endpoint)
    if endpoint.request_body and "body" not in template and endpoint.request_body.get("required"):
        errors.append(("body", "", "required"))
    elif "body" in template and schema:
        errors.extend(
            ("body", ".".join(map(str, e.path)), e.validator)
            for e in validator_for(endpoint, schema).iter_errors(template["body"])
        )
    for loc, name, field_schema, required in fields_for(endpoint):
        if loc == "body":
            continue
        values = template.get("headers" if loc == "header" else loc, {})
        if name not in values:
            if required:
                errors.append((loc, name, "required"))
        else:
            errors.extend(
                (loc, name, e.validator)
                for e in validator_for(endpoint, field_schema).iter_errors(values[name])
            )
    return errors


def validate_intent(target, endpoint, template, *, reference=None, strict=False):
    try:
        errors = request_errors(endpoint, template)
        if target.intent in ("valid", "boundary"):
            return {
                "valid": not errors,
                "errors": errors,
                "reason": "" if not errors else "Unintended schema violation",
            }
        selector = target.selector
        location, field, mutation = (selector.get(k) for k in ("location", "field", "mutation"))
        values = template.get("headers" if location == "header" else location, {})
        if mutation == "missing":
            if field in values:
                return {"valid": False, "reason": "Target field was not removed", "errors": errors}
            # Restore only the target field to prove there are no additional violations.
            from copy import deepcopy

            from app.engine.generation.case_generator import example_value

            repaired = deepcopy(template)
            schema = next(
                s for loc, name, s, _ in fields_for(endpoint) if (loc, name) == (location, field)
            )
            section = "headers" if location == "header" else location
            witness = (reference or {}).get(section, {})
            repaired.setdefault(section, {})[field] = (
                witness[field]
                if field in witness
                else schema["example"]
                if "example" in schema
                else example_value(schema, field)
            )
            valid = bool(errors) and not request_errors(endpoint, repaired)
        else:
            keyword = {"type": "type", "enum": "enum"}.get(
                mutation, (mutation or "").removeprefix("outside_")
            )
            allowed_keywords = {keyword, "enum"} if mutation == "type" and not strict else {keyword}
            valid = (
                bool(errors)
                and any(key == keyword for _, _, key in errors)
                and all(
                    loc == location and path == field and key in allowed_keywords
                    for loc, path, key in errors
                )
            )
        return {
            "valid": valid,
            "errors": errors,
            "reason": "" if valid else "Request does not isolate the intended invalid condition",
        }
    except (ValueError, TypeError, KeyError, StopIteration, RecursionError):
        return {
            "valid": False,
            "reason": "Cannot establish request intent from supported contract",
            "errors": [],
        }
