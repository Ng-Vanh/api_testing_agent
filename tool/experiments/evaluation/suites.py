"""The test suite of each arm. Every suite is an ordered list of tests; order is part of the arm.

random    B1  type-correct random requests; anything undocumented is a failure
original  B2  the tool before this work (commit 3e3e6be), exported to cases-original.json
rules     B3  strengthened single-request rules plus rule-derived sequences
direct    B4  a model writes tests and expected results itself, no gates, no reviewer
proposed  P   rules plus model obligations that pass gate 1
"""

import json
import random
import string
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "obligation-pilot")]
from names import SPEC  # noqa: E402

PROPOSALS = HERE / "proposals"


def seeded(prefix, index):
    return prefix + str(index).zfill(22)


SEEDED = {
    "airport": "a1",
    "aircraft": "a2",
    "user": "a3",
    "passenger": "a4",
    "flight": "a5",
    "booking": "a6",
}
# Names used by rules, by the model and by the reference tests, for records in QAirline's seed.
REFERENCES = {
    f"{kind}{number}.id": seeded(prefix, index)
    for kind, prefix in SEEDED.items()
    for number, index in (("", 1), ("2", 2), ("3", 3))
} | {
    # User 1 has no booking; two and three have some.
    "user.id": seeded("a3", 2),
    "user2.id": seeded("a3", 3),
    "user3.id": seeded("a3", 1),
    "userID": seeded("a3", 2),
    "flightID": seeded("a5", 1),
    "passengerIDsItem": seeded("a4", 1),
    "departureAirport": seeded("a1", 1),
    "arrivalAirport": seeded("a1", 2),
    "aircraft": seeded("a2", 1),
}
PATH_KINDS = {
    "airports": "airport",
    "aircrafts": "aircraft",
    "users": "user",
    "passengers": "passenger",
    "flights": "flight",
    "bookings": "booking",
}
FIXTURES = [f"{kind}{number}.id" for kind in SEEDED for number in ("", "2")]


def spec():
    from app.engine.spec import analyze

    return analyze(SPEC)


INTENTS = {"valid": "hợp lệ", "invalid": "không hợp lệ", "boundary": "giá trị biên"}


# Single requests


def bind(value, path):
    """Fill {{variables}} with seeded records. Raises KeyError when the seed has none."""
    if isinstance(value, dict):
        return {k: bind(v, path) for k, v in value.items()}
    if isinstance(value, list):
        return [bind(v, path) for v in value]
    if isinstance(value, str) and value.startswith("{{") and value.endswith("}}"):
        name = value[2:-2]
        if name == "password":
            return "Eval-pass-1"
        if name == "id":
            return REFERENCES[PATH_KINDS[path.split("/")[2]] + ".id"]
        return REFERENCES[name]
    return value


def cases(exported, endpoints):
    """Bound cases from export_cases.py, and how many could not be bound."""
    paths = {e.operation_id: e.path for e in endpoints}
    tests, unbound = [], 0
    for case in exported:
        try:
            request = bind(case["request"], paths[case["operation_id"]])
        except KeyError:
            unbound += 1
            continue
        doc = {k: case[k] for k in ("operation_id", "statuses", "schemas")} | {"request": request}
        title = f"Ca {INTENTS[case['intent']]}, kiểu {case['mutation'] or 'mẫu'}"
        tests.append({"kind": "case", "id": case["case_id"], "title": title, "doc": doc})
    return tests, unbound


def random_value(schema, rng, name="", depth=0):
    from app.obligations.propose import plain

    schema = plain(schema)
    if schema.get("enum"):
        return rng.choice(schema["enum"])
    kind = schema.get("type") or ("object" if "properties" in schema else "string")
    if kind == "object":
        required = set(schema.get("required", []))
        return {
            k: random_value(v, rng, k, depth + 1)
            for k, v in (schema.get("properties") or {}).items()
            if depth < 6 and (k in required or rng.random() < 0.5)
        }
    if kind == "array":
        return [random_value(schema.get("items", {}), rng, name, depth + 1) for _ in range(2)][
            : rng.randint(0, 2)
        ]
    if kind == "integer":
        return rng.randint(-10, 1000)
    if kind == "number":
        return round(rng.uniform(-10, 1000), 2)
    if kind == "boolean":
        return rng.random() < 0.5
    if schema.get("format") in ("date", "date-time"):
        day = f"2027-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
        hour = f"T{rng.randint(0, 23):02d}:00:00.000Z"
        return day if schema["format"] == "date" else day + hour
    if schema.get("format") == "email":
        return "".join(rng.choices(string.ascii_lowercase, k=8)) + "@example.test"
    if schema.get("pattern", "").startswith("^[a-fA-F0-9]") or "24" in schema.get("pattern", ""):
        # The same records the other arms may use, half of the time.
        known = sorted(set(REFERENCES.values()))
        return rng.choice(known) if rng.random() < 0.5 else f"{rng.getrandbits(96):024x}"
    return "".join(rng.choices(string.ascii_letters + string.digits, k=rng.randint(1, 12)))


def random_suite(seed, count=400):
    from export_cases import accepted

    from app.engine.coverage.targets import body_schema

    rng, endpoints, tests = random.Random(seed), spec(), []
    while len(tests) < count:
        for e in rng.sample(endpoints, len(endpoints)):
            request = {}
            for p in e.parameters:
                if p["in"] in ("path", "query") and (p.get("required") or rng.random() < 0.5):
                    value = random_value(p.get("schema", {}), rng, p["name"])
                    if p["in"] == "path" and p["name"] == "id" and rng.random() < 0.5:
                        kind = PATH_KINDS.get(e.path.split("/")[2])
                        value = REFERENCES.get(f"{kind}.id", value)
                    request.setdefault(p["in"], {})[p["name"]] = value
            if body_schema(e):
                request["body"] = random_value(body_schema(e), rng)
            codes = [c for c in e.responses if c.isdigit() and int(c) < 500]
            statuses, schemas = accepted(e, codes)
            doc = {
                "operation_id": e.operation_id,
                "request": request,
                "statuses": statuses,
                "schemas": schemas,
            }
            tests.append({"kind": "case", "id": f"random-{seed}-{len(tests)}", "doc": doc})
    return tests[:count]


# Sequences


def obligation_tests(obligations):
    return [
        {"kind": "obligation", "id": o.id, "doc": json.loads(o.canonical())} for o in obligations
    ]


def interleave(*parts):
    """Take one from each source in turn, so that no source fills a small budget alone."""
    result = []
    for index in range(max(map(len, parts))):
        result += [part[index] for part in parts if index < len(part)]
    return result


def original():
    return cases(json.loads((HERE / "cases-original.json").read_text()), spec())[0]


def rule_parts():
    from app.obligations.templates import derive

    endpoints = spec()
    single, _ = cases(json.loads((HERE / "cases-rules.json").read_text()), endpoints)
    return obligation_tests(derive(endpoints)[0]), single


def saved(arm, number):
    return json.loads((PROPOSALS / f"{arm}-{number}.json").read_text())


def model_tests(number):
    """What passes gate 1 in one saved round of the proposer."""
    from app.obligations.propose import propose
    from app.obligations.templates import derive

    endpoints = spec()
    result = propose(
        endpoints,
        json.loads(SPEC.read_text()),
        saved=saved("proposed", number)["raw"],
        fixtures=FIXTURES,
        known=derive(endpoints)[0],
    )
    return obligation_tests([a.obligation for a in result.accepted])


def suite(arm, number=1):
    if arm == "random":
        return random_suite(number)
    if arm == "original":
        return original()
    if arm == "rules":
        return interleave(*rule_parts())
    if arm == "proposed":
        sequences, single = rule_parts()
        # Rules about behaviour first, single status checks last. Chosen on the public faults.
        return model_tests(number) + sequences + single
    if arm == "direct":
        from direct import tests

        return tests(saved("direct", number))
    raise ValueError(f"Unknown arm {arm}")
