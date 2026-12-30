"""Mutate one response value at a time; an obligation that never fails checks nothing."""

import collections
import copy
import json
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from harness import RESULTS, judge, load

C = json.loads(RESULTS.read_text())["control"]


def leaves(x, p=()):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from leaves(v, p + (k,))
    elif isinstance(x, list):
        if x:
            yield p, "drop"
        for i, v in enumerate(x[:5]):
            yield from leaves(v, p + (i,))
    else:
        yield p, "val"


def mutate(doc, p, kind):
    d = copy.deepcopy(doc)
    t = d
    if not p:
        return d[:-1] if kind == "drop" else None
    for k in p[:-1]:
        t = t[k]
    v = t[p[-1]]
    t[p[-1]] = (
        v[:-1]
        if kind == "drop"
        else (not v)
        if isinstance(v, bool)
        else v + 1
        if isinstance(v, (int, float))
        else "zz-mutated"
        if isinstance(v, str)
        else "zz"
    )
    return d


def kills(o, tr):
    tr = {**tr, "__fx__": {}}
    body = st = 0
    n = 0
    for s, t in tr.items():
        if s == "__fx__":
            continue
        m = {**tr, s: {**t, "status": 500}}
        st += judge(o, m) == "FAIL"
        for p, k in leaves(t["json"]) if t["json"] is not None else ():
            n += 1
            body += judge(o, {**tr, s: {**t, "json": mutate(t["json"], p, k)}}) == "FAIL"
    return st, body, n


if __name__ == "__main__":
    c = collections.Counter()
    lev = collections.Counter()
    by = collections.defaultdict(collections.Counter)
    for i, o in load():
        x = C[f"{i}:{o['id']}"]
        by[o["evidence"]["level"]][x["verdict"]] += 1
        if x["verdict"] != "PASS":
            continue
        st, b, n = kills(o, x["trace"])
        k = "body" if b else "status-only" if st else "vacuous"
        c[k] += 1
        lev[(i, k)] += 1
        if k == "vacuous":
            print("VACUOUS", i, o["id"])
    print(dict(c), {str(k): v for k, v in sorted(lev.items())})
    print({k: dict(v) for k, v in by.items()})
    # planted degenerate oracles must be rejected
    t = C["1:booking-total-price"]["trace"]
    s = next(k for k, v in t.items() if v["op"] == "createBooking")
    for name, ch in {
        "self-equal": [
            {
                "kind": "compare",
                "op": "eq",
                "left": {"response": [s, "/booking/totalPrice"]},
                "right": {"response": [s, "/booking/totalPrice"]},
            }
        ],
        "any-status": [{"kind": "status", "step": s, "in": [201, 400, 404, 500]}],
        "always-true": [
            {
                "kind": "compare",
                "op": "ne",
                "left": {"response": [s, "/booking/_id"]},
                "right": {"literal": "x"},
            }
        ],
    }.items():
        print("planted", name, kills({"checks": ch}, t)[:2])
