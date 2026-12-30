"""Pilot: run LLM-proposed obligations on the isolated QAirline and on seeded faults.

Usage (from tool/backend): PYTHONPATH=. python ../experiments/obligation-pilot/harness.py SHARDS VARIANT...
Run `control` first; fault variants only rerun obligations that passed there.
"""

import collections
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
PILOT = HERE
REPO = HERE.parents[2]
SCR = REPO / "tool/data/obligation-pilot"
SCR.mkdir(parents=True, exist_ok=True)
RESULTS = SCR / "results.json"
SPEC = json.loads((REPO / "QAirline/specs/qairline_openapi.json").read_text())
OPS = {
    o["operationId"]: (m.upper(), p, o)
    for p, i in SPEC["paths"].items()
    for m, o in i.items()
    if isinstance(o, dict) and "operationId" in o
}
EXTRA = [
    "price-ignores-count",
    "no-seat-hold",
    "accept-count-mismatch",
    "accept-bad-times",
    "delete-airport-noop",
    "update-aircraft-lost",
    "update-booking-stale-price",
    "user-link-missing",
    "search-wrong-destination",
]
ORIG = ["booking-price", "cancel-seats", "passenger-shape"]
TOUCH = {
    "price-ignores-count": "createBooking",
    "no-seat-hold": "createBooking",
    "accept-count-mismatch": "createBooking",
    "user-link-missing": "createBooking",
    "booking-price": "createBooking",
    "accept-bad-times": "createFlight",
    "delete-airport-noop": "deleteAirport",
    "update-aircraft-lost": "updateAircraft",
    "update-booking-stale-price": "updateBooking",
    "search-wrong-destination": "searchFlights",
    "cancel-seats": "deleteBooking",
    "passenger-shape": "listPassengers",
}


class Miss(Exception):
    pass


def ptr(d, p):
    if p in ("", "/"):
        return d
    for k in p.strip("/").split("/"):
        k = k.replace("~1", "/").replace("~0", "~")
        try:
            d = d[int(k)] if isinstance(d, list) else d[k]
        except (KeyError, IndexError, TypeError, ValueError):
            raise Miss(p)
    return d


def ev(e, tr):
    k, v = next(iter(e.items()))
    if k == "literal":
        return v
    if k == "response":
        return ptr(tr[v[0]]["json"], v[1])
    if k == "request":
        return ptr(tr[v[0]]["request"], v[1])
    if k == "fixture":
        return tr["__fx__"][v]
    if k == "len":
        return len(ev(v, tr))
    a, b = (ev(x, tr) for x in v)
    return a + b if k == "add" else a - b if k == "sub" else a * b


def cmp(op, a, b):
    if op == "eq":
        return a == b
    if op == "ne":
        return a != b
    if a is None or b is None:
        raise Miss("null")
    return {"lt": a < b, "le": a <= b, "gt": a > b, "ge": a >= b}[op]


def check(c, tr):
    if c["kind"] == "status":
        return tr[c["step"]]["status"] in c["in"]
    if c["kind"] == "absent":
        try:
            ptr(tr[c["step"]]["json"], c["pointer"])
            return False
        except Miss:
            return True
    if c["kind"] == "compare":
        return cmp(c["op"], ev(c["left"], tr), ev(c["right"], tr))
    if c["kind"] == "forall":
        xs = ptr(tr[c["step"]]["json"], c["list"])
        if not isinstance(xs, list):
            raise Miss("list")
        if not xs:
            raise Miss("empty list")
        r = ev(c["right"], tr)
        out = []
        for x in xs:
            try:
                v = ptr(x, c["item"])
            except Miss:
                v = None
            out.append(cmp(c["op"], v, r))
        return all(out)
    raise Miss(c["kind"])


def judge(o, tr, only=None):
    cs = [c for c in o["checks"] if only is None or c["kind"] == only]
    if not cs:
        return "NONE"
    res = []
    for c in cs:
        try:
            res.append(check(c, tr))
        except (Miss, TypeError, KeyError):
            res.append(None)
    return "FAIL" if False in res else "UNKNOWN" if None in res else "PASS"


def fixtures(base):
    def g(p):
        return json.load(urllib.request.urlopen(base + p))

    fl = g("/api/flights")
    ap = g("/api/airports")["airports"]
    F = fl[0]
    one = [f for f in fl if f["flightClass"]["economy"]["seatsAvailable"] == 1]
    d = F["departureTime"][:10]
    u = "a30000000000000000000002"
    fx = {
        "user.id": u,
        "flight.id": F["_id"],
        "flight2.id": fl[5]["_id"],
        "passenger.id": "a4" + "0" * 21 + "1",
        "passenger1.id": "a4" + "0" * 21 + "1",
        "passenger2.id": "a4" + "0" * 21 + "2",
        "nonexistent.id": "f" * 24,
        "missing.id": "f" * 24,
        "airportA.id": ap[0]["_id"],
        "airportB.id": ap[1]["_id"],
        "airport.id": ap[0]["_id"],
        "airport2.id": ap[1]["_id"],
        "airportInUse.id": ap[0]["_id"],
        "aircraft.id": "a2" + "0" * 21 + "1",
        "new.flightCode": "ZZ901",
        "new.flight_code": "ZZ901",
        "time.departure": "2027-03-01T08:00:00.000Z",
        "time.arrivalAfterDeparture": "2027-03-01T10:00:00.000Z",
        "search.departureCity": ap[0]["city"],
        "search.destinationCity": ap[1]["city"],
        "search.date": d,
        "airport.city": ap[0]["city"],
        "airport2.city": ap[1]["city"],
        "flight.departureDate": d,
        "flight.departure_city": ap[0]["city"],
        "flight.destination_city": ap[1]["city"],
        "flight.departure_date": d,
        "flight.departure_airport_id": F["departureAirport"]["_id"],
        "new.username": "pilot_new_user",
        "new.password": "Pilot-pass-1",
        "new.password2": "Pilot-pass-2",
        "newuser.password": "Pilot-pass-1",
        "newuser.password2": "Pilot-pass-2",
        "wrong.password": "Pilot-wrong-9",
        "new.wrong_password": "Pilot-wrong-9",
        "new.airportCode": "ZZQ",
        "new.airport_code": "ZZQ",
    }
    if one:
        fx["flight_one_seat.id"] = one[0]["_id"]
    return fx


class NoFixture(Exception):
    pass


def fill(x, tr, fx):
    if isinstance(x, dict):
        if set(x) == {"fixture"}:
            if x["fixture"] not in fx:
                raise NoFixture(x["fixture"])
            return fx[x["fixture"]]
        if set(x) == {"from"}:
            return ptr(tr[x["from"][0]]["json"], x["from"][1])
        if set(x) == {"literal"}:
            return x["literal"]
        if len(x) == 1 and next(iter(x)) in ("add", "sub", "mul", "len", "response", "request"):
            return ev(x, tr)
        return {k: fill(v, tr, fx) for k, v in x.items()}
    return [fill(v, tr, fx) for v in x] if isinstance(x, list) else x


def run(o, base, fx):
    tr = {"__fx__": fx}
    for s in o["steps"]:
        m, p, _ = OPS[s["operation_id"]]
        try:
            rq = fill(s.get("request") or {}, tr, fx)
        except NoFixture as e:
            return "BLOCKED", f"fixture {e}", tr
        except Miss as e:
            return "BLOCKED", f"binding {e} before {s['id']}", tr
        for k, v in (rq.get("path") or {}).items():
            p = p.replace("{" + k + "}", urllib.parse.quote(str(v), safe=""))
        if "{" in p:
            return "BLOCKED", "path parameter", tr
        if rq.get("query"):
            p += "?" + urllib.parse.urlencode(rq["query"])
        body = (
            json.dumps(rq["body"]).encode()
            if "body" in rq and m in ("POST", "PUT", "PATCH")
            else None
        )
        r = urllib.request.Request(
            base + p,
            data=body,
            method=m,
            headers={"content-type": "application/json"} if body else {},
        )
        try:
            x = urllib.request.urlopen(r, timeout=10)
            st, t = x.status, x.read()
        except urllib.error.HTTPError as e:
            st, t = e.code, e.read()
        try:
            j = json.loads(t)
        except ValueError:
            j = None
        tr[s["id"]] = {"status": st, "json": j, "request": rq, "op": s["operation_id"]}
        if (
            s.get("role") == "setup"
            and st >= 400
            and not any(c["kind"] == "status" and c["step"] == s["id"] for c in o["checks"])
        ):
            return "BLOCKED", f"setup {s['id']} -> {st}", tr
    return judge(o, tr), None, tr


def load():
    return [(i, o) for i in (1, 2, 3) for o in json.loads((PILOT / f"run{i}.json").read_text())]


def variant(job):
    v, shard, n = job
    keep = None
    if not v.startswith("control"):
        keep = {
            k
            for k, x in json.loads(RESULTS.read_text())["control"].items()
            if x["verdict"] == "PASS"
        }
    if v in EXTRA:
        os.environ["PILOT_FAULT"] = v
        os.environ["NODE_OPTIONS"] = f"--require {HERE}/extra-faults.cjs"
    else:
        os.environ.pop("PILOT_FAULT", None)
        os.environ.pop("NODE_OPTIONS", None)
    from app.adapters.qairline.environment import IsolatedQAirline, reset

    out = {}
    if keep is not None and not any(
        f"{i}:{o['id']}" in keep and any(t["operation_id"] == TOUCH[v] for t in o["steps"])
        for i, o in load()
    ):
        return v, out
    with IsolatedQAirline(SCR / "environments", mutant=v if v in ORIG else None) as e:
        b = e.manifest["base_url"]
        fx = fixtures(b)
        for i, o in [
            x
            for x in load()
            if keep is None
            or (
                f"{x[0]}:{x[1]['id']}" in keep
                and any(t["operation_id"] == TOUCH[v] for t in x[1]["steps"])
            )
        ][shard::n]:
            reset(e.directory, e.identifier, e.clock)
            vd, why, tr = run(o, b, fx)
            tr.pop("__fx__")
            out[f"{i}:{o['id']}"] = {
                "verdict": vd,
                "why": why,
                "status_only": judge(o, {**tr, "__fx__": fx}, "status")
                if vd != "BLOCKED"
                else "BLOCKED",
                "trace": tr if v in ("control", "control2") else None,
            }
    return v, out


if __name__ == "__main__":
    n = int(sys.argv[1])
    vs = sys.argv[2:]
    done = collections.defaultdict(dict)
    with ProcessPoolExecutor(int(os.getenv("WORKERS", "8")), max_tasks_per_child=1) as ex:
        for v, o in ex.map(variant, [(v, k, n) for v in vs for k in range(n)]):
            done[v].update(o)
    for v, o in done.items():
        print(v, dict(collections.Counter(x["verdict"] for x in o.values())), flush=True)
    f = RESULTS
    old = json.loads(f.read_text()) if f.exists() else {}
    old.update(done)
    f.write_text(json.dumps(old))
