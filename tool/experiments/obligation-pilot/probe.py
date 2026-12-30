import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

v = sys.argv[1]
H = Path(__file__).parent
if v != "control":
    os.environ["PILOT_FAULT"] = v
    os.environ["NODE_OPTIONS"] = f"--require {H}/extra-faults.cjs"
from app.adapters.qairline.environment import IsolatedQAirline  # noqa: E402


def call(b, m, p, body=None):
    r = urllib.request.Request(
        b + p,
        method=m,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"content-type": "application/json"},
    )
    try:
        x = urllib.request.urlopen(r)
        return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


with IsolatedQAirline(H.parents[2] / "tool/data/obligation-pilot/environments") as e:
    b = e.manifest["base_url"]
    F = "a50000000000000000000001"

    def seats():
        flight = call(b, "GET", "/api/flights/" + F)[1]
        return flight["flightClass"]["economy"]["seatsAvailable"]

    n0, s0 = len(call(b, "GET", "/api/bookings")[1]), seats()
    st, _ = call(
        b,
        "POST",
        "/api/bookings",
        {
            "userID": "f" * 24,
            "flightID": F,
            "flightClass": "economy",
            "passengerCount": 1,
            "passengerIDs": ["a4" + "0" * 21 + "1"],
        },
    )
    print(
        v,
        "unknown user ->",
        st,
        "bookings",
        n0,
        "->",
        len(call(b, "GET", "/api/bookings")[1]),
        "seats",
        s0,
        "->",
        seats(),
    )
    A = "/api/aircrafts/a2" + "0" * 21 + "1"
    st, _ = call(b, "PUT", A, {"seats": 199})
    print(v, "update aircraft", st, "read-after-update ok:", call(b, "GET", A)[1]["seats"] == 199)
    f = call(b, "GET", "/api/flights/" + F)[1]
    q = {
        "departureCity": f["departureAirport"]["city"],
        "destinationCity": f["arrivalAirport"]["city"],
        "departureDate": f["departureTime"],
        "passengerCount": 1,
    }
    st, r = call(b, "POST", "/api/flights/search", q)
    print(
        v,
        "search",
        st,
        len(r),
        "all match destination:",
        all(x["arrivalAirportDetails"]["city"] == q["destinationCity"] for x in r)
        if isinstance(r, list)
        else r,
    )
