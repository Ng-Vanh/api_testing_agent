"""Recognise resources from paths and schemas alone. Operation names are never consulted."""

import re
from dataclasses import dataclass, field

from app.contracts import EndpointSpec
from app.engine.spec.merge import merged_or_original

SUCCESS = (200, 201, 202, 204)
MAX_DEPTH = 3


@dataclass
class Resource:
    path: str
    id_param: str = ""
    create: EndpointSpec | None = None
    index: EndpointSpec | None = None
    read: EndpointSpec | None = None
    update: EndpointSpec | None = None
    delete: EndpointSpec | None = None
    created_id: str | None = None  # Pointer to the new ID in the create response.
    read_root: str | None = None  # Pointer to the resource object in the read response.
    index_root: str | None = None  # Pointer to the array in the list response.
    id_name: str = ""  # Property that carries the ID.
    gaps: list[str] = field(default_factory=list)

    @property
    def noun(self):
        """Last fixed path segment in a comparable singular form."""
        return singular(self.path.rsplit("/", 1)[-1])


def singular(word):
    word = re.sub(r"[^a-z0-9]", "", word.lower())
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("sses", "shes", "ches", "xes")):
        return word[:-2]
    return word[:-1] if word.endswith("s") and not word.endswith("ss") else word


def plain(schema):
    """Merge allOf and look through an optional wrapper: anyOf/oneOf of one schema and null."""
    schema = merged_or_original(schema)
    for key in ("anyOf", "oneOf"):
        branches = schema.get(key) if isinstance(schema, dict) else None
        if isinstance(branches, list):
            real = [b for b in branches if not (isinstance(b, dict) and b.get("type") == "null")]
            if len(real) == 1 and len(branches) == 2 and isinstance(real[0], dict):
                rest = {k: v for k, v in schema.items() if k not in (key, "default")}
                return {**rest, **merged_or_original(real[0])}
    return schema


def escape(name):
    return name.replace("~", "~0").replace("/", "~1")


def success_statuses(endpoint):
    exact = [int(code) for code in endpoint.responses if re.fullmatch(r"2\d\d", code)]
    return sorted(exact) or (list(SUCCESS) if "2XX" in endpoint.responses else [])


def success_schema(endpoint):
    """JSON schema of the first documented success response that has one."""
    codes = sorted(code for code in endpoint.responses if code.startswith("2"))
    for code in codes:
        for media, content in (endpoint.responses[code].get("content") or {}).items():
            if "json" in media and isinstance(content.get("schema"), dict):
                return plain(content["schema"])
    return {}


def objects(schema, pointer="", depth=0):
    """Every object reachable without going through an array: (pointer, properties)."""
    schema = plain(schema)
    properties = schema.get("properties") if isinstance(schema, dict) else None
    if not isinstance(properties, dict) or depth > MAX_DEPTH:
        return
    yield pointer, properties
    for name, child in properties.items():
        if isinstance(child, dict):
            yield from objects(child, f"{pointer}/{escape(name)}", depth + 1)


def arrays(schema, pointer="", depth=0):
    schema = plain(schema)
    if not isinstance(schema, dict) or depth > MAX_DEPTH:
        return
    if schema.get("type") == "array" or "items" in schema:
        yield pointer, plain(schema.get("items", {}))
        return
    for name, child in (schema.get("properties") or {}).items():
        yield from arrays(child, f"{pointer}/{escape(name)}", depth + 1)


def shallowest(pointers):
    """The single match closest to the root, or None when there is none or a tie."""
    ordered = sorted(pointers, key=lambda pointer: pointer.count("/"))
    if len(ordered) > 1 and ordered[0].count("/") == ordered[1].count("/"):
        return None
    return ordered[0] if ordered else None


def id_type(endpoint, name):
    schema = next(p.get("schema", {}) for p in endpoint.parameters if p["name"] == name)
    return plain(schema).get("type")


def locate_id(resource):
    """Fill in where the ID appears. The path parameter's own name wins over id and _id."""
    schema = success_schema(resource.create)
    wanted = id_type(resource.read, resource.id_param)
    ambiguous = False
    for name in dict.fromkeys([resource.id_param, "id", "_id"]):
        roots = [
            pointer
            for pointer, properties in objects(schema)
            if name in properties and plain(properties[name]).get("type") in (wanted, None)
        ]
        root = shallowest(roots)
        if root is not None:
            resource.id_name, resource.created_id = name, f"{root}/{escape(name)}"
            return
        ambiguous = ambiguous or bool(roots)
    resource.gaps.append(
        "Response tạo mới có nhiều vị trí ID ngang nhau"
        if ambiguous
        else "Response tạo mới không mô tả ID"
    )


def find_resources(endpoints):
    """Collections that can be created and read back by ID, plus collections that can be listed.

    `gaps` says why a template cannot use a resource.
    """
    table = {(e.method, e.path): e for e in endpoints}
    result = []
    for path in sorted({e.path for e in endpoints if not e.path.endswith("}")}):
        resource = Resource(path, create=table.get(("POST", path)), index=table.get(("GET", path)))
        items = {
            match[1]
            for e in endpoints
            if (match := re.fullmatch(re.escape(path) + r"/\{([^{}/]+)\}", e.path))
        }
        if len(items) == 1:
            (resource.id_param,) = items
            item = f"{path}/{{{resource.id_param}}}"
            resource.read = table.get(("GET", item))
            resource.update = table.get(("PATCH", item)) or table.get(("PUT", item))
            resource.delete = table.get(("DELETE", item))
        if "{" in path or not resource.create or not (resource.read or resource.index):
            continue
        if resource.read:
            locate_id(resource)
            name = resource.id_name or "id"
            roots = [p for p, props in objects(success_schema(resource.read)) if name in props]
            resource.read_root = shallowest(roots)
            if resource.id_name and resource.read_root is None:
                resource.gaps.append("Response đọc không mô tả ID của tài nguyên")
        else:
            resource.gaps.append("Không có operation đọc theo ID")
        if resource.index:
            found = [
                pointer
                for pointer, item in arrays(success_schema(resource.index))
                if not resource.id_name or resource.id_name in (item.get("properties") or {})
            ]
            resource.index_root = shallowest(found)
        result.append(resource)
    return result
