"""Turn trial results into a short, ordered list of questions for a reviewer.

Two obligations share a group only when they disagree with the API in the same way about the
same thing. Splitting one rule into two groups costs a click; merging two rules could hide a
defect behind another decision, so every doubt is resolved by splitting.
"""

import json
import re

from pydantic import BaseModel, ConfigDict, Field

from app.engine.coverage.targets import body_schema, names_resource
from app.engine.dependency.resources import plain
from app.obligations.evaluate import instant, number
from app.obligations.grounding import tokens
from app.obligations.model import value_source

ABSENT_NAMES = re.compile(r"missing|nonexist|unknown|absent|not[-_.]?found", re.IGNORECASE)
LEVELS = ("explicit", "hypothesis", "structural")
QUESTIONS = {
    ("conflict", "explicit"): "API có làm sai so với spec không?",
    ("conflict", "hypothesis"): "Đây có phải quy tắc của hệ thống không?",
    ("conflict", "structural"): "Spec thiếu, dữ liệu sai, hay API sai?",
    "content": "Có giữ làm test hồi quy không?",
    "status": "Các ca này chỉ kiểm mã trạng thái. Duyệt cả lô được không?",
}


class Group(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str
    rank: int  # 1 is asked first.
    outcome: str
    level: str
    question: str
    operation_id: str
    members: list[str] = Field(default_factory=list)
    server_error: bool = False


def last_name(pointer):
    names = [part for part in tokens(pointer) if not part.isdigit()]
    return names[-1].lower() if names else ""


def action_of(obligation):
    """The step whose behaviour is under test."""
    actions = [s for s in obligation.steps if s.role == "action"]
    return actions[-1] if actions else obligation.steps[-1]


def leaves(value, path=()):
    source = value_source(value)
    if source or not isinstance(value, (dict, list)):
        yield path, value, source
    elif isinstance(value, dict):
        for key, child in value.items():
            yield from leaves(child, (*path, key))
    else:
        for child in value:
            yield from leaves(child, (*path, "*"))


def request_features(obligation, step, endpoint):
    """What is unusual about a request, in terms two proposals would share.

    An empty result means the reason is not visible here, not that the request is ordinary.
    """
    found = set()
    request = step.request
    parameters = {p["name"]: plain(p.get("schema", {})) for p in endpoint.parameters}
    schema = plain(body_schema(endpoint))
    properties = {n: plain(s) for n, s in (schema.get("properties") or {}).items()}
    for path, value, source in leaves(request):
        name = ".".join(path[1:]).lower()
        field = str(path[-1])
        declared = parameters.get(field, {}) if path[0] != "body" else properties.get(field, {})
        # A literal ID was invented by the author, so it names nothing that exists.
        invented = (
            source is None
            and isinstance(value, (str, int))
            and names_resource("path" if path[0] == "path" else "body", field, declared)
        )
        kind, argument = source or (None, None)
        if (kind == "fixture" and ABSENT_NAMES.search(argument)) or (
            invented or (kind == "generate" and argument in ("object_id", "integer_id", "uuid"))
        ):
            found.add(f"unknown:{name}")
        elif number(value) and value < 0:
            found.add(f"negative:{name}")
        elif number(value) and value == 0:
            found.add(f"zero:{name}")
        elif value is None or value == "":
            found.add(f"empty:{name}")
        elif path[0] in ("path", "query") and source is None:
            found.add(f"value:{name}={json.dumps(value)}")

    body = request.get("body")
    if isinstance(body, dict):
        for name in schema.get("required", []):
            if name not in body:
                found.add(f"missing:{name.lower()}")
        if not body:
            found.add("empty-body")
        for name, value in body.items():
            allowed = properties.get(name, {}).get("enum")
            if allowed and isinstance(value, (str, int)) and value not in allowed:
                found.add(f"enum:{name.lower()}")
        references = {}
        for name, value in body.items():
            if value_source(value) and value_source(value)[0] in ("fixture", "from"):
                references.setdefault(json.dumps(value, sort_keys=True), []).append(name.lower())
        for names in references.values():
            if len(names) > 1:
                found.add("same:" + ",".join(sorted(names)))
        moments = [(n.lower(), instant(v)) for n, v in body.items() if instant(v)]
        for (first, start), (second, end) in zip(moments, moments[1:], strict=False):
            if end <= start:
                found.add(f"order:{first},{second}")
        counts = [
            n for n, v in body.items() if number(v) and re.search("count|total|num", n.lower())
        ]
        lists = [n for n, v in body.items() if isinstance(v, list)]
        if len(counts) == len(lists) == 1 and body[counts[0]] != len(body[lists[0]]):
            found.add(f"count:{counts[0].lower()}")

        # A value already used by an earlier call of the same operation tests uniqueness.
        for earlier in obligation.steps:
            if earlier.id == step.id:
                break
            if earlier.operation_id != step.operation_id:
                continue
            sent = earlier.request.get("body") or {}
            for name, value in body.items():
                shape = properties.get(name, {})
                if shape.get("type") != "string" or shape.get("enum") or shape.get("format"):
                    continue  # Dates, choices and amounts repeat without meaning anything.
                kind, argument = value_source(value) or (None, None)
                again = kind == "request" and argument == [earlier.id, f"/body/{name}"]
                literal = isinstance(value, str) and sent.get(name) == value
                fresh = (
                    kind == "fixture" and argument.startswith("new.") and sent.get(name) == value
                )
                if again or literal or fresh:
                    found.add(f"repeat:{name.lower()}")
    return found


def skeleton(expression, operation):
    """An expression without step names or literal values: sub(op/seats, request/count)."""
    kind, argument = next(iter(expression.items()))
    if kind in ("response", "request"):
        owner = operation[argument[0]] if kind == "response" else "request"
        return f"{owner}/{last_name(argument[1])}"
    if kind == "len":
        return f"len({skeleton(argument, operation)})"
    if kind in ("add", "sub", "mul"):
        return f"{kind}({','.join(skeleton(item, operation) for item in argument)})"
    return kind


def signature(check, obligation):
    """What one check is about, without the values or step names a proposal happened to use."""
    operation = {step.id: step.operation_id for step in obligation.steps}
    if check.kind == "status":
        wanted = "accept" if min(check.allowed) < 300 else "reject"
        return ("status", operation[check.step], wanted)
    if check.kind in ("absent", "exists"):
        return (check.kind, last_name(check.pointer))
    right = check.right
    if check.kind == "forall" and check.op == "eq" and right == {"literal": None}:
        return ("absent", last_name(check.item))
    if check.kind != "compare":
        return (check.kind, operation[check.step], last_name(check.item), getattr(check, "op", ""))
    sides = [skeleton(side, operation) for side in (check.left, right)]
    return ("compare", check.op, *(sorted(sides) if check.op in ("eq", "ne") else sides))


def status_class(result):
    return f"{str(result['actual'])[:1]}xx"


def features_of(obligation, step, endpoints):
    endpoint = endpoints.get(step.operation_id)
    return request_features(obligation, step, endpoint) if endpoint else set()


def conflict_key(obligation, run, endpoints):
    violated = [c for c in run["checks"] if c["outcome"] == "violated"]
    content = [c for c in violated if c["kind"] != "status"]
    if content:
        first = signature(obligation.checks[content[0]["index"]], obligation)
        if first[0] == "absent":
            return first
        return (action_of(obligation).operation_id, *first)

    checks = [(obligation.checks[c["index"]], c) for c in violated]
    subject = next(s for s in obligation.steps if s.id == checks[0][0].step)
    features = features_of(obligation, subject, endpoints)
    differences = [
        (*signature(check, obligation), status_class(result)) for check, result in checks
    ]
    if features:
        return (subject.operation_id, "request", *sorted(features), str(differences[0]))
    if len(differences) > 1:
        # The same sequence going wrong at the same several points is one behaviour.
        flow = [step.operation_id for step in obligation.steps]
        return (subject.operation_id, "flow", *flow, *map(str, differences))
    return (subject.operation_id, "single", obligation.id)


def consistent_key(obligation, endpoints):
    subject = action_of(obligation)
    content = [c for c in obligation.checks if c.kind != "status"]
    if not content:
        return (subject.operation_id, "status-only")
    # Agreeing with the API says little about sameness, so more has to match than for a conflict.
    wanted = sorted(signature(c, obligation)[1:] for c in obligation.checks if c.kind == "status")
    body = subject.request.get("body")
    fields = sorted(body) if isinstance(body, dict) else []
    return (
        subject.operation_id,
        *signature(content[0], obligation),
        *sorted(features_of(obligation, subject, endpoints)),
        "fields:" + ",".join(fields),
        "statuses:" + ",".join("/".join(item) for item in wanted),
    )


def triage(items, endpoints):
    """`items` is [(obligation, trial result dict)]. Returns (groups in order, not reviewable).

    Obligations that did not run to a result are listed apart: there is nothing to judge yet.
    So are those whose checks accept any response (gate 3): approving one would prove nothing.
    """
    known = {e.operation_id: e for e in endpoints}
    groups, waiting = {}, []
    for obligation, trial in items:
        outcome = trial["outcome"]
        if outcome not in ("consistent", "conflict"):
            waiting.append(obligation.id)
            continue
        noticed = (trial.get("sensitivity") or {}).get("level")
        if outcome == "consistent" and noticed == "vacuous":
            waiting.append(obligation.id)
            continue
        level = obligation.evidence.level
        if outcome == "conflict":
            run = next(r for r in trial["runs"] if r["outcome"] == "conflict")
            key = conflict_key(obligation, run, known)
            rank, question = LEVELS.index(level) + 1, QUESTIONS[outcome, level]
        else:
            key = consistent_key(obligation, known)
            rank = 5 if key[-1] == "status-only" or noticed == "status_only" else 4
            question = QUESTIONS["status" if rank == 5 else "content"]
        name = json.dumps([outcome, *key], ensure_ascii=False)
        group = groups.get(name)
        if group is None or rank < group.rank:
            # The strongest evidence in a group decides what is asked, and when.
            members = group.members if group else []
            groups[name] = group = Group(
                key=name,
                rank=rank,
                outcome=outcome,
                level=level,
                question=question,
                operation_id=action_of(obligation).operation_id,
                members=members,
                server_error=bool(group and group.server_error),
            )
        group.members.append(obligation.id)
        group.server_error = group.server_error or bool(trial["server_errors"])
    ordered = sorted(
        groups.values(), key=lambda g: (g.rank, not g.server_error, -len(g.members), g.key)
    )
    return ordered, waiting
