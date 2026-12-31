"""Rules that derive multi-step obligations from the contract alone. No model is called.

Every derived obligation is `structural` evidence: it follows from how a REST resource is
normally organised, not from a sentence in the spec. A conflict may therefore be a spec gap.
"""

import copy
import re
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ConfigDict

from app.engine.coverage.targets import (
    body_schema,
    make_target,
    names_resource,
    targets_for,
)
from app.engine.dependency.resources import (
    escape,
    find_resources,
    plain,
    singular,
    success_schema,
    success_statuses,
)
from app.engine.generation.intent_validator import validator_for
from app.generation.constraints import NoWitness, UnsupportedConstraint
from app.generation.core import build_base, generate_request, quality
from app.obligations.model import Obligation, value_source
from app.storage import SENSITIVE

UNIQUE_LENGTH = 9  # What the `unique` generator produces.
REJECTED = [400, 401, 403, 404, 409, 422, 500]
MAX_FAILURES = 6
MAX_RELATED = 2
CLOCK = datetime(2030, 1, 2, 8, tzinfo=UTC)
FAILURES = (ValueError, TypeError, KeyError, ArithmeticError, StopIteration, IndexError)


class Skipped(BaseModel):
    """A template that could not be applied, with the reason a tester can act on."""

    model_config = ConfigDict(extra="forbid")
    subject: str
    template: str
    reason: str


def slug(text):
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", text)
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60].strip("-") or "operation"


def source_of(endpoint):
    return f"/paths/{escape(endpoint.path)}/{endpoint.method.lower()}"


def secret_name(name):
    return name.lower().replace("-", "_") in {s.replace("-", "_") for s in SENSITIVE}


def free_text(schema):
    """A string that any short token satisfies, so a fresh value cannot clash with a record.

    An example does not make a field fixed: it often shows a record that already exists.
    """
    fixed = {"enum", "const", "pattern", "format", "default"}
    return (
        schema.get("type") == "string"
        and not fixed & schema.keys()
        and schema.get("minLength", 0) <= UNIQUE_LENGTH <= schema.get("maxLength", UNIQUE_LENGTH)
    )


class Body:
    """A valid request body in which references, secrets and unique text are placeholders."""

    def __init__(self, endpoint, target=None, *, alias=dict):
        self.endpoint = endpoint
        target = target or make_target(endpoint.operation_id, "intent")
        self.witness, self.variables = build_base(endpoint, target)
        self.moments = 0
        self.names = alias(self.variables)  # Field name to fixture name.

    def template(self, value, schema, name=""):
        schema = plain(schema)
        if name in self.variables and not isinstance(value, (dict, list)):
            if secret_name(name):
                return {"generate": "password"} if name.lower() == "password" else value
            return {"fixture": self.names.get(name, name)}
        if isinstance(value, dict):
            properties = schema.get("properties") or {}
            filled = {k: self.template(v, properties.get(k, {}), k) for k, v in value.items()}
            return (
                {"literal": filled} if value_source(filled) and not value_source(value) else filled
            )
        if isinstance(value, list):
            return [self.template(v, schema.get("items", {}), name + "Item") for v in value]
        if schema.get("format") == "email":
            return {"generate": "email"}
        if schema.get("format") == "date-time" and "example" not in schema:
            # Later fields get later moments, so start/end pairs are usually in order.
            self.moments += 1
            moment = CLOCK + timedelta(hours=self.moments)
            return moment.strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"generate": "unique"} if free_text(schema) else value

    def request(self, request=None, keep=(None, None)):
        """Placeholders for one concrete request (default: the valid witness).

        The field at `keep` = (section, name) goes out exactly as given.
        """
        self.moments = 0
        original = self.witness if request is None else request
        request = copy.deepcopy(original)
        if "body" in request:
            request["body"] = self.template(request["body"], body_schema(self.endpoint))
        for section in ("path", "query"):
            for name in request.get(section, {}):
                if name in self.variables:
                    request[section][name] = {"fixture": self.names.get(name, name)}
        section, name = keep
        if name in original.get(section, {}):
            request[section][name] = original[section][name]
        return {k: v for k, v in request.items() if k in ("path", "query", "body")}


def scalars(schema, pointer="", depth=0):
    """Scalar properties of an object, by pointer."""
    schema = plain(schema)
    for name, child in (schema.get("properties") or {}).items():
        child = plain(child)
        where = f"{pointer}/{escape(name)}"
        if child.get("properties") and depth < 3:
            yield from scalars(child, where, depth + 1)
        elif child.get("type") in ("string", "integer", "number", "boolean"):
            yield where, name, child


def at(schema, pointer):
    for part in [p for p in pointer.split("/") if p]:
        name = part.replace("~1", "/").replace("~0", "~")
        schema = plain(schema).get("properties", {}).get(name, {})
    return plain(schema)


def value_at(value, pointer):
    for part in [p for p in pointer.split("/") if p]:
        name = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(value, dict) or name not in value:
            return None
        value = value[name]
    return value


def describe(selector):
    """The broken condition in words, for the reviewer."""
    field, mutation = selector["field"], selector["mutation"]
    phrases = {
        "missing": f"thiếu {field}",
        "type": f"{field} sai kiểu dữ liệu",
        "enum": f"{field} nằm ngoài danh sách cho phép",
        "unknown_resource": f"{field} không tồn tại",
    }
    return phrases.get(mutation) or f"{field} vượt giới hạn {mutation.removeprefix('outside_')}"


def step(name, endpoint, role, **request):
    return {"id": name, "operation_id": endpoint.operation_id, "role": role, "request": request}


def status(name, allowed):
    return {"kind": "status", "step": name, "in": allowed}


def same(left, right):
    return {"kind": "compare", "op": "eq", "left": left, "right": right}


def make(identifier, title, endpoint, steps, checks):
    return Obligation.model_validate(
        {
            "id": identifier,
            "title": title,
            "evidence": {"level": "structural", "pointer": source_of(endpoint)},
            "steps": steps,
            "checks": checks,
        }
    )


class Deriver:
    def __init__(self, endpoints):
        self.endpoints = endpoints
        self.resources = find_resources(endpoints)
        self.obligations, self.skipped = [], []

    def skip(self, subject, template, reason):
        self.skipped.append(Skipped(subject=subject, template=template, reason=str(reason)))

    def attempt(self, subject, template, build):
        try:
            made = build()
        except (NoWitness, UnsupportedConstraint) as exc:
            self.skip(subject, template, exc)
        except FAILURES as exc:
            self.skip(subject, template, f"Không dựng được chuỗi: {exc}"[:300])
        else:
            self.obligations.extend(made)

    def derive(self):
        for resource in self.resources:
            for template, build in (
                ("create-read", self.create_read),
                ("update-read", self.update_read),
                ("delete-read", self.delete_read),
            ):
                if template == "update-read" and not resource.update:
                    continue
                if template == "delete-read" and not resource.delete:
                    continue
                if resource.gaps:
                    self.skip(resource.path, template, "; ".join(resource.gaps))
                    continue
                self.attempt(resource.path, template, lambda b=build, r=resource: b(r))
            for endpoint in (resource.create, resource.update):
                if endpoint:
                    self.failures(resource, endpoint)
        return self.obligations, self.skipped

    # Building blocks

    def owner(self, name):
        """The readable resource an ID field points to, judged by the end of its name."""
        word = singular(re.sub(r"_?(?:IDs?|Ids?|ids?)$", "", name.removesuffix("Item")) or name)
        return next(
            (r for r in self.resources if r.read and r.noun and word.endswith(r.noun)), None
        )

    def aliases(self, variables):
        """Name fixtures by resource (`user.id`, `user2.id`), as model proposals do."""
        names, used = {}, {}
        for name in variables:
            owner = self.owner(name)
            if owner:
                used[owner.noun] = number = used.get(owner.noun, 0) + 1
                names[name] = f"{owner.noun}{number if number > 1 else ''}.id"
        return names

    def body(self, endpoint, target=None):
        return Body(endpoint, target, alias=self.aliases)

    def created(self, resource, role="setup"):
        request = self.body(resource.create).request()
        return step("create", resource.create, role, **request), request

    def item(self, resource, name, endpoint, role, source="create", **request):
        reference = {"from": [source, resource.created_id]}
        return step(name, endpoint, role, path={resource.id_param: reference}, **request)

    def sent_fields(self, resource, request, endpoint):
        """Fields sent in a body that the read response documents with the same type."""
        shape = at(success_schema(resource.read), resource.read_root)
        readable = {pointer: schema for pointer, _, schema in scalars(shape)}
        for pointer, name, schema in scalars(body_schema(endpoint)):
            documented = readable.get(pointer)
            if (
                documented
                and documented["type"] == schema["type"]
                and not secret_name(name)
                and value_at(request.get("body"), pointer) is not None
            ):
                yield pointer, name, schema

    def read_back(self, resource, source, pointers):
        return [
            same(
                {"response": ["read", resource.read_root + pointer]},
                {"request": [source, "/body" + pointer]},
            )
            for pointer in pointers
        ]

    # Templates

    def create_read(self, resource):
        make_step, request = self.created(resource, "action")
        steps = [make_step, self.item(resource, "read", resource.read, "observe")]
        base = [
            status("create", success_statuses(resource.create)),
            status("read", success_statuses(resource.read)),
        ]
        plain, references = [], []
        for pointer, name, schema in self.sent_fields(resource, request, resource.create):
            linked = names_resource("body", name, schema)
            (references if linked else plain).append(pointer)
        name = slug(resource.create.operation_id)
        made = [
            make(
                f"{name}-read-back",
                f"{resource.create.operation_id}: đọc lại phải thấy đúng dữ liệu vừa tạo",
                resource.create,
                steps,
                [*base, *self.read_back(resource, "create", plain)][:20],
            )
        ]
        if references:
            # Kept apart: APIs often expand references, which the reviewer should judge alone.
            made.append(
                make(
                    f"{name}-read-back-references",
                    f"{resource.create.operation_id}: đọc lại phải thấy đúng ID tham chiếu",
                    resource.create,
                    steps,
                    [*base, *self.read_back(resource, "create", references)][:20],
                )
            )
        return made

    def changed(self, resource, created):
        """One field to update, with a new value: text first, then number, enum, boolean."""
        endpoint = resource.update
        options = []
        shape = at(success_schema(resource.read), resource.read_root)
        readable = {pointer: schema for pointer, _, schema in scalars(shape)}
        for pointer, name, schema in scalars(body_schema(endpoint)):
            if (
                pointer.count("/") != 1
                or readable.get(pointer, {}).get("type") != schema["type"]
                or schema.get("readOnly")
                or secret_name(name)
                or names_resource("body", name, schema)
            ):
                continue
            old = value_at(created.get("body"), pointer)
            valid = validator_for(endpoint, schema).is_valid
            if free_text(schema):
                options.append((0, name, {"generate": "unique"}))
            elif schema["type"] in ("integer", "number") and "enum" not in schema:
                start = old if isinstance(old, (int, float)) else schema.get("minimum", 0)
                jump = schema.get("multipleOf", 1)
                for value in (start + jump, start - jump):
                    if valid(value) and value != old:
                        options.append((1, name, value))
                        break
            elif schema.get("enum"):
                value = next((v for v in schema["enum"] if v != old and valid(v)), None)
                if value is not None:
                    options.append((2, name, value))
            elif schema["type"] == "boolean":
                options.append((3, name, old is not True))
        if not options:
            raise UnsupportedConstraint("Không có trường nào vừa sửa được vừa đọc lại được")
        _, name, value = min(options, key=lambda option: option[0])
        return name, value

    def update_read(self, resource):
        make_step, created = self.created(resource)
        name, value = self.changed(resource, created)
        body = self.body(
            resource.update,
            make_target(
                resource.update.operation_id, "intent", selector={"location": "body", "field": name}
            ),
        ).request()["body"]
        body = {**body, name: value}
        steps = [
            make_step,
            self.item(resource, "update", resource.update, "action", body=body),
            self.item(resource, "read", resource.read, "observe"),
        ]
        checks = [
            status("update", success_statuses(resource.update)),
            status("read", success_statuses(resource.read)),
            *self.read_back(resource, "update", ["/" + escape(name)]),
        ]
        return [
            make(
                f"{slug(resource.update.operation_id)}-read-back",
                f"{resource.update.operation_id}: đọc lại phải thấy {name} vừa sửa",
                resource.update,
                steps,
                checks,
            )
        ]

    def delete_read(self, resource):
        make_step, _ = self.created(resource)
        steps = [
            make_step,
            self.item(resource, "delete", resource.delete, "action"),
            self.item(resource, "read", resource.read, "observe"),
        ]
        gone = [code for code in (404, 410) if str(code) in resource.read.responses] or [404]
        checks = [status("delete", success_statuses(resource.delete)), status("read", gone)]
        if resource.index and resource.index_root is not None:
            steps.append(step("list", resource.index, "observe"))
            checks.append(
                {
                    "kind": "not_contains",
                    "step": "list",
                    "list": resource.index_root,
                    "item": "/" + escape(resource.id_name),
                    "right": {"response": ["create", resource.created_id]},
                }
            )
        return [
            make(
                f"{slug(resource.delete.operation_id)}-gone",
                f"{resource.delete.operation_id}: sau khi xóa không đọc lại được nữa",
                resource.delete,
                steps,
                checks,
            )
        ]

    def broken_requests(self, endpoint):
        """Invalid requests worth a state check: every unknown reference, then one per mutation."""
        chosen, seen = [], set()
        targets = [
            t
            for t in targets_for([endpoint], unknown_resources=True)
            if t.selectable and t.intent == "invalid"
        ]
        targets.sort(key=lambda t: t.selector["mutation"] != "unknown_resource")
        for target in targets:
            mutation = target.selector["mutation"]
            if mutation != "unknown_resource":
                if mutation in seen:
                    continue
                seen.add(mutation)
            chosen.append(target)
        return chosen[:MAX_FAILURES]

    def related(self, request, chosen):
        """Resources the request refers to, whose state it might touch before failing."""
        found = []
        for name, value in (request.get("body") or {}).items():
            source = value_source(value)
            if name == chosen or not source or source[0] != "fixture":
                continue
            owner = self.owner(name)
            if owner and not owner.gaps:
                found.append((owner, value))
        return found[:MAX_RELATED]

    def failures(self, resource, endpoint):
        subject = endpoint.operation_id
        if not resource.index:
            self.skip(subject, "failure-unchanged", "Không có operation liệt kê để so trạng thái")
            return
        if endpoint is not resource.create and resource.gaps:
            self.skip(subject, "failure-unchanged", "; ".join(resource.gaps))
            return
        for target in self.broken_requests(endpoint):
            label = "{mutation}-{location}-{field}".format(**target.selector)
            self.attempt(
                subject,
                f"failure-unchanged:{label}",
                lambda t=target, n=label: [self.failure(resource, endpoint, t, n)],
            )

    def failure(self, resource, endpoint, target, label):
        body = self.body(endpoint, target)
        concrete = generate_request(endpoint, target, body.witness)
        if not quality(endpoint, target, concrete, body.witness)["valid"]:
            raise UnsupportedConstraint("Không cô lập được điều kiện sai trong request")
        location, field = target.selector["location"], target.selector["field"]
        request = body.request(concrete, keep=(location, field))
        steps, before, after = [], [], []
        if endpoint is not resource.create:
            made, _ = self.created(resource)
            steps.append(made)
            if (location, field) != ("path", resource.id_param):
                request["path"] = {resource.id_param: {"from": ["create", resource.created_id]}}
        watched = [("list", resource.index, {})]
        for number, (owner, value) in enumerate(self.related(request, field), 1):
            watched.append((f"related{number}", owner.read, {"path": {owner.id_param: value}}))
        for name, reader, wanted in watched:
            before.append(step(f"{name}-before", reader, "setup", **wanted))
            after.append(step(f"{name}-after", reader, "observe", **wanted))
        steps += [*before, step("attempt", endpoint, "action", **request), *after]
        documented = [int(c) for c in endpoint.responses if re.fullmatch(r"[45]\d\d", c)]
        checks = [status("attempt", sorted({*REJECTED, *documented})[:20])]
        checks += [
            same({"response": [f"{name}-after", ""]}, {"response": [f"{name}-before", ""]})
            for name, _, _ in watched
        ]
        return make(
            f"{slug(endpoint.operation_id)}-unchanged-{slug(label)}"[:100].strip("-"),
            f"{endpoint.operation_id}: khi {describe(target.selector)}, request phải bị từ chối "
            "và dữ liệu giữ nguyên",
            endpoint,
            steps,
            checks,
        )


def derive(endpoints):
    """Return (obligations, skipped) for a whole spec, in a stable order."""
    return Deriver(endpoints).derive()
