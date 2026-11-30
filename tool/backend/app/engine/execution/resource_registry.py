"""Run-scoped typed resource bindings; no eval, network lookup or global ID pool."""

import copy
import re

from app.storage import SENSITIVE, redact

TOKEN = re.compile(r"\$\{([A-Za-z0-9_.-]+)\}")


def pointer(document, path):
    if not path.startswith("/"):
        raise ValueError("Capture requires an explicit JSON pointer")
    current = document
    try:
        for key in path[1:].split("/"):
            key = key.replace("~1", "/").replace("~0", "~")
            current = current[int(key)] if isinstance(current, list) else current[key]
        return current
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ValueError(f"Missing capture pointer: {path}") from exc


class ResourceRegistry:
    def __init__(self, fixtures=None):
        fixtures = fixtures or {}
        if redact(fixtures) != fixtures:
            raise ValueError("Secret fixture values must use auth environment references")
        self.values = {f"fixture.{key}": copy.deepcopy(value) for key, value in fixtures.items()}

    def resolve(self, key):
        if key not in self.values:
            raise ValueError(f"Unresolved resource: {key}")
        return copy.deepcopy(self.values[key])

    def render(self, value):
        if isinstance(value, dict):
            return {k: self.render(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.render(v) for v in value]
        if not isinstance(value, str):
            return value
        match = TOKEN.fullmatch(value)
        if match:
            return self.resolve(match[1])

        def replace(match):
            bound = self.resolve(match[1])
            if isinstance(bound, (dict, list)):
                raise ValueError("Object/array bindings require a whole placeholder")
            return str(bound)

        return TOKEN.sub(replace, value)

    def capture(self, step_id, captures, document):
        values = {}
        forbidden = {key.replace("-", "_") for key in SENSITIVE}
        for name, path in captures.items():
            parts = [p.lower().replace("-", "_") for p in path.split("/")]
            if any(p in forbidden for p in parts):
                raise ValueError("Secret fields cannot be captured into resource memory")
            value = pointer(document, path)
            if redact(value) != value:
                raise ValueError("Captured resource contains secret fields")
            values[f"{step_id}.{name}"] = copy.deepcopy(value)
        self.values.update(values)
        return values
