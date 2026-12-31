"""Gate 3: can the checks of an obligation notice a wrong response at all?

Recorded responses are changed one value at a time and graded again. Nothing is sent. A check
that never turns to `violated` cannot find a defect, however often it "passes".
"""

import copy
from itertools import chain, islice
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.obligations.evaluate import EmptyList, Unavailable, evaluate, lookup, resolve
from app.obligations.grounding import tokens
from app.obligations.model import expression_references

# strong: some wrong value is noticed. status_only: only a wrong status code is noticed.
# vacuous: nothing is noticed, so the obligation is not worth a reviewer's time.
Level = Literal["strong", "status_only", "vacuous"]

MAX_LEAVES = 400  # Per response; every value a check names directly is always tried.
STATUSES = (200, 400, 404, 500)
FAR = 10**12


class Sensitivity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    level: Level
    # Indexes of checks that no change could violate.
    blind_checks: list[int] = Field(default_factory=list)


def wrong_values(value):
    """Plausible wrong versions of one JSON value."""
    if isinstance(value, bool):
        return [not value, None]
    if isinstance(value, (int, float)):
        return [value + 1, value - 1, 0 if value else 1, -FAR, FAR, None]
    if isinstance(value, str):
        return [value + "~", "", None]
    if value is None:
        return [0, "~"]
    if isinstance(value, list):
        return [[], value + value[-1:]] + ([value[1:]] if len(value) > 1 else [])
    return []


def locations(document, path=()):
    """Every position in a document, containers before their contents."""
    yield path
    children = (
        document.items()
        if isinstance(document, dict)
        else enumerate(document)
        if isinstance(document, list)
        else ()
    )
    for key, child in children:
        yield from locations(child, (*path, key))


def at(document, path):
    for key in path:
        document = document[key]
    return document


def edited(document, path, edit):
    """A copy that shares everything except the containers on the way to `path`."""
    root = copy.copy(document)
    node = root
    for key in path[:-1]:
        node[key] = copy.copy(node[key])
        node = node[key]
    edit(node, path[-1])
    return root


def replaced(document, path, value):
    return edited(document, path, lambda n, k: n.__setitem__(k, value)) if path else value


def without(document, path):
    return edited(document, path, lambda n, k: n.__delitem__(k))


def inserted(document, pointer, value):
    """The document with `pointer` set, creating objects on the way, or None if impossible."""
    parts = tokens(pointer)
    if not parts:
        return None
    root = copy.deepcopy(document) if isinstance(document, (dict, list)) else {}
    node = root
    for index, part in enumerate(parts):
        last = index == len(parts) - 1
        if isinstance(node, list):
            if not part.isdigit() or int(part) > len(node):
                return None
            if int(part) == len(node):
                node.append({})
            if last:
                node[int(part)] = value
            node = node[int(part)]
        elif isinstance(node, dict):
            if last:
                node[part] = value
            elif not isinstance(node.get(part), (dict, list)):
                node[part] = {}
            node = node[part]
        else:
            return None
    return root


def aimed(check, observations, fixtures):
    """Changes that need the check itself: a value that must be absent, appearing."""
    if check.kind == "absent":
        found = inserted(observations[check.step].json_body, check.pointer, "~")
        if found is not None:
            yield check.step, found
    elif check.kind == "not_contains":
        document = observations[check.step].json_body
        items = lookup(document, check.list)
        try:
            unwanted = resolve(check.right, observations, fixtures)
        except (Unavailable, EmptyList):
            return
        if isinstance(items, list):
            example = copy.deepcopy(items[0]) if items else {}
            element = inserted(example, check.item, unwanted) if check.item else unwanted
            path = [int(p) if p.isdigit() else p for p in tokens(check.list)]
            yield check.step, replaced(document, path, [*items, element])


def named(obligation, step, document):
    """Positions the checks read in one response, so that a long list never hides them."""
    pointers = []
    for check in obligation.checks:
        for side in ("left", "right"):
            for kind, argument in expression_references(
                getattr(check, side, None) or {"literal": 0}
            ):
                if kind == "response" and argument[0] == step:
                    pointers.append(argument[1])
        if getattr(check, "step", None) == step and check.kind != "status":
            pointers.append(getattr(check, "pointer", None) or getattr(check, "list", ""))
            if hasattr(check, "item"):
                pointers += [f"{check.list}/0{check.item}"]
    for pointer in pointers:
        path, node = [], document
        for part in tokens(pointer):
            key = int(part) if isinstance(node, list) and part.isdigit() else part
            try:
                node = node[key]
            except (KeyError, IndexError, TypeError):
                break
            path.append(key)
        else:
            yield tuple(path)


def changed_bodies(document, first=()):
    for path in chain(first, islice(locations(document), MAX_LEAVES)):
        for value in wrong_values(at(document, path)):
            yield replaced(document, path, value)
        if path and isinstance(path[-1], str):
            yield without(document, path)


def sensitivity(obligation, observations: dict[str, Any], fixtures=None) -> Sensitivity:
    """Grade every changed response. Only a clear violation counts; missing data does not."""
    fixtures = fixtures or {}
    pending = {
        index
        for index, result in enumerate(evaluate(obligation, observations, fixtures))
        if result.outcome == "holds"
    }
    by_content, by_status = set(), set()

    def grade(step, noticed, **update):
        nonlocal pending
        changed = {**observations, step: observations[step].model_copy(update=update)}
        results = evaluate(obligation, changed, fixtures)
        noticed |= {i for i in pending if results[i].outcome == "violated"}

    for step, observation in observations.items():
        for status in STATUSES:
            if status != observation.status:
                grade(step, by_status, status=status)
    content = {i for i in pending if obligation.checks[i].kind != "status"}
    for index in content:
        if obligation.checks[index].kind in ("absent", "not_contains"):
            for step, body in aimed(obligation.checks[index], observations, fixtures):
                grade(step, by_content, json_body=body, has_json=True)
    for step, observation in observations.items():
        if not observation.has_json or content <= by_content:
            continue
        body_of = observation.json_body
        for body in changed_bodies(body_of, named(obligation, step, body_of)):
            grade(step, by_content, json_body=body)
            if content <= by_content:
                break
    noticed = by_content | by_status
    level = "strong" if by_content else "status_only" if by_status else "vacuous"
    return Sensitivity(level=level, blind_checks=sorted(pending - noticed))
